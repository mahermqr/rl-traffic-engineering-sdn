"""
Small layout engine for the defense deck.

A slide is a list of positioned elements on a 1920 x 1080 canvas (px). The same list is written
  * to a native PowerPoint file (editable text and shapes, on-click entrance animations), and
  * to an HTML page with identical geometry (for the PDF, preview images and the browser deck).

Every element has a click group ``g`` (0 = visible when the slide opens, 1.. = revealed by the
1st, 2nd, ... click) and an entrance effect (``fade``, ``wipe`` from the left, ``rise`` = wipe from
the bottom). Elements in the same group start together, staggered by ``delay`` milliseconds.
"""
from __future__ import annotations

import html
from dataclasses import dataclass, field
from typing import List, Optional, Sequence, Tuple

from lxml import etree
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Pt

import os

W, H = 1920, 1080
ASSET_BASE = '.'
EMU_PER_PX = 6350            # 12192000 EMU (13.333 in) / 1920 px
PT_PER_PX = 0.5              # 960 pt / 1920 px
SANS, MONO = 'Inter', 'JetBrains Mono'

# Dashboard palette (controller/static/index.html, light theme)
BG, SURFACE, CARD, LINE = '#FFFFFF', '#FFFFFF', '#F3F5F7', '#DCE1E6'
INK, INK2, DIM, MUTED = '#1F2328', '#4D4D4D', '#646B73', '#9AA1A9'
# Computer Engineering department colours: cyan (#58C7DC; #1A8AA0 for text and thin lines) and charcoal (#4D4D4D).
# The name VIOLET is kept for the accent so the slide code reads unchanged.
VIOLET, CYAN, EMERALD, AMBER, ROSE = '#1A8AA0', '#58C7DC', '#2E8B57', '#C98A2B', '#C0392B'
VIOLET_BG = '#EAF7FA'


@dataclass
class El:
    kind: str                       # rect | text | line | oval | image | poly
    x: float = 0
    y: float = 0
    w: float = 0
    h: float = 0
    g: int = 0
    anim: str = 'fade'
    delay: int = 0
    # style
    fill: Optional[str] = None
    stroke: Optional[str] = None
    stroke_w: float = 0
    radius: float = 0
    shadow: bool = False
    dash: bool = False
    arrow: bool = False
    # text
    runs: list = field(default_factory=list)   # [[(text, {bold, color, mono, size})...] per paragraph]
    size: float = 28
    color: str = INK
    bold: bool = False
    font: str = SANS
    align: str = 'l'                # l | c | r
    valign: str = 't'               # t | m | b
    spacing: float = 0              # letter spacing in px
    line_h: float = 1.25
    # image / poly
    src: str = ''
    points: list = field(default_factory=list)


@dataclass
class Slide:
    elements: List[El] = field(default_factory=list)
    notes: str = ''
    title: str = ''

    def add(self, *els):
        for e in els:
            if isinstance(e, (list, tuple)):
                self.add(*e)
            elif e is not None:
                self.elements.append(e)
        return self


# ----------------------------------------------------------------------------------------------
# Element helpers
# ----------------------------------------------------------------------------------------------

def parse(text, **base):
    """'plain **bold** plain' -> runs; '\n' splits paragraphs. Colour runs with [[#RRGGBB|text]]."""
    import re
    paras = []
    for line in str(text).split('\n'):
        runs = []
        for tok in re.split(r'(\*\*.+?\*\*|\[\[#[0-9A-Fa-f]{6}\|.+?\]\])', line):
            if not tok:
                continue
            if tok.startswith('**'):
                runs.append((tok[2:-2], dict(base, bold=True)))
            elif tok.startswith('[[#'):
                col, t = tok[2:-2].split('|', 1)
                runs.append((t, dict(base, color=col, bold=True)))
            else:
                runs.append((tok, dict(base)))
        paras.append(runs)
    return paras


def text(x, y, w, h, s, size=28, color=INK, bold=False, mono=False, align='l', valign='t', spacing=0,
         g=0, anim='fade', delay=0, line_h=1.25, upper=False):
    # 'upper' marks a label: plain sans-serif, normal case, no letter spacing (no decorative kickers)
    if upper:
        mono, spacing = False, 0
    if mono:  # monospace only for numbers and code, not for sentences or labels
        letters = sum(ch.isalpha() for ch in str(s))
        if letters > 2 * sum(ch.isdigit() for ch in str(s)) and '=' not in str(s) and '·' not in str(s)[:3]:
            mono = False
    return El('text', x, y, w, h, g=g, anim=anim, delay=delay, runs=parse(str(s)), size=size, color=color, bold=bold,
              font=MONO if mono else SANS, align=align, valign=valign, spacing=spacing, line_h=line_h)


