import contextlib
from copy import deepcopy
from io import StringIO
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch, Mock

from notes_to_post.agentops import inputs, result_line
from notes_to_post.config import Config, ROOT
from notes_to_post.models import Usage, ModelClient
from notes_to_post.vision import prepare
from notes_to_post.sources import validate_url, classify, article, acquire, public_address, Source, fetch
from notes_to_post.context import align
from notes_to_post.diagrams import graphviz, sanitize_svg, check, render
from notes_to_post.site_builder import build, slugify, markdown
from notes_to_post.validation import validate_post, validate_site
from notes_to_post.publisher import publication_lock, publish, write_json, clean, sync
from notes_to_post.pipeline import execute, run_key
from tests.fixtures import NOTES, POST, DIAGRAM, record
from PIL import Image


class AppTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.image = self.root/'notes.jpg'
        Image.new('RGB',(800,1000),'white').save(self.image)

    def tearDown(self):
        self.temp.cleanup()

    def config(self):
        for folder in ['static','templates']:
            shutil.copytree(ROOT/folder,self.root/folder,dirs_exist_ok=True)
        (self.root/'content/posts').mkdir(parents=True,exist_ok=True)
        return Config(root=self.root,api_key='test')

    def init_git(self):
        def git(*args):
            return subprocess.run(['git',*args],cwd=self.root,capture_output=True,text=True,check=True).stdout.strip()
        git('init','-b','main')
        git('config','user.name','Test')
        git('config','user.email','test@example.org')
        git('remote','add','origin','git@github.com:fixture/notes-to-post.git')
        (self.root/'.gitignore').write_text('data/\nnotes.jpg\n')
        git('add','--','.gitignore','static','templates')
        git('commit','-m','Initial infrastructure')
        return git

    def test_manifest(self):
        path = self.root/'inputs.json'
        path.write_text(json.dumps({'Notes':str(self.image),'Source':'https://example.com'}))
        with patch.dict(os.environ,{'AGENT_INPUTS_FILE':str(path)},clear=True):
            args = inputs(self.root,[])
        self.assertEqual(args.image,str(self.image))
        path.write_text(json.dumps({'notes':str(self.image),'Source':'https://example.com'}))
        with patch.dict(os.environ,{'AGENT_INPUTS_FILE':str(path)},clear=True),self.assertRaises(ValueError):
            inputs(self.root,[])

    def test_missing_invalid_inputs(self):
        with patch.dict(os.environ,{},clear=True):
            for args in [[],['--image','/missing','--source','https://example.com'],['--wat']]:
                with self.assertRaises(ValueError):
                    inputs(self.root,args)

    def test_example(self):
        (self.root/'examples').mkdir()
        shutil.copy(self.image,self.root/'examples/x.jpg')
        (self.root/'examples/source.txt').write_text('https://example.com/actual')
        args = inputs(self.root,['--example','--dry-run'])
        self.assertEqual(args.source,'https://example.com/actual')
        self.assertTrue(args.dry_run)

    def test_images(self):
        self.assertTrue(prepare(self.image).startswith(b'\xff\xd8'))
        for fmt in ['PNG','WEBP']:
            path=self.root/('image.'+fmt.lower())
            Image.new('RGB',(600,400),'white').save(path,fmt)
            self.assertTrue(prepare(path))
        self.image.write_bytes(b'garbage')
        with self.assertRaises(Exception):
            prepare(self.image)

    def test_exif_orientation(self):
        exif=Image.Exif();exif[274]=6
        Image.new('RGB',(600,400)).save(self.image,exif=exif)
        from io import BytesIO
        self.assertEqual(Image.open(BytesIO(prepare(self.image))).size,(400,600))

    def test_url_security(self):
        for url in ['file:///etc/passwd','https://user:pw@example.com','http://example.com:9000','http://example.com\\@localhost','javascript:alert(1)']:
            with self.assertRaises(ValueError):
                validate_url(url)
        for ip in ['127.0.0.1','10.0.0.2','169.254.169.254','::1','100.64.0.1','::ffff:127.0.0.1']:
            with patch('socket.getaddrinfo',return_value=[(2,1,6,'',(ip,80))]), self.assertRaises(ValueError):
                public_address('example.com',80)

    def test_redirect_security(self):
        response=Mock(status=302)
        response.getheader.return_value='http://127.0.0.1/private'
        connection=Mock();connection.getresponse.return_value=response
        def resolve(host,port):
            if host=='127.0.0.1':
                raise ValueError('private')
            return '93.184.215.14'
        with patch('notes_to_post.sources.public_address',side_effect=resolve),patch('notes_to_post.sources.PinnedHTTPS',return_value=connection),self.assertRaises(ValueError):
            fetch('https://example.com')

    def test_classification_extraction(self):
        self.assertEqual(classify('https://youtu.be/abcdefghijk'),'video')
        self.assertEqual(classify('https://example.com/book.pdf'),'unsupported')
        title,author,text = article('<title>Study</title><meta name="author" content="Writer"><nav>Junk</nav><article><h1>Idea</h1><p>Content</p></article><footer>Ads</footer>')
        self.assertEqual((title,author),('Study','Writer'))
        self.assertIn('Content',text)
        self.assertNotIn('Junk',text)
        self.assertNotIn('Ads',text)

    def test_source_fallback(self):
        with patch('notes_to_post.sources.fetch',side_effect=TimeoutError):
            source = acquire('https://example.com',Config(),self.root)
        self.assertEqual(source.status,'unavailable')
        self.assertIn('notes alone',source.warning)

    def test_context_relevance(self):
        src=Source('https://example.com',text='Process input output success.\n'+'Unrelated astronomy stars. '*200)
        context=align(NOTES,src,2000)
        self.assertTrue(any('Process' in c['text'] for c in context['relevant_excerpts']))
        self.assertLessEqual(sum(len(c['text']) for c in context['relevant_excerpts']),2000)

    def test_post_validation(self):
        validate_post(POST,NOTES)
        for key,value in [('privacy_safe',False),('title','x')]:
            p=deepcopy(POST);p[key]=value
            with self.assertRaises(ValueError):validate_post(p,NOTES)
        p=deepcopy(POST);p['sections'][0]['diagram_ids']=[]
        with self.assertRaises(ValueError):validate_post(p,NOTES)
        p=deepcopy(POST);p['overview']='api_key=abcdefghijklmnop'
        with self.assertRaises(ValueError):validate_post(p)

    def test_actual_usage(self):
        usage=Usage()
        usage.add({'model':'returned-model','usage':{'prompt_tokens':12,'completion_tokens':34}},'requested')
        usage.add({'model':'second','usage':{'prompt_tokens':2,'completion_tokens':3}},'requested')
        self.assertEqual(usage.fields(),{'model':'returned-model, second','tokens_input':14,'tokens_output':37})
        usage.add({'model':'second'},'requested')
        self.assertNotIn('tokens_input',usage.fields())

    def test_serialization(self):
        line=result_line(False,'Failed "message"',Usage(),'Line one\nLine two')
        self.assertEqual(len(line.splitlines()),1)
        self.assertFalse(json.loads(line.removeprefix('@@AGENT_RESULT'))['success'])

    def test_models_retry_usage(self):
        usage=Usage();config=Config(api_key='fake',retries=1)
        data={'model':'actual','usage':{'prompt_tokens':5,'completion_tokens':6},'choices':[{'finish_reason':'length','message':{'content':'{}'}}]}
        response=Mock(status_code=200);response.json.return_value=data
        client=Mock();client.__enter__=Mock(return_value=client);client.__exit__=Mock();client.post.return_value=response
        with patch('httpx.Client',return_value=client),patch('time.sleep'),self.assertRaises(RuntimeError):
            ModelClient(config,usage).structured('System',{}, {'type':'object'},'requested')
        self.assertEqual(usage.fields()['tokens_input'],10)

    def test_diagrams(self):
        svg=graphviz(DIAGRAM)
        self.assertIn('Process',svg)
        self.assertIn('Input',svg)
        with self.assertRaises(ValueError):sanitize_svg('<svg><script>alert(1)</script></svg>')
        d=deepcopy(DIAGRAM);d['edges'][0]['target']='missing'
        with self.assertRaises(ValueError):check(d)
        d=deepcopy(DIAGRAM);d['reliable']=False
        self.assertTrue(render(d,self.root,'d.svg')['fallback'])

    def test_slug_collisions(self):
        self.assertNotEqual(slugify('Identical','a'*64),slugify('Identical','b'*64))
        self.assertTrue(slugify('Türkçe çalışma','a'*64).startswith('turkce-calsma'))
        self.assertNotIn('/',slugify('../..','f'*64))

    def test_static_multiple_posts(self):
        config=self.config();dest=self.root/'site'
        build(config,[record(),record('b'*64)],dest)
        self.assertEqual(len(list((dest/'posts').iterdir())),2)
        self.assertEqual(len(json.loads((dest/'search.json').read_text())),2)
        validate_site(dest)
        self.assertNotIn('<script>',markdown('<script>alert(1)</script>',ROOT))

    def test_attachments_image_stripped_and_served(self):
        from notes_to_post.attachments import make_public_image, public_filename
        from PIL import Image
        raw = self.root/'raw.jpg'
        exif = Image.Exif(); exif[274] = 6; exif[271] = 'Camera'
        Image.new('RGB', (800, 600), 'white').save(raw, exif=exif)
        dest = self.root/'public.jpg'
        make_public_image(raw, dest)
        out = Image.open(dest)
        self.assertEqual(out.format, 'JPEG')
        self.assertFalse(out.getexif())
        self.assertTrue(dest.stat().st_size > 0)
        config = self.config()
        r = record()
        slug = r['slug']
        r['attachments'] = {'source_url': r['source']['url'],
                            'notes_image': {'file': public_filename(slug), 'alt': 'Photograph of handwritten study notes about a process'}}
        site = self.root/'site'
        build(config, [r], site, {slug: raw})
        target = site/'assets/notes'/public_filename(slug)
        self.assertTrue(target.is_file())
        self.assertFalse(Image.open(target).getexif())
        validate_site(site, config.base_path)

    def test_attachments_section_outside_prose(self):
        from bs4 import BeautifulSoup
        config = self.config()
        r = record()
        slug = r['slug']
        from notes_to_post.attachments import public_filename
        r['attachments'] = {'source_url': r['source']['url'],
                            'notes_image': {'file': public_filename(slug), 'alt': 'Photograph of handwritten study notes about a process'}}
        site = self.root/'site'
        build(config, [r], site, {slug: self.image})
        html = (site/'posts'/slug/'index.html').read_text()
        soup = BeautifulSoup(html, 'html.parser')
        article = soup.find('article')
        prose = article.find('div', class_='prose')
        section = article.find('section', class_='attachments')
        self.assertIsNotNone(section)
        self.assertEqual(section.get('aria-labelledby'), 'attachments-heading')
        self.assertIsNone(prose.find('section', class_='attachments'))
        self.assertNotIn('Open original notes image', prose.get_text())
        self.assertNotIn('Open study source', prose.get_text())
        links = {a.get_text().strip(): a.get('href') for a in section.find_all('a')}
        self.assertIn('Open original notes image', links)
        self.assertTrue(any(k.startswith('Open study source') for k in links))
        notes_href = links['Open original notes image']
        self.assertEqual(notes_href, config.base_path + 'assets/notes/' + public_filename(slug))
        self.assertTrue((site/'assets/notes'/public_filename(slug)).is_file())
        source_href = next(v for k, v in links.items() if k.startswith('Open study source'))
        self.assertEqual(source_href, r['source']['url'])

    def test_attachments_unsafe_url_rejected(self):
        from copy import deepcopy
        config = self.config()
        for bad in ['javascript:alert(1)', 'file:///etc/passwd', 'https://user:pw@example.com', 'http://example.com:9000/x']:
            r = record()
            r['source']['url'] = bad
            with self.assertRaises(ValueError):
                build(config, [r], self.root/'site')
            r = record()
            r['attachments'] = {'source_url': bad}
            with self.assertRaises(ValueError):
                build(config, [r], self.root/'site-bad')
        r = record()
        r['attachments'] = {'source_url': r['source']['url'], 'notes_image': {'file': '../escape.jpg', 'alt': 'Photograph of handwritten study notes about a process'}}
        with self.assertRaises(ValueError):
            build(config, [r], self.root/'site-escape')

    def test_attachments_legacy_post_renders(self):
        from bs4 import BeautifulSoup
        config = self.config()
        r = record()
        self.assertNotIn('attachments', r)
        site = self.root/'site'
        build(config, [r], site)
        soup = BeautifulSoup((site/'posts'/r['slug']/'index.html').read_text(), 'html.parser')
        section = soup.find('section', class_='attachments')
        self.assertIsNotNone(section)
        links = [a.get_text().strip() for a in section.find_all('a')]
        self.assertFalse(any(t == 'Open original notes image' for t in links))
        self.assertTrue(any(t.startswith('Open study source') for t in links))

    def test_lock(self):
        with publication_lock(self.root),self.assertRaises(RuntimeError):
            with publication_lock(self.root):pass

    def test_git_failure_preserves_output_and_retry(self):
        config=self.config();git=self.init_git();r=record();dest=self.root/'data/site'
        build(config,[r],dest)
        state={}
        with patch('notes_to_post.publisher.git',side_effect=lambda root,*args,**kw: (_ for _ in ()).throw(RuntimeError('push rejected')) if args[0]=='push' else git(*args)),self.assertRaises(RuntimeError):
            publish(config,r,dest,state)
        self.assertIn('commit',state)
        self.assertTrue((self.root/'content/posts'/f'{r["slug"]}.json').exists())
        clean(self.root)
        with patch('notes_to_post.publisher.git',side_effect=lambda root,*args,**kw: '' if args[0]=='push' else git(*args)):
            publish(config,r,dest,state)
        self.assertTrue(state['pushed'])
        self.assertEqual(git('rev-list','--count','HEAD'),'2')

    def test_agentops_mocked_end_to_end_fallback(self):
        config=self.config()
        args=Mock(image=str(self.image),source='https://example.com',dry_run=True,retry_publication=None)
        with patch('notes_to_post.pipeline.extract',return_value=deepcopy(NOTES)),patch('notes_to_post.sources.fetch',side_effect=TimeoutError),patch('notes_to_post.pipeline.generate',return_value=deepcopy(POST)):
            result=execute(config,args,Usage())
        self.assertIn('unavailable',result)
        self.assertIn('Dry run',result)
        self.assertFalse((self.root/'docs').exists())
        self.assertFalse(list((self.root/'content/posts').glob('*')))

    def test_video_failure_is_recoverable(self):
        with patch('notes_to_post.transcription.acquire_video',side_effect=RuntimeError('yt-dlp unavailable')):
            source=acquire('https://youtu.be/abcdefghijk',Config(),self.root)
        self.assertEqual(source.status,'unavailable')


