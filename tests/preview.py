from copy import deepcopy
from notes_to_post.config import Config, ROOT
from notes_to_post.site_builder import build
from tests.fixtures import record

r=record()
r['post']['sections'][0]['markdown'] += '\n\nA compact relationship: $y = x^2$.\n\n$$\\frac{a+b}{2} = c$$'
r2=record('b'*64)
r2['post']['title']='A second question worth keeping'
r2['post']['tags']=['reflection']
build(Config(root=ROOT),[r,r2],ROOT/'data/browser/notes-to-post')