def rect(x, y, w, h, fill=SURFACE, stroke=None, stroke_w=0, radius=0, shadow=False, g=0, anim='fade', delay=0):
    return El('rect', x, y, w, h, g=g, anim=anim, delay=delay, fill=fill, stroke=stroke, stroke_w=stroke_w,
              radius=radius, shadow=shadow)


def card(x, y, w, h, g=0, delay=0, fill=SURFACE, stroke=LINE, accent=None, anim='fade'):
    out = [rect(x, y, w, h, fill=fill, stroke=stroke, stroke_w=1.5, radius=8, shadow=False, g=g, delay=delay, anim=anim)]
    if accent:
        out.append(rect(x, y + 16, 5, h - 32, fill=accent, radius=2, g=g, delay=delay, anim=anim))
    return out


def oval(x, y, w, h, fill=SURFACE, stroke=None, stroke_w=0, g=0, anim='fade', delay=0):
    return El('oval', x, y, w, h, g=g, anim=anim, delay=delay, fill=fill, stroke=stroke, stroke_w=stroke_w)


def line(x1, y1, x2, y2, color=MUTED, width=2, dash=False, arrow=False, g=0, anim='fade', delay=0):
    return El('line', x1, y1, x2 - x1, y2 - y1, g=g, anim=anim, delay=delay, stroke=color, stroke_w=width,
              dash=dash, arrow=arrow)


def image(x, y, w, h, src, g=0, anim='fade', delay=0, shadow=False, radius=0):
    return El('image', x, y, w, h, g=g, anim=anim, delay=delay, src=str(src), shadow=shadow, radius=radius)


def poly(points, color=VIOLET, width=3, g=0, anim='wipe', delay=0):
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    return El('poly', min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys), g=g, anim=anim, delay=delay,
              stroke=color, stroke_w=width, points=list(points))


def pill(x, y, label, color=VIOLET, size=20, g=0, delay=0, solid=False, w=None, h=None):
    w = w or (len(label) * size * 0.62 + 2.2 * size)
    h = h or size * 2.0
    fill = color if solid else _tint(color, 0.88)
    return [rect(x, y, w, h, fill=fill, stroke=None if solid else _tint(color, 0.6), stroke_w=1.5, radius=6,
                 g=g, delay=delay),
            text(x, y, w, h, label, size=size, bold=True, color='#FFFFFF' if solid else _shade(color, 0.15),
                 align='c', valign='m', g=g, delay=delay)]


def _rgb(c):
    c = c.lstrip('#')
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def _hex(r, g, b):
    return '#%02X%02X%02X' % (round(r), round(g), round(b))


def _tint(c, t):
    r, g, b = _rgb(c)
    return _hex(r + (255 - r) * t, g + (255 - g) * t, b + (255 - b) * t)


def _shade(c, t):
    r, g, b = _rgb(c)
    return _hex(r * (1 - t), g * (1 - t), b * (1 - t))


# ----------------------------------------------------------------------------------------------
# PowerPoint writer
# ----------------------------------------------------------------------------------------------

def _emu(v):
    return Emu(int(round(v * EMU_PER_PX)))


def _shadow_xml():
    return ('<a:effectLst xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
            '<a:outerShdw blurRad="152400" dist="25400" dir="5400000" algn="t" rotWithShape="0">'
            '<a:srgbClr val="0F172A"><a:alpha val="9000"/></a:srgbClr></a:outerShdw></a:effectLst>')


def _style_shape(shp, e):
    if e.fill:
        shp.fill.solid()
        shp.fill.fore_color.rgb = RGBColor(*_rgb(e.fill))
    else:
        shp.fill.background()
    if e.stroke and e.stroke_w:
        shp.line.color.rgb = RGBColor(*_rgb(e.stroke))
        shp.line.width = Pt(e.stroke_w * PT_PER_PX * 1.4)
    else:
        shp.line.fill.background()
    sppr = shp._element.spPr
    for old in sppr.findall(qn('a:effectLst')):
        sppr.remove(old)
    if e.shadow:
        sppr.append(etree.fromstring(_shadow_xml()))
    else:
        sppr.append(etree.fromstring('<a:effectLst xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"/>'))


