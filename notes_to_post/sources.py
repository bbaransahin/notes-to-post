"""Bounded HTTP with DNS pinning, public-IP checks on every redirect, no ambient proxies."""
from dataclasses import dataclass
import http.client
import ipaddress
import socket
import ssl
import time
from urllib.parse import urlsplit, urljoin, parse_qs
from bs4 import BeautifulSoup


@dataclass
class Source:
    url: str
    title: str = ''
    author: str = ''
    text: str = ''
    status: str = 'unavailable'
    warning: str = ''


def validate_url(url):
    p = urlsplit(url)
    if p.scheme not in {'http','https'} or not p.hostname or p.username or p.password:
        raise ValueError('Source must be an HTTP(S) URL without embedded credentials')
    if len(url) > 8192 or any(ord(c) < 33 for c in url) or '\\' in url:
        raise ValueError('Invalid source URL')
    if any(restricted in key.lower() for key in parse_qs(p.query) for restricted in ('token','password','secret','api_key','apikey','credential')):
        raise ValueError('Source URL contains a potentially private credential parameter')
    if p.port not in {None, 80, 443}:
        raise ValueError('Only standard HTTP(S) ports are supported')
    return p


def public_address(host, port):
    addresses = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    if not addresses or any(not ipaddress.ip_address(item[4][0]).is_global for item in addresses):
        raise ValueError('Source resolves to a non-public network address')
    return addresses[0][4][0]


class PinnedHTTP(http.client.HTTPConnection):
    def connect(self):
        self.sock = socket.create_connection((self.pinned, self.port), self.timeout)


class PinnedHTTPS(http.client.HTTPSConnection):
    def connect(self):
        raw = socket.create_connection((self.pinned, self.port), self.timeout)
        self.sock = self._context.wrap_socket(raw, server_hostname=self.host)


def fetch(url, limit=4_000_000, timeout=30, destination=None, allowed_hosts=None):
    deadline = time.monotonic() + timeout
    for _ in range(6):
        p = validate_url(url)
        if allowed_hosts and not allowed_hosts(p.hostname):
            raise ValueError('Video redirected outside supported public media hosts')
        port = p.port or (443 if p.scheme == 'https' else 80)
        ip = public_address(p.hostname, port)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError('Source deadline exceeded')
        cls = PinnedHTTPS if p.scheme == 'https' else PinnedHTTP
        conn = cls(p.hostname, port=port, timeout=min(10, remaining))
        conn.pinned = ip
        try:
            conn.request('GET', (p.path or '/') + ('?' + p.query if p.query else ''),
                         headers={'User-Agent':'NotesToPost/1.0 (+public educational notes)', 'Accept-Encoding':'identity'})
            response = conn.getresponse()
            if response.status in {301,302,303,307,308}:
                url = urljoin(url, response.getheader('Location',''))
                continue
            if response.status != 200:
                raise ValueError(f'Source HTTP {response.status}')
            if int(response.getheader('Content-Length','0')) > limit:
                raise ValueError('Source exceeds download limit')
            kind = response.getheader('Content-Type','').split(';')[0].lower()
            if kind in {'application/pdf','application/msword','application/vnd.openxmlformats-officedocument.wordprocessingml.document'}:
                raise ValueError('PDF and Word sources are unsupported')
            size, chunks = 0, []
            output = destination.open('wb') if destination else None
            try:
                while True:
                    if time.monotonic() > deadline:
                        raise TimeoutError('Source deadline exceeded')
                    chunk = response.read(65536)
                    if not chunk:
                        break
                    size += len(chunk)
                    if size > limit:
                        raise ValueError('Source exceeds download limit')
                    if output:
                        output.write(chunk)
                    else:
                        chunks.append(chunk)
            finally:
                if output:
                    output.close()
            return b''.join(chunks), kind, url
        finally:
            conn.close()
    raise ValueError('Too many source redirects')


def classify(url):
    p = validate_url(url)
    if p.hostname.lower() in {'youtube.com','www.youtube.com','m.youtube.com','youtu.be'}:
        return 'video'
    if p.path.lower().endswith(('.pdf','.doc','.docx')):
        return 'unsupported'
    return 'website'


def article(html):
    soup = BeautifulSoup(html, 'html.parser')
    title = soup.title.get_text(' ',strip=True) if soup.title else ''
    author = soup.find('meta', attrs={'name':'author'})
    author = author.get('content','') if author else ''
    for element in soup(['script','style','nav','footer','header','aside','form','noscript','svg']):
        element.decompose()
    for el in list(soup.select('[class*="cookie"], [id*="cookie"], [class*="advert"]')):
        el.decompose()
    body = soup.find('article') or soup.find('main') or soup.body or soup
    text = '\n\n'.join(x.strip() for x in body.get_text('\n').splitlines() if x.strip())
    return title[:300], author[:200], text[:250000]


def acquire(url, config, directory):
    try:
        kind = classify(url)
        if kind == 'unsupported':
            raise ValueError('PDF and Word source ingestion is outside scope')
        if kind == 'video':
            from .transcription import acquire_video
            return acquire_video(url, config, directory)
        content, mime, final = fetch(url, timeout=min(45, config.source_seconds))
        if mime not in {'text/html','application/xhtml+xml','text/plain'}:
            raise ValueError('Source is not a supported webpage')
        title, author, text = article(content)
        if len(text) < 160:
            raise ValueError('Webpage has insufficient public article text (possibly JavaScript, login, or paywall)')
        from .validation import SECRET
        return Source(url=final, title='' if SECRET.search(title) else title, author='' if SECRET.search(author) else author, text=text, status='processed')
    except Exception as exc:
        # Do not log exception content: signed URLs and private query strings may occur.
        return Source(url=url, warning=f'Source unavailable ({type(exc).__name__}); generated from notes alone')
