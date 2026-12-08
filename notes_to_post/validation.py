import re
from pathlib import Path
from urllib.parse import urlsplit, unquote
from bs4 import BeautifulSoup
from jsonschema import validate
from .schema import POST

SECRET = re.compile(r'(?:\b(?:sk-|ghp_|github_pat_|AKIA)[A-Za-z0-9_-]{12,}|-----BEGIN .*PRIVATE KEY|\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b|\b(?:api[_ -]?key|password|secret|token)\s*[:=]\s*\S{6,})',re.I)


def validate_post(post, notes=None):
    validate(post,POST)
    import json
    text = json.dumps(post,ensure_ascii=False)
    if not post['privacy_safe'] or SECRET.search(text):
        raise ValueError('Post contains possible private information or credentials')
    if not 3 <= len(post['title'].strip()) <= 140 or not post['sections']:
        raise ValueError('Post requires a concise title and substantive sections')
    if any(len(t)>50 for t in post['tags']):
        raise ValueError('Tag is too long')
    if sum(len(s['markdown']) for s in post['sections']) < 80:
        raise ValueError('Post lacks sufficient educational content')
    if notes:
        ids = {c['id'] for c in notes['concepts']}
        diagrams = {d['id'] for d in notes['diagrams']}
        for section in post['sections']:
            if not section['note_ids'] or not set(section['note_ids']) <= ids:
                raise ValueError('Every section must be grounded in actual note concepts')
            if not set(section['diagram_ids']) <= diagrams:
                raise ValueError('Section references a nonexistent handwritten diagram')
        used = {i for s in post['sections'] for i in s['diagram_ids']}
        if not {d['id'] for d in notes['diagrams'] if d['reliable']} <= used:
            raise ValueError('A reliable handwritten diagram is missing from the article')


def validate_site(directory, base='/notes-to-post/'):
    directory = Path(directory)
    if not (directory/'.nojekyll').exists():
        raise ValueError('Missing .nojekyll')
    for path in directory.rglob('*.html'):
        soup = BeautifulSoup(path.read_text(),'html.parser')
        if not soup.title or not soup.find('main'):
            raise ValueError('Page is missing its title or main landmark')
        for el in soup.find_all(['a','img','script','link']):
            target = el.get('href') or el.get('src') or ''
            parsed = urlsplit(target)
            if parsed.scheme or parsed.netloc or not parsed.path:
                continue
            if parsed.path.startswith('/'):
                if not parsed.path.startswith(base):
                    raise ValueError('Asset/link does not respect project base path')
                destination = directory / unquote(parsed.path[len(base):])
            else:
                destination = path.parent / unquote(parsed.path)
            resolved = destination.resolve()
            if not resolved.is_relative_to(directory.resolve()):
                raise ValueError('Link escapes published directory')
            if destination.is_dir():
                destination /= 'index.html'
            if not destination.exists():
                raise ValueError(f'Broken internal link in {path.name}: {target}')
        if any(not el.get('alt') for el in soup.find_all('img')):
            raise ValueError('Image is missing meaningful alternative text')