def _fill_text(tf, e):
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = {'t': MSO_ANCHOR.TOP, 'm': MSO_ANCHOR.MIDDLE, 'b': MSO_ANCHOR.BOTTOM}[e.valign]
    for i, runs in enumerate(e.runs):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = {'l': PP_ALIGN.LEFT, 'c': PP_ALIGN.CENTER, 'r': PP_ALIGN.RIGHT}[e.align]
        p.line_spacing = e.line_h * 0.92
        if not runs:
            runs = [(' ', {})]
        for t, st in runs:
            r = p.add_run()
            r.text = t
            f = r.font
            f.name = MONO if st.get('mono') else e.font
            f.size = Pt(st.get('size', e.size) * PT_PER_PX)
            f.bold = bool(st.get('bold', e.bold))
            f.color.rgb = RGBColor(*_rgb(st.get('color', e.color)))
            rpr = r._r.get_or_add_rPr()
            if e.spacing:
                rpr.set('spc', str(int(e.spacing * PT_PER_PX * 100)))
            for tag in ('a:latin', 'a:cs'):
                el = rpr.find(qn(tag))
                if el is None:
                    el = etree.SubElement(rpr, qn(tag))
                el.set('typeface', f.name)


def _add_pptx_element(sl, e):
    shapes = sl.shapes
    if e.kind in ('rect', 'oval'):
        kind = MSO_SHAPE.OVAL if e.kind == 'oval' else (MSO_SHAPE.ROUNDED_RECTANGLE if e.radius else MSO_SHAPE.RECTANGLE)
        shp = shapes.add_shape(kind, _emu(e.x), _emu(e.y), _emu(max(e.w, 1)), _emu(max(e.h, 1)))
        if e.radius and e.kind == 'rect':
            shp.adjustments[0] = min(0.5, e.radius / max(1.0, min(e.w, e.h)))
        _style_shape(shp, e)
        shp.text_frame.text = ''
        return shp
    if e.kind == 'text':
        shp = shapes.add_textbox(_emu(e.x), _emu(e.y), _emu(max(e.w, 1)), _emu(max(e.h, 1)))
        _fill_text(shp.text_frame, e)
        return shp
    if e.kind == 'line':
        shp = shapes.add_connector(MSO_CONNECTOR.STRAIGHT, _emu(e.x), _emu(e.y), _emu(e.x + e.w), _emu(e.y + e.h))
        shp.line.color.rgb = RGBColor(*_rgb(e.stroke))
        shp.line.width = Pt(e.stroke_w * PT_PER_PX * 1.4)
        ln = shp.line._get_or_add_ln()
        if e.dash:
            etree.SubElement(ln, qn('a:prstDash')).set('val', 'dash')
        if e.arrow:
            t = etree.SubElement(ln, qn('a:tailEnd'))
            t.set('type', 'triangle'), t.set('w', 'med'), t.set('len', 'med')
        return shp
    if e.kind == 'image':
        src = e.src if os.path.isabs(e.src) else os.path.join(ASSET_BASE, e.src)
        shp = shapes.add_picture(src, _emu(e.x), _emu(e.y), _emu(e.w), _emu(e.h))
        if e.shadow:
            shp._element.spPr.append(etree.fromstring(_shadow_xml()))
        return shp
    if e.kind == 'poly':
        pts = [(_emu(px), _emu(py)) for px, py in e.points]
        fb = shapes.build_freeform(pts[0][0], pts[0][1], scale=1.0)
        fb.add_line_segments(pts[1:], close=False)
        shp = fb.convert_to_shape()
        shp.fill.background()
        shp.line.color.rgb = RGBColor(*_rgb(e.stroke))
        shp.line.width = Pt(e.stroke_w * PT_PER_PX * 1.4)
        return shp
    raise ValueError(e.kind)


_P = 'http://schemas.openxmlformats.org/presentationml/2006/main'
_EFFECT = {  # name: (presetID, presetSubtype, filter)
    'fade': (10, 0, 'fade'),
    'wipe': (22, 8, 'wipe(left)'),
    'rise': (22, 4, 'wipe(down)'),
}


