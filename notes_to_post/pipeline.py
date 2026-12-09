import hashlib
import json
import logging
import os
from pathlib import Path
from datetime import datetime, timezone
from .attachments import public_filename
from .context import align
from .models import ModelClient
from .publisher import publication_lock, write_json, sync, publish, verify_live, clean, git
from .site_builder import build, slugify
from .sources import acquire
from .vision import prepare, extract
from .writer import generate
from .validation import validate_post

log = logging.getLogger(__name__)


def run_key(value):
    return hashlib.sha256(value.encode()).hexdigest()[:24]


def records(root):
    return [json.loads(p.read_text()) for p in sorted((root/'content/posts').glob('*.json'))]


def execute(config, args, usage):
    if not args.retry_publication:
        config.validate_model()
    with publication_lock(config.root):
        if args.retry_publication:
            if not __import__('re').fullmatch(r'[0-9a-f]{24}',args.retry_publication):
                raise ValueError('Retry key must be the 24-character run key printed on failure')
            directory = config.root/'data/runs'/args.retry_publication
            state = json.loads((directory/'state.json').read_text())
            record = json.loads((directory/'post.json').read_text())
            usage.calls = state.get('usage_calls',[])
            if state.get('dry_run'):
                raise ValueError('Dry-run output cannot be published by retry; run the original input normally')
            if state.get('pushed'):
                return describe(config,record,state,False)
            if state.get('commit'):
                clean(config.root)
                if git(config.root,'rev-parse','HEAD') != state['commit']:
                    raise RuntimeError('HEAD changed since the failed push; reconcile saved publication before retrying')
            else:
                sync(config.root)
                current = records(config.root)
                if any(r['identity']==record['identity'] for r in current):
                    raise RuntimeError('This input is already in published content; rerun original inputs to recover its result')
                build(config,current+[record],directory/'site')
        else:
            image_path = Path(args.image)
            image = prepare(image_path, config.image_edge)
            identity = hashlib.sha256(image_path.read_bytes()+b'\0'+args.source.encode()).hexdigest()
            raw_run = os.getenv('AGENT_RUN_ID')
            key = run_key(('agentops:'+os.getenv('AGENT_ID','')+':'+raw_run) if raw_run else 'content:'+identity)
            # Preview and publication journals remain separate so a preview never blocks publication.
            directory = config.root/'data/runs'/key
            if args.dry_run:
                directory = directory/'preview'
            directory.mkdir(parents=True,exist_ok=True,mode=0o700)
            journal = directory/'state.json'
            if journal.exists():
                state = json.loads(journal.read_text())
                if state['identity'] != identity:
                    raise ValueError('This AgentOps run id was already used with different inputs')
                if state.get('pushed'):
                    usage.calls = state.get('usage_calls',[])
                    record = json.loads((directory/'post.json').read_text())
                    return describe(config,record,state,False)
                if (directory/'post.json').exists() and not args.dry_run:
                    raise RuntimeError(f'Saved publication is pending; use --retry-publication {key}')
            if not args.dry_run:
                sync(config.root)
                for existing in records(config.root):
                    if existing['identity'] == identity:
                        return describe(config,existing,{'pushed':True,'commit':git(config.root,'rev-parse','HEAD')},False)
            state = {'identity':identity,'run_id':raw_run,'agent_id':os.getenv('AGENT_ID'),
                     'agent_name':os.getenv('AGENT_NAME'),'dry_run':args.dry_run,'pushed':False}
            client = ModelClient(config,usage)
            try:
                log.info('Understanding handwriting and diagram relationships')
                notes = extract(client,image)
                log.info('Acquiring source context (failure will fall back to notes)')
                source = acquire(args.source,config,directory)
                if source.warning:
                    log.warning('%s',source.warning)
                log.info('Writing and reviewing a notes-led article')
                post = generate(client,align(notes,source,config.context_chars))
                validate_post(post,notes)
                # Only public, polished content is retained; no raw model responses or note transcript.
                # Original uploads, extracts and secrets never enter the record or docs.
                slug = slugify(post['title'],identity)
                record = {'identity':identity,'slug':slug,
                          'date':datetime.now(timezone.utc).date().isoformat(),'post':post,
                          'diagrams':notes['diagrams'],
                          'source':{'url':source.url,'title':source.title,'author':source.author,'status':source.status},
                          'attachments':{'source_url':source.url}}
                if config.publish_notes_image:
                    record['attachments']['notes_image'] = {
                        'file': public_filename(slug),
                        'alt': ('Photograph of handwritten study notes: ' + post['title'])[:300]}
                write_json(directory/'post.json',record)
                state['source_warning'] = source.warning
                log.info('Rendering and validating the static website')
                notes_images = {slug: Path(args.image)} if config.publish_notes_image else None
                build(config,[r for r in records(config.root) if r['identity'] != identity]+[record],directory/'site',notes_images)
            finally:
                state['usage_calls'] = usage.calls
                write_json(journal,state)
        if args.dry_run:
            return f'Title: {record["post"]["title"]}\nPreview: {directory / "site"}\nSource: {record["source"]["status"]}\nPublication: Dry run; no push'
        try:
            publish(config,record,directory/'site',state)
        except Exception as exc:
            raise RuntimeError(f'{exc}. Saved output: {directory}. Retry: .venv/bin/python main.py --retry-publication {directory.name}') from None
        finally:
            state['usage_calls'] = usage.calls
            write_json(directory/'state.json',state)
        return describe(config,record,state,True)


def describe(config,record,state,verify):
    url = config.site_url()+'posts/'+record['slug']+'/'
    live = verify_live(url,record['identity']) if verify else False
    return f'Title: {record["post"]["title"]}\nURL: {url}\nSource: {record["source"]["status"]}' + (f' ({state["source_warning"]})' if state.get('source_warning') else '') + f'\nPublication: Pushed to GitHub ({state.get("commit","existing post")})\nDeployment: '+('Public article verified' if live else 'Not verified; GitHub Pages may still be building or require setup')