if __name__=='__main__':
    unittest.main()

class RecoveryTests(AppTests):
    # Avoid inheriting/rerunning base tests; load_tests below selects only added checks.
    def test_diagram_preserves_shape_and_plain_connections(self):
        import xml.etree.ElementTree as ET
        d=deepcopy(DIAGRAM)
        d['nodes'][0]['shape']='ellipse'
        root=ET.fromstring(graphviz(d))
        self.assertTrue(any(e.tag.endswith('ellipse') for e in root.iter()))
        edge_groups=[e for e in root.iter() if e.attrib.get('class')=='edge']
        self.assertFalse(any(e.tag.endswith('polygon') for group in edge_groups for e in group.iter()))

    def test_review_receives_supporting_source_context(self):
        from notes_to_post.writer import generate
        from notes_to_post.schema import POST as POST_SCHEMA
        client=Mock();client.config.root=ROOT
        package={'notes':deepcopy(NOTES),'relevant_excerpts':[{'chunk':0,'text':'Source clarification'}]}
        def answer(system,payload,schema,model):
            if schema is POST_SCHEMA:return deepcopy(POST)
            self.assertEqual(payload['context']['relevant_excerpts'],package['relevant_excerpts'])
            return {'approved':True,'issues':[]}
        client.structured.side_effect=answer
        self.assertEqual(generate(client,package)['title'],POST['title'])

    def test_math_local(self):
        rendered=markdown('Inline $x^2$ and block\n\n$$\\frac{a+b}{2}=c$$',ROOT)
        self.assertEqual(rendered.count('<svg'),2)
        self.assertNotIn('<script',rendered)
        self.assertIn('aria-label',rendered)

    def test_structured_output_repair(self):
        from notes_to_post.schema import REVIEW
        usage=Usage();config=Config(api_key='fake',retries=1)
        invalid={'model':'actual','usage':{'prompt_tokens':5,'completion_tokens':6},'choices':[{'finish_reason':'stop','message':{'content':'{}'}}]}
        valid=deepcopy(invalid);valid['choices'][0]['message']['content']=json.dumps({'approved':True,'issues':[]})
        response=Mock(status_code=200);response.json.side_effect=[invalid,valid]
        client=Mock();client.__enter__=Mock(return_value=client);client.__exit__=Mock();client.post.return_value=response
        with patch('httpx.Client',return_value=client),patch('time.sleep'):
            result=ModelClient(config,usage).structured('System',{},REVIEW,'requested')
        self.assertTrue(result['approved']);self.assertEqual(usage.fields()['tokens_input'],10)

    def test_commit_failure_rolls_back_own_changes(self):
        config=self.config();git=self.init_git();r=record();dest=self.root/'data/site';build(config,[r],dest)
        def transport(root,*args,**kwargs):
            if args[0]=='commit':raise RuntimeError('commit rejected')
            return git(*args)
        with patch('notes_to_post.publisher.git',side_effect=transport),self.assertRaises(RuntimeError):
            publish(config,r,dest,{})
        self.assertEqual(git('status','--porcelain'),'')
        self.assertTrue((dest/'index.html').exists())

    def test_repeated_normal_publication(self):
        config=self.config();git=self.init_git()
        args=Mock(image=str(self.image),source='https://example.com/one',dry_run=False,retry_publication=None)
        client_notes=deepcopy(NOTES);post=deepcopy(POST)
        with patch('notes_to_post.pipeline.sync'),patch('notes_to_post.pipeline.extract',return_value=client_notes) as vision,patch('notes_to_post.pipeline.acquire',return_value=Source('https://example.com',status='unavailable')),patch('notes_to_post.pipeline.generate',return_value=post),patch('notes_to_post.pipeline.verify_live',return_value=False),patch('notes_to_post.publisher.git',side_effect=lambda root,*a,**kw: '' if a[0]=='push' else git(*a)),patch.dict(os.environ,{},clear=True):
            result=execute(config,args,Usage());self.assertIn('Pushed',result)
            duplicate=execute(config,args,Usage());self.assertIn('Pushed',duplicate)
            self.assertEqual(vision.call_count,1)
            args.source='https://example.com/two'
            execute(config,args,Usage())
        self.assertEqual(len(list((self.root/'content/posts').glob('*.json'))),2)
        self.assertEqual(len(list((self.root/'docs/posts').glob('*/index.html'))),2)
        self.assertEqual(git('status','--porcelain'),'')

    def test_run_id_collision(self):
        config=self.config();args=Mock(image=str(self.image),source='https://example.com',dry_run=True,retry_publication=None)
        key=run_key('agentops:1:100');directory=self.root/'data/runs'/key/'preview';directory.mkdir(parents=True)
        write_json(directory/'state.json',{'identity':'different'})
        with patch.dict(os.environ,{'AGENT_ID':'1','AGENT_RUN_ID':'100'}),self.assertRaisesRegex(ValueError,'different inputs'):
            execute(config,args,Usage())

    def test_process_result_contract(self):
        manifest=self.root/'manifest.json';manifest.write_text(json.dumps({'Notes':str(self.image),'Source':'https://example.com'}))
        env={**os.environ,'AGENT_INPUTS_FILE':str(manifest),'NOTES_TO_POST_DRY_RUN':'1','META_API_BASE':'https://127.0.0.1/v1','API_RETRIES':'0','MODEL_API_KEY':'test'}
        result=subprocess.run([str(ROOT/'.venv/bin/python'),str(ROOT/'main.py')],cwd=ROOT,env=env,capture_output=True,text=True,timeout=15)
        lines=result.stdout.splitlines();self.assertEqual(len(lines),1)
        data=json.loads(lines[-1].removeprefix('@@AGENT_RESULT'));self.assertFalse(data['success']);self.assertNotEqual(result.returncode,0)
        self.assertNotIn('tokens_input',data)


def load_tests(loader, suite, pattern):
    selected=unittest.TestSuite([loader.loadTestsFromTestCase(AppTests)])
    for name in RecoveryTests.__dict__:
        if name.startswith('test_'):
            selected.addTest(RecoveryTests(name))
    return selected