def _timing_xml(groups):
    """groups: [[(spid, effect, delay_ms), ...] per click]. Returns <p:timing> for on-click entrances."""
    ids = iter(range(3, 100000))
    clicks = []
    for grp in groups:
        effects = []
        for k, (spid, eff, delay) in enumerate(grp):
            pid, sub, filt = _EFFECT.get(eff, _EFFECT['fade'])
            node = 'clickEffect' if k == 0 else 'withEffect'
            c1, c2, c3 = next(ids), next(ids), next(ids)
            dur = 450 if eff == 'fade' else 600
            effects.append(
                f'<p:par><p:cTn id="{c1}" presetID="{pid}" presetClass="entr" presetSubtype="{sub}" fill="hold" '
                f'nodeType="{node}"><p:stCondLst><p:cond delay="{int(delay)}"/></p:stCondLst><p:childTnLst>'
                f'<p:set><p:cBhvr><p:cTn id="{c2}" dur="1" fill="hold"><p:stCondLst><p:cond delay="0"/></p:stCondLst>'
                f'</p:cTn><p:tgtEl><p:spTgt spid="{spid}"/></p:tgtEl><p:attrNameLst><p:attrName>style.visibility'
                f'</p:attrName></p:attrNameLst></p:cBhvr><p:to><p:strVal val="visible"/></p:to></p:set>'
                f'<p:animEffect transition="in" filter="{filt}"><p:cBhvr><p:cTn id="{c3}" dur="{dur}"/>'
                f'<p:tgtEl><p:spTgt spid="{spid}"/></p:tgtEl></p:cBhvr></p:animEffect>'
                f'</p:childTnLst></p:cTn></p:par>')
        a, b = next(ids), next(ids)
        clicks.append(f'<p:par><p:cTn id="{a}" fill="hold"><p:stCondLst><p:cond delay="indefinite"/></p:stCondLst>'
                      f'<p:childTnLst><p:par><p:cTn id="{b}" fill="hold"><p:stCondLst><p:cond delay="0"/></p:stCondLst>'
                      f'<p:childTnLst>{"".join(effects)}</p:childTnLst></p:cTn></p:par></p:childTnLst></p:cTn></p:par>')
    return (f'<p:timing xmlns:p="{_P}"><p:tnLst><p:par><p:cTn id="1" dur="indefinite" restart="never" nodeType="tmRoot">'
            f'<p:childTnLst><p:seq concurrent="1" nextAc="seek"><p:cTn id="2" dur="indefinite" nodeType="mainSeq">'
            f'<p:childTnLst>{"".join(clicks)}</p:childTnLst></p:cTn>'
            f'<p:prevCondLst><p:cond evt="onPrev" delay="0"><p:tgtEl><p:sldTgt/></p:tgtEl></p:cond></p:prevCondLst>'
            f'<p:nextCondLst><p:cond evt="onNext" delay="0"><p:tgtEl><p:sldTgt/></p:tgtEl></p:cond></p:nextCondLst>'
            f'</p:seq></p:childTnLst></p:cTn></p:par></p:tnLst></p:timing>')


def _transition(slide_el):
    for old in slide_el.findall(qn('p:transition')):
        slide_el.remove(old)
    tr = etree.fromstring(f'<p:transition xmlns:p="{_P}" spd="med"><p:fade/></p:transition>')
    anchor = slide_el.find(qn('p:clrMapOvr'))
    if anchor is None:
        anchor = slide_el.find(qn('p:cSld'))
    anchor.addnext(tr)
    return tr


def write_pptx(slides: Sequence[Slide], path, background=None):
    prs = Presentation()
    prs.slide_width, prs.slide_height = Emu(W * EMU_PER_PX), Emu(H * EMU_PER_PX)
    layout = prs.slide_layouts[6]
    for s in slides:
        sl = prs.slides.add_slide(layout)
        if background:
            sl.shapes.add_picture(str(background), 0, 0, prs.slide_width, prs.slide_height)
        groups = {}
        for e in s.elements:
            shp = _add_pptx_element(sl, e)
            if e.g > 0:
                groups.setdefault(e.g, []).append((shp.shape_id, e.anim, e.delay))
        tr = _transition(sl._element)
        if groups:
            ordered = [sorted(groups[k], key=lambda t: t[2]) for k in sorted(groups)]
            tr.addnext(etree.fromstring(_timing_xml(ordered)))
        if s.notes:
            sl.notes_slide.notes_text_frame.text = s.notes
    prs.save(str(path))


