"""YouTube audio acquisition and bounded CPU INT8 transcription in a child process."""
import http.server
import json
import os
from pathlib import Path
import re
import select
import socket
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
from urllib.parse import parse_qs
from .sources import Source, validate_url, public_address, fetch


def media_host(host):
    return any(host == suffix or host.endswith('.' + suffix) for suffix in
               ('youtube.com','youtu.be','googlevideo.com','ytimg.com','youtube-nocookie.com','google.com'))


class Proxy(http.server.BaseHTTPRequestHandler):
    """yt-dlp HTTPS tunnels are limited to pinned, public YouTube infrastructure."""
    def log_message(self, *_):
        pass

    def do_CONNECT(self):
        upstream = None
        try:
            host, port = self.path.rsplit(':',1)
            if port != '443' or not media_host(host):
                raise ValueError('Unsupported tunnel destination')
            ip = public_address(host, 443)
            upstream = socket.create_connection((ip,443),10)
            self.send_response(200)
            self.end_headers()
            peers = [self.connection, upstream]
            deadline = time.monotonic() + 80
            transferred = 0
            while time.monotonic() < deadline:
                readable, _, _ = select.select(peers,[],[],1)
                for source in readable:
                    data = source.recv(65536)
                    if not data:
                        return
                    transferred += len(data)
                    if transferred > 8_000_000:
                        return
                    (upstream if source is self.connection else self.connection).sendall(data)
        except Exception:
            return
        finally:
            if upstream:
                upstream.close()


class ProxyServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True


def command(args, timeout, **kwargs):
    return subprocess.run(args, check=True, timeout=timeout, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, **kwargs)


def acquire_video(url, config, directory):
    p = validate_url(url)
    vid = p.path.strip('/') if p.hostname == 'youtu.be' else (parse_qs(p.query).get('v',[''])[0] or p.path.split('/')[-1])
    if not re.fullmatch(r'[A-Za-z0-9_-]{11}',vid):
        raise ValueError('Expected a public YouTube video URL')
    canonical = 'https://www.youtube.com/watch?v=' + vid
    deadline = time.monotonic() + config.source_seconds
    def remaining():
        value = deadline-time.monotonic()
        if value < 1:
            raise TimeoutError('Source processing deadline exceeded')
        return value
    with tempfile.TemporaryDirectory(prefix='audio-', dir=directory) as temp:
        temp = Path(temp)
        server = ProxyServer(('127.0.0.1',0),Proxy)
        worker = threading.Thread(target=server.serve_forever,daemon=True)
        worker.start()
        try:
            info = command([sys.executable,'-m','yt_dlp','--ignore-config','--no-playlist','--skip-download',
                            '--no-warnings','--socket-timeout','10','--retries','1','--extractor-retries','1',
                            '--proxy',f'http://127.0.0.1:{server.server_port}', '-f','bestaudio[abr<=128]/bestaudio','-J',canonical],
                           min(90,remaining()))
        finally:
            server.shutdown()
            server.server_close()
        if len(info.stdout) > 8_000_000:
            raise ValueError('Video metadata exceeds limit')
        metadata = json.loads(info.stdout)
        duration = metadata.get('duration')
        if not duration or duration > config.video_minutes * 60 or metadata.get('is_live'):
            raise ValueError('Unknown, live, or excessive video duration')
        media = metadata.get('url')
        if not isinstance(media,str):
            raise ValueError('No accessible audio-only stream')
        audio = temp / 'audio.media'
        fetch(media, config.max_download, min(remaining(),300), audio, media_host)
        wav = temp / 'audio.wav'
        command(['ffmpeg','-nostdin','-v','error','-y','-i',str(audio),'-vn','-ac','1','-ar','16000',
                 '-t',str(config.video_minutes*60),str(wav)],min(remaining(),180))
        output = temp / 'transcript.json'
        command([sys.executable,'-m','notes_to_post.transcription',str(wav),str(output),
                 config.whisper_model,str(config.whisper_threads),str(config.root/'data/cache/whisper')],
                min(remaining(),config.transcription_seconds),cwd=config.root)
        transcript = json.loads(output.read_text())
        if not transcript['text'].strip():
            raise ValueError('Video produced no usable speech')
        return Source(url=canonical,title=metadata.get('title','')[:300],author=metadata.get('uploader','')[:200],
                      text=transcript['text'][:250000],status='processed')


def transcribe(wav, output, model, threads, cache):
    # Import only in worker; inference memory is released when it exits.
    from faster_whisper import WhisperModel
    engine = WhisperModel(model,device='cpu',compute_type='int8',cpu_threads=int(threads),
                          num_workers=1, download_root=cache)
    segments, info = engine.transcribe(wav,beam_size=1,vad_filter=True,language=None)
    text, size = [], 0
    for segment in segments:
        line = f'[{segment.start:.1f}–{segment.end:.1f}s] {segment.text.strip()}'
        size += len(line)
        if size > 250000:
            break
        text.append(line)
    Path(output).write_text(json.dumps({'language':info.language,'text':'\n'.join(text)}))


if __name__ == '__main__':
    transcribe(*sys.argv[1:])
