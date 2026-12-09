import hashlib
import json
import re
import shutil
import subprocess
import unicodedata
from pathlib import Path
from urllib.parse import urlsplit
from .sources import validate_url
from jinja2 import Environment, FileSystemLoader, select_autoescape
from markdown_it import MarkdownIt
import bleach
from .attachments import NOTES_SUBDIR, make_public_image, view as attachment_view
from .diagrams import render
from .validation import validate_post, validate_site


def slugify(title, identity):
    ascii_title = unicodedata.normalize('NFKD',title).encode('ascii','ignore').decode().lower()
    stem = re.sub(r'[^a-z0-9]+','-',ascii_title).strip('-')[:65].rstrip('-') or 'study-notes'
    return stem + '-' + identity[:10]


def math_html(expression, root, display=False):
    from .math_renderer import render
    return render(expression, display)


def markdown(text, root):
    # Opaque substitutions avoid admitting arbitrary raw HTML while preserving trusted KaTeX.
    substitutions = {}
    def replace(match):
        key = 'NTPSAFE' + hashlib.sha256(str(len(substitutions)).encode()).hexdigest() + 'END'
        expression = match.group(1) or match.group(2)
        if len(expression)>4000:
            raise ValueError('Math expression too large')
        substitutions[key] = math_html(expression,root,match.group(1) is not None)
        return key
    text = re.sub(r'\$\$([\s\S]+?)\$\$|(?<![\\\w])\$([^$\n]+?)\$',replace,text)
    rendered = MarkdownIt('commonmark',{'html':False}).render(text)
    rendered = bleach.clean(rendered,tags=['p','h2','h3','h4','em','strong','a','ul','ol','li','blockquote','pre','code','hr','br','table','thead','tbody','tr','td','th'],
                            attributes={'a':['href','title']},protocols=['https','http'],strip=True)
    for key,value in substitutions.items():
        rendered = rendered.replace(key,value)
    return rendered


def build(config, records, destination, notes_images=None):
    destination.mkdir(parents=True,exist_ok=True)
    (destination/'.nojekyll').touch()
    shutil.copytree(config.root/'static',destination/'assets',dirs_exist_ok=True)
    (destination/NOTES_SUBDIR).mkdir(parents=True, exist_ok=True)
    notes_images = notes_images or {}
    if (config.root/'node_modules/katex/dist').exists():
        dist = config.root/'node_modules/katex/dist'
        (destination/'assets/katex').mkdir(parents=True,exist_ok=True)
        shutil.copy2(dist/'katex.min.css',destination/'assets/katex/katex.min.css')
        shutil.copytree(dist/'fonts',destination/'assets/katex/fonts',dirs_exist_ok=True)
    env = Environment(loader=FileSystemLoader(config.root/'templates'),autoescape=select_autoescape(['html']))
    env.filters['markdown'] = lambda value: markdown(value,config.root)
    base = config.base_path
    posts, seen = [], set()
    for record in sorted(records,key=lambda r:r['date'],reverse=True):
        validate_url(record['source']['url'])
        attachments = attachment_view(record, base)
        post = record['post']
        validate_post(post)
        slug = record['slug']
        if not re.fullmatch(r'[a-z0-9-]{1,100}',slug) or slug in seen:
            raise ValueError('Invalid or duplicate post slug')
        seen.add(slug)
        if attachments['notes_url']:
            filename = attachments['notes_url'].rsplit('/', 1)[-1]
            target_image = destination/NOTES_SUBDIR/filename
            if slug in notes_images and notes_images[slug] is not None:
                make_public_image(notes_images[slug], target_image)
            elif not target_image.exists():
                # Preserve an already published image across rebuilds without
                # needing the private original again.
                published = config.root/'docs'/NOTES_SUBDIR/filename
                if published.is_file():
                    target_image.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(published, target_image)
                else:
                    raise ValueError('Public notes image is missing for post ' + slug)
        diagram_directory = destination/'assets/diagrams'/slug
        diagram_directory.mkdir(parents=True,exist_ok=True)
        diagrams = {}
        for i,diagram in enumerate(record['diagrams']):
            asset = render(diagram,diagram_directory,f'diagram-{i+1}.svg')
            asset['url'] = base + f'assets/diagrams/{slug}/' + asset['file'] if asset['file'] else ''
            diagrams[diagram['id']] = asset
        minutes = max(1,round(sum(len(s['markdown'].split()) for s in post['sections'])/210))
        url = base+f'posts/{slug}/'
        view = {**record,'minutes':minutes,'url':url,'diagrams':diagrams,'attachments_view':attachments}
        for section in post['sections']:
            if any(d not in diagrams for d in section['diagram_ids']):
                raise ValueError('Missing diagram for article section')
        target = destination/'posts'/slug
        target.mkdir(parents=True,exist_ok=True)
        (target/'index.html').write_text(env.get_template('post.html').render(base=base,record=view,title=post['title'],language=post['language'],has_math=False))
        posts.append(view)
    (destination/'index.html').write_text(env.get_template('index.html').render(base=base,posts=posts,title='Notes to Post',language='en',has_math=False))
    (destination/'search.json').write_text(json.dumps([{'title':v['post']['title'],'tags':v['post']['tags'],'url':v['url'],'summary':v['post']['overview']} for v in posts],ensure_ascii=False).replace('<','\\u003c'))
    validate_site(destination,base)