# ----------------------------------------------------------------------------------------------
# HTML writer (same geometry; click/arrow keys reveal groups; ?static=1 shows everything)
# ----------------------------------------------------------------------------------------------

def _css_color(c):
    return c or 'transparent'


def _html_el(e):
    st = f'left:{e.x:.1f}px;top:{e.y:.1f}px;width:{max(e.w, 0):.1f}px;height:{max(e.h, 0):.1f}px;'
    attrs = f'data-g="{e.g}" data-a="{e.anim}" style="--d:{e.delay}ms;{{}}"'
    if e.kind in ('rect', 'oval'):
        css = st + f'background:{_css_color(e.fill)};'
        if e.stroke and e.stroke_w:
            css += f'border:{e.stroke_w}px solid {e.stroke};'
        css += f'border-radius:{"50%" if e.kind == "oval" else f"{e.radius}px"};'
        if e.shadow:
            css += 'box-shadow:0 4px 20px -2px rgba(15,23,42,.08),0 2px 6px -1px rgba(15,23,42,.04);'
        return f'<div class="el" {attrs.format(css)}></div>'
    if e.kind == 'text':
        css = st + (f"font-family:'{e.font}';font-size:{e.size}px;"
                    f'color:{e.color};font-weight:{700 if e.bold else 400};'
                    f'text-align:{ {"l": "left", "c": "center", "r": "right"}[e.align]};line-height:{e.line_h};'
                    f'letter-spacing:{e.spacing}px;display:flex;flex-direction:column;'
                    f'justify-content:{ {"t": "flex-start", "m": "center", "b": "flex-end"}[e.valign]};')
        paras = []
        for runs in e.runs:
            seg = ''.join(
                f'<span style="{"font-weight:700;" if st_.get("bold") else ""}{f"color:{st_["color"]};" if st_.get("color") else ""}'
                f'{f"font-size:{st_["size"]}px;" if st_.get("size") else ""}{"font-family:" + chr(39) + MONO + chr(39) + ";" if st_.get("mono") else ""}">'
                f'{html.escape(t)}</span>' for t, st_ in runs)
            paras.append(f'<p>{seg or "&nbsp;"}</p>')
        return f'<div class="el t" {attrs.format(css)}>{"".join(paras)}</div>'
    if e.kind == 'line':
        x1, y1, x2, y2 = e.x, e.y, e.x + e.w, e.y + e.h
        pad = 12
        lx, ly = min(x1, x2) - pad, min(y1, y2) - pad
        ww, hh = abs(x2 - x1) + 2 * pad, abs(y2 - y1) + 2 * pad
        mk = (f'<defs><marker id="m{id(e)}" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">'
              f'<path d="M0,0 L8,4 L0,8 z" fill="{e.stroke}"/></marker></defs>') if e.arrow else ''
        css = f'left:{lx:.1f}px;top:{ly:.1f}px;width:{ww:.1f}px;height:{hh:.1f}px;'
        return (f'<svg class="el" {attrs.format(css)} viewBox="0 0 {ww:.1f} {hh:.1f}">{mk}<line x1="{x1 - lx:.1f}" '
                f'y1="{y1 - ly:.1f}" x2="{x2 - lx:.1f}" y2="{y2 - ly:.1f}" stroke="{e.stroke}" stroke-width="{e.stroke_w}" '
                f'{"stroke-dasharray=\"10 8\"" if e.dash else ""} {f"marker-end=\"url(#m{id(e)})\"" if e.arrow else ""}/></svg>')
    if e.kind == 'image':
        css = st + (f'border-radius:{e.radius}px;' if e.radius else '') + (
            'box-shadow:0 20px 50px rgba(15,23,42,.18);' if e.shadow else '')
        return f'<img class="el" {attrs.format(css)} src="{html.escape(e.src)}">'
    if e.kind == 'poly':
        pad = 6
        lx, ly = e.x - pad, e.y - pad
        css = f'left:{lx:.1f}px;top:{ly:.1f}px;width:{e.w + 2 * pad:.1f}px;height:{e.h + 2 * pad:.1f}px;'
        pts = ' '.join(f'{px - lx:.1f},{py - ly:.1f}' for px, py in e.points)
        return (f'<svg class="el" {attrs.format(css)} viewBox="0 0 {e.w + 2 * pad:.1f} {e.h + 2 * pad:.1f}">'
                f'<polyline points="{pts}" fill="none" stroke="{e.stroke}" stroke-width="{e.stroke_w}" '
                f'stroke-linejoin="round"/></svg>')
    raise ValueError(e.kind)


