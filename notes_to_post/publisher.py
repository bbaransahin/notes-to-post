import fcntl
import json
import os
from pathlib import Path
import re
import subprocess
import time
from contextlib import contextmanager


def git(root, *args, check=True):
    result = subprocess.run(['git',*args],cwd=root,capture_output=True,text=True,timeout=90,
                            env={**os.environ,'GIT_TERMINAL_PROMPT':'0','GIT_SSH_COMMAND':'ssh -F /dev/null -o BatchMode=yes -o ConnectTimeout=15'})
    if check and result.returncode:
        # stderr may contain authenticated remote URLs. Avoid reflecting it into AgentOps logs.
        raise RuntimeError(f'Git {args[0]} failed (exit {result.returncode}); inspect Git locally and retry saved publication')
    return result.stdout.strip()


@contextmanager
def publication_lock(root):
    directory = root/'data'
    directory.mkdir(exist_ok=True)
    with (directory/'publication.lock').open('a') as handle:
        try:
            fcntl.flock(handle,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError('Another publication is running; retry after it completes') from None
        try:
            yield
        finally:
            fcntl.flock(handle,fcntl.LOCK_UN)


def clean(root):
    if git(root,'status','--porcelain','--untracked-files=all'):
        raise RuntimeError('Working tree contains changes; commit or set aside your work before publishing. Generated output remains in data/runs/')
    if git(root,'branch','--show-current') != 'main':
        raise RuntimeError('Publication requires branch main')
    remote = git(root,'remote','get-url','origin')
    if not re.fullmatch(r'git@github.com:[\w-]+/notes-to-post\.git',remote):
        raise RuntimeError('Publication requires SSH origin for the designated notes-to-post repository')


def sync(root):
    clean(root)
    git(root,'fetch','origin','main')
    # Never merge/rebase unrelated work or overwrite remote commits.
    local, remote = git(root,'rev-parse','HEAD'),git(root,'rev-parse','origin/main')
    if local != remote:
        ancestor = subprocess.run(['git','merge-base','--is-ancestor','HEAD','origin/main'],cwd=root,
                                  stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=15)
        if ancestor.returncode == 0:
            git(root,'merge','--ff-only','origin/main')
        else:
            raise RuntimeError('Local/remote history differs; resolve Git history before publishing')


def write_json(path, data):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
    tmp.chmod(0o600 if '/data/' in str(path) else 0o644)
    tmp.replace(path)


def publish(config, record, site, state):
    root = config.root
    intended = ['content/posts/'+record['slug']+'.json','docs']
    # This exact state journal also allows retry after commit succeeds but push fails.
    if not state.get('commit'):
        clean(root)
        from .validation import validate_site
        validate_site(site,config.base_path)
        import shutil
        # Snapshot the exact pre-publication tree. On a staging/commit error, remove
        # only our generated new paths and restore the intended tracked paths.
        before = set(git(root,'ls-files','--',*intended).splitlines())
        created = {str(p.relative_to(site)) for p in site.rglob('*') if p.is_file()}
        created = {'docs/'+p for p in created} | {intended[0]}
        try:
            write_json(root/intended[0],record)
            shutil.copytree(site,root/'docs',dirs_exist_ok=True)
            git(root,'add','--',*intended)
            git(root,'commit','-m','Publish study notes: '+record['post']['title'])
            state['commit'] = git(root,'rev-parse','HEAD')
        except Exception:
            git(root,'reset','HEAD','--',*intended,check=False)
            git(root,'restore','--source=HEAD','--worktree','--',*sorted(before),check=False) if before else None
            for relative in created - before:
                (root/relative).unlink(missing_ok=True)
            raise
    git(root,'push','origin','HEAD:main')
    state['pushed'] = True
    return state['commit']


def verify_live(url, identity):
    from .sources import fetch
    # Never equate an accepted push with a deployed article.
    try:
        data, mime, final = fetch(url,timeout=12)
        return identity.encode() in data and mime == 'text/html' and final.rstrip('/')==url.rstrip('/')
    except Exception:
        return False
