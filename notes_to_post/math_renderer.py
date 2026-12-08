"""Local TeX-style math rendering, without external TeX execution or browser CDN."""
from functools import lru_cache
from io import StringIO
import xml.etree.ElementTree as ET


@lru_cache(maxsize=128)
def render(expression, display=False):
    if len(expression)>4000:
        raise ValueError('Math expression is too large')
    import os
    import tempfile
    os.environ.setdefault("MPLCONFIGDIR",str(__import__("pathlib").Path(tempfile.gettempdir())/"notes-matplotlib"))
    import matplotlib
    matplotlib.use('Agg')
    from matplotlib import rc_context
    from matplotlib.mathtext import math_to_image
    stream=StringIO()
    try:
        with rc_context({'svg.fonttype':'none','mathtext.fontset':'dejavuserif','font.size':16,'text.usetex':False}):
            math_to_image('$'+expression.strip()+'$',stream,format='svg',color='#35443c',dpi=120)
    except Exception:
        raise ValueError('Unsupported mathematical expression; use supported TeX mathtext notation') from None
    root=ET.fromstring(stream.getvalue())
    for parent in root.iter():
        for el in list(parent):
            if el.tag.split('}')[-1] in {'metadata','style'}:
                parent.remove(el)
    root.set('aria-label',expression)
    from .diagrams import sanitize_svg
    return '<span class="math '+('math-block' if display else 'math-inline')+'">'+sanitize_svg(ET.tostring(root,encoding='unicode'))+'</span>'
