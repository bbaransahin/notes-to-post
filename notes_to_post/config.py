from dataclasses import dataclass
from pathlib import Path
import os
import re
import subprocess

ROOT = Path(__file__).resolve().parent.parent


def load_env(root=ROOT):
    path = root / '.env'
    if path.exists():
        for line in path.read_text().splitlines():
            if not line.strip() or line.lstrip().startswith('#'):
                continue
            key, sep, value = line.partition('=')
            if sep and re.fullmatch(r'[A-Z_][A-Z_0-9]*', key.strip()):
                os.environ.setdefault(key.strip(), value.strip().strip('\"\''))


def integer(name, default, low, high):
    value = int(os.getenv(name, default))
    if not low <= value <= high:
        raise ValueError(f'{name} must be between {low} and {high}')
    return value


@dataclass
class Config:
    root: Path = ROOT
    api_key: str = ''
    api_base: str = 'https://api.meta.ai/v1'
    text_model: str = 'muse-spark-1.3-contributor'
    vision_model: str = 'muse-spark-1.3-contributor'
    api_timeout: int = 180
    retries: int = 2
    output_tokens: int = 12000
    context_chars: int = 28000
    source_seconds: int = 900
    max_download: int = 120_000_000
    video_minutes: int = 90
    whisper_model: str = 'base'
    whisper_threads: int = 3
    transcription_seconds: int = 1800
    image_edge: int = 3200
    base_path: str = '/notes-to-post/'
    publish_notes_image: bool = False

    @classmethod
    def load(cls):
        load_env()
        return cls(api_key=os.getenv('MODEL_API_KEY') or os.getenv('META_API_KEY') or os.getenv('META_API', ''),
                   api_base=os.getenv('META_API_BASE', cls.api_base).rstrip('/'),
                   text_model=os.getenv('TEXT_MODEL', cls.text_model),
                   vision_model=os.getenv('VISION_MODEL', cls.vision_model),
                   api_timeout=integer('API_TIMEOUT', 180, 10, 600),
                   retries=integer('API_RETRIES', 2, 0, 4),
                   output_tokens=integer('MAX_OUTPUT_TOKENS', 12000, 2000, 32000),
                   context_chars=integer('CONTEXT_CHARS', 28000, 4000, 60000),
                   source_seconds=integer('SOURCE_TIMEOUT', 900, 10, 1800),
                   max_download=integer('MAX_DOWNLOAD_BYTES', 120_000_000, 1000000, 500000000),
                   video_minutes=integer('MAX_VIDEO_MINUTES', 90, 1, 240),
                   whisper_model=os.getenv('WHISPER_MODEL', 'base'),
                   whisper_threads=integer('WHISPER_THREADS', 3, 1, 8),
                   transcription_seconds=integer('TRANSCRIPTION_TIMEOUT', 1800, 10, 7200),
                   image_edge=integer('IMAGE_MAX_EDGE', 3200, 1600, 5000),
                   publish_notes_image=os.getenv('PUBLISH_NOTES_IMAGE', '0').strip().lower() in {'1', 'true', 'yes'})

    def validate_model(self):
        if not self.api_key:
            raise ValueError('Missing Meta credentials: set MODEL_API_KEY (META_API and META_API_KEY also supported)')
        if not self.api_base.startswith('https://'):
            raise ValueError('META_API_BASE must use HTTPS')

    def site_url(self):
        remote = subprocess.run(['git', 'remote', 'get-url', 'origin'], cwd=self.root,
                                capture_output=True, text=True, timeout=10)
        match = re.fullmatch(r'(?:git@github.com:|https://github.com/)([\w-]+)/notes-to-post(?:\.git)?', remote.stdout.strip())
        if not match:
            raise ValueError('origin must identify the existing GitHub notes-to-post repository')
        return f'https://{match[1].lower()}.github.io{self.base_path}'