HTML_CSS = """
@font-face{font-family:"Inter";src:url("assets/fonts/Inter-Variable.ttf") format("truetype");font-weight:100 900}
@font-face{font-family:"JetBrains Mono";src:url("assets/fonts/JetBrainsMono-Variable.ttf") format("truetype");font-weight:100 800}
*{box-sizing:border-box;margin:0;padding:0}
html,body{height:100%;background:#0B1020;overflow:hidden}
#deck{position:absolute;left:50%;top:50%;width:1920px;height:1080px}
.slide{position:absolute;inset:0;background:#FFFFFF;opacity:0;visibility:hidden;transition:opacity .4s}
.slide.active{opacity:1;visibility:visible}
.el{position:absolute;overflow:visible}
.el.t p{margin:0}
.el[data-g]:not([data-g="0"]){opacity:0}
.el.on{opacity:1!important;transition:opacity .45s ease var(--d),clip-path .6s ease var(--d)}
.el[data-a="wipe"]:not(.on){clip-path:inset(0 100% 0 0)}
.el[data-a="rise"]:not(.on){clip-path:inset(100% 0 0 0)}
.el.on[data-a="wipe"],.el.on[data-a="rise"]{clip-path:inset(0 0 0 0)}
body.static .el{opacity:1!important;clip-path:none!important;transition:none!important}
body.static .slide{transition:none}
@page{size:1920px 1080px;margin:0}
@media print{html,body{overflow:visible;background:white;height:auto}#deck{position:static;transform:none!important}
  .slide{position:relative;opacity:1!important;visibility:visible!important;width:1920px;height:1080px;break-after:page}
  .el{opacity:1!important;clip-path:none!important}}
"""

HTML_JS = """
const S=[...document.querySelectorAll('.slide')],deck=document.getElementById('deck');
const st=new URLSearchParams(location.search).get('static');if(st)document.body.classList.add('static');
let cur=0,step=0;
function fit(){const s=Math.min(innerWidth/1920,innerHeight/1080);deck.style.transform=`translate(-50%,-50%) scale(${s})`;}
function groups(i){return Math.max(0,...[...S[i].querySelectorAll('.el')].map(e=>+e.dataset.g||0));}
function paint(){S.forEach((s,i)=>s.classList.toggle('active',i===cur));
  S[cur].querySelectorAll('.el').forEach(e=>e.classList.toggle('on',(+e.dataset.g||0)<=step));
  history.replaceState(null,'','#'+(cur+1));}
function next(){if(!st&&step<groups(cur)){step++;}else if(cur<S.length-1){cur++;step=0;}paint();}
function prev(){if(step>0){step--;}else if(cur>0){cur--;step=groups(cur);}paint();}
addEventListener('keydown',e=>{if(['ArrowRight','PageDown',' ','Enter'].includes(e.key)){e.preventDefault();next();}
 else if(['ArrowLeft','PageUp','Backspace'].includes(e.key)){e.preventDefault();prev();}
 else if(e.key==='f'){document.fullscreenElement?document.exitFullscreen():document.documentElement.requestFullscreen();}});
addEventListener('click',e=>(e.clientX<innerWidth*0.25)?prev():next());
addEventListener('resize',fit);fit();cur=Math.max(0,(parseInt(location.hash.slice(1))||1)-1);step=st?99:0;paint();
"""


def write_html(slides: Sequence[Slide], path, title='Defense deck'):
    parts = []
    for s in slides:
        parts.append(f'<section class="slide" data-notes="{html.escape(s.notes)}">'
                     + ''.join(_html_el(e) for e in s.elements) + '</section>')
    page = (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{html.escape(title)}</title>'
            f'<meta name="viewport" content="width=device-width,initial-scale=1"><style>{HTML_CSS}</style></head>'
            f'<body><div id="deck">{"".join(parts)}</div><script>{HTML_JS}</script></body></html>')
    with open(path, 'w', encoding='utf-8') as f:
        f.write(page)
