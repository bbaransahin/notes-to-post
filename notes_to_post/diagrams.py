import html
import json
import re
import shutil
import subprocess
import textwrap
import xml.etree.ElementTree as ET
from .validation import SECRET

SVG = 'http://www.w3.org/2000/svg'
ET.register_namespace('',SVG)
ALLOWED = {'svg','g','title','desc','path','polygon','polyline','ellipse','rect','circle','line','text','tspan','defs','marker','clipPath','use'}
ATTRS = {'width','height','viewBox','version','id','class','transform','fill','stroke','stroke-width','stroke-linecap','stroke-linejoin','points','d','cx','cy','rx','ry','r','x','y','x1','x2','y1','y2','font-family','font-size','text-anchor','dy','marker-end','markerWidth','markerHeight','refX','refY','orient','role','aria-label','clip-path','style'}


def sanitize_svg(text):
    if re.search(r'<!ENTITY', text, re.I):
        raise ValueError('SVG entities are forbidden')
    root = ET.fromstring(text)
    for el in root.iter():
        if el.tag.split('}')[-1] not in ALLOWED:
            raise ValueError('Unexpected SVG element')
        for attr in list(el.attrib):
            value = el.attrib[attr]
            if attr not in ATTRS or 'javascript:' in value.lower() or '@import' in value.lower() or 'expression(' in value.lower() or ('url(' in value and not re.fullmatch(r'url\(#[\w-]+\)', value)):
                del el.attrib[attr]
    root.set('role','img')
    return ET.tostring(root, encoding='unicode')


def check(diagram):
    ids = [n['id'] for n in diagram['nodes']]
    if len(ids)!=len(set(ids)) or not 1<=len(ids)<=30:
        raise ValueError('Invalid diagram node ids')
    if any(e['source'] not in ids or e['target'] not in ids for e in diagram['edges']):
        raise ValueError('Diagram edge refers to a missing node')
    if any(not n['label'].strip() or len(n['label'])>180 for n in diagram['nodes']):
        raise ValueError('Diagram labels are missing or excessive')
    if SECRET.search(json.dumps(diagram)):
        raise ValueError('Possible private information in diagram')


def graphviz(diagram):
    lines = [f'digraph G {{ graph [rankdir={diagram["direction"]},bgcolor="transparent",pad="0.35",nodesep="0.45",ranksep="0.65"];',
             'node [shape=box,style="rounded",fontname="sans-serif",fontsize=15,color="#718078",fontcolor="#35443c",margin="0.18,0.14"];',
             'edge [color="#718078",fontcolor="#35443c",fontname="sans-serif",fontsize=12];']
    mapping = {n['id']:f'n{i}' for i,n in enumerate(diagram['nodes'])}
    def quote(s):
        return json.dumps(s,ensure_ascii=False)
    for n in diagram['nodes']:
        label = '\n'.join(textwrap.wrap(n['label'],26))
        shape = 'ellipse' if n.get('shape') == 'ellipse' else 'box'
        lines.append(f'{mapping[n["id"]]} [label={quote(label)},shape={shape}];')
    for e in diagram['edges']:
        label = '\n'.join(textwrap.wrap(e['label'][:150],22))
        lines.append(f'{mapping[e["source"]]} -> {mapping[e["target"]]} [label={quote(label)},dir={"forward" if e["directed"] else "none"}];')
    lines.append('}')
    output = subprocess.run(['dot','-Tsvg'],input='\n'.join(lines),text=True,capture_output=True,timeout=20,check=True).stdout
    svg = sanitize_svg(output)
    root = ET.fromstring(svg)
    labels = [''.join(el.itertext()) for el in root.iter() if el.tag.endswith('text')]
    if not labels:
        raise ValueError('Graph renderer dropped labels')
    return svg


def fallback(diagram):
    labels = {n['id']:n['label'] for n in diagram['nodes']}
    relationships = [f'{labels[e["source"]]} {"→" if e["directed"] else "—"} {labels[e["target"]]}' + (f': {e["label"]}' if e['label'] else '') for e in diagram['edges']]
    return 'Diagram described in text: ' + diagram['description'] + '. ' + '; '.join(relationships or labels.values())


def render(diagram, directory, filename):
    check(diagram)
    if diagram['reliable'] and shutil.which('dot'):
        try:
            svg = graphviz(diagram)
            (directory / filename).write_text(svg)
            return {'file':filename,'caption':diagram['caption'],'alt':diagram['alt'] or diagram['description'],'fallback':''}
        except (subprocess.SubprocessError,ValueError,ET.ParseError):
            pass
    return {'file':'','caption':diagram['caption'],'alt':diagram['alt'],'fallback':fallback(diagram)}
