"""Make main.pdf from main.tex without a LaTeX install: main.tex -> HTML (same text, tables, photos, look; the TikZ
diagrams redrawn as SVG below) -> Microsoft Edge prints it to PDF. Run twice internally so the table of contents gets
page numbers (read back from the first PDF's link destinations).

  python build_pdf.py            writes build/report.html and main.pdf next to main.tex

Overleaf (pdfLaTeX) remains the reference rendering of main.tex; this is a local preview that needs nothing installed.
Only handles the LaTeX this report uses. Unknown commands are listed at the end instead of silently dropped.
"""
import html, math, os, re, subprocess, sys, tempfile, zlib

HERE = os.path.dirname(os.path.abspath(__file__))
BUILD = os.path.join(HERE, 'build')
EDGE = [p for p in (r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',
                    r'C:\Program Files\Microsoft\Edge\Application\msedge.exe') if os.path.exists(p)]
UNKNOWN = set()
PROJ = re.search(r'\\newcommand\{\\ProjName\}\{([^}]*)\}', open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'main.tex'), encoding='utf-8').read()).group(1)   # from main.tex

# ============================================================ small parsing helpers
def group(s, i):
    """s[i] == '{': return (inside, index after the closing brace)."""
    assert s[i] == '{', s[i:i + 40]
    d = 0
    for j in range(i, len(s)):
        if s[j] == '\\':
            continue
        if s[j] == '{' and (j == 0 or s[j - 1] != '\\'): d += 1
        elif s[j] == '}' and s[j - 1] != '\\':
            d -= 1
            if d == 0: return s[i + 1:j], j + 1
    raise ValueError('unbalanced: ' + s[i:i + 60])

def opt(s, i):
    """optional [..] at s[i] (after spaces): (inside or None, index after)."""
    j = i
    while j < len(s) and s[j] == ' ': j += 1
    if j < len(s) and s[j] == '[':
        k = s.index(']', j)
        return s[j + 1:k], k + 1
    return None, i

def env_blocks(s, name):
    """yield (start, end, inner) for every \\begin{name}..\\end{name} (not nested)."""
    b, e = '\\begin{%s}' % name, '\\end{%s}' % name
    i = 0
    while True:
        a = s.find(b, i)
        if a < 0: return
        z = s.index(e, a)
        yield a, z + len(e), s[a + len(b):z]
        i = z + len(e)

PH = {}
def ph(kind, payload):
    k = '\x01%s%d\x01' % (kind, len(PH))
    PH[k] = (kind, payload)
    return k

def replace_envs(s, name, fn):
    out, i = [], 0
    for a, z, inner in list(env_blocks(s, name)):
        out.append(s[i:a]); out.append(fn(inner)); i = z
    out.append(s[i:])
    return ''.join(out)

# ============================================================ math (only what the report uses)
MSYM = {'le': '≤', 'ge': '≥', 'times': '×', 'approx': '≈', 'pm': '±', 'circ': '°', 'varphi': 'φ', 'theta': 'θ',
        'alpha': 'α', 'Omega': 'Ω', 'backslash': '\\', 'rightarrow': '→', 'cdot': '·', 'lVert': '‖', 'rVert': '‖',
        'qquad': '\u2003\u2003', 'quad': '\u2003', 'bmod': ' mod ', 'sin': 'sin', 'cos': 'cos', 'ldots': '…'}

def mtoken(s, i):
    """one math token at s[i] -> (html, next i)"""
    c = s[i]
    if c == '{':
        g, j = group(s, i); return mconv(g), j
    if c == '\\':
        m = re.match(r'\\([A-Za-z]+|.)', s[i:]); name = m.group(1); j = i + m.end()
        if name in MSYM:
            t = MSYM[name]
            return (('<span class="up">%s</span>' % t) if name in ('sin', 'cos') else t), j
        if name in ('mathrm', 'text', 'operatorname'):
            g, j = group(s, j)
            g = re.sub(r'\\([A-Za-z]+)', lambda m: MSYM.get(m.group(1), m.group(1)), g)
            return '<span class="up">%s</span>' % g.replace('\\,', '\u2009'), j
        if name == 'frac':
            a, j = group(s, j); b, j = group(s, j)
            fa, fb = mconv(a), mconv(b)
            wrap = lambda x, raw: ('(%s)' % x) if re.search(r'[+\-·]', raw) else x
            return '%s/%s' % (wrap(fa, a), wrap(fb, b)), j
        if name == 'sqrt':
            g, j = group(s, j); return '√(%s)' % mconv(g), j
        if name == 'hat':
            while s[j] == ' ': j += 1
            t, j = mtoken(s, j); return t + '\u0302', j
        if name in ('big', 'Big', 'left', 'right', '!'): return '', j
        if name == ',': return '\u2009', j
        if name in (';', ' '): return ' ', j
        if name in ('{', '}', '%', '_', '&'): return name, j
        UNKNOWN.add('math:' + name); return name, j
    if c in '_^':
        while s[i + 1] == ' ': i += 1
        if s[i + 1:i + 6] == '\\circ': return '°', i + 6
        t, j = mtoken(s, i + 1)
        tag = 'sub' if c == '_' else 'sup'
        return '<%s>%s</%s>' % (tag, t, tag), j
    if c.isalpha(): return '<i>%s</i>' % c, i + 1
    if c == '-': return '−', i + 1
    if c == '<': return '&lt;', i + 1
    if c == '>': return '&gt;', i + 1
    if c == '&': return '', i + 1
    if c == '~': return '\u00a0', i + 1
    return c, i + 1

def mconv(s):
    out, i = [], 0
    while i < len(s):
        t, i = mtoken(s, i); out.append(t)
    return ''.join(out)

MATRIX = ('<span class="mat"><span>cos α</span><span>−sin α</span><span>sin α</span><span>cos α</span></span>')

def display_math(inner, align=False):
    inner = re.sub(r'\\begin\{pmatrix\}.*?\\end\{pmatrix\}', '\x02', inner, flags=re.S)
    lines = re.split(r'\\\\', inner) if align else [inner]
    return ''.join('<div class="eq">%s</div>' % mconv(l.strip()).replace('\x02', MATRIX) for l in lines if l.strip())

# ============================================================ inline text
DROP0 = {'small', 'footnotesize', 'scriptsize', 'large', 'Large', 'normalsize', 'centering', 'par', 'noindent',
         'hfill', 'bfseries', 'itshape', 'selectfont', 'clearpage', 'tableofcontents', 'hdrow', 'linewidth'}
DROP1 = {'color', 'vspace', 'hspace', 'thispagestyle', 'label', 'addcontentsline', 'setcounter', 'columncolor'}

def inl(s, refs=None):
    refs = refs or {}
    out, i = [], 0
    while i < len(s):
        c = s[i]
        if c == '\x01':
            j = s.index('\x01', i + 1); out.append(render_ph(s[i:j + 1], refs)); i = j + 1; continue
        if c == '\\':
            m = re.match(r'\\([A-Za-z]+\*?|.)', s[i:]); name = m.group(1); j = i + m.end()
            if name[0].isalpha():
                while j < len(s) and s[j] in ' \t': j += 1
            if name in ('textbf', 'hd'):
                g, j = group(s, j); out.append('<b>%s</b>' % inl(g, refs))
            elif name in ('emph', 'textit'):
                g, j = group(s, j); out.append('<i>%s</i>' % inl(g, refs))
            elif name == 'code':
                g, j = group(s, j); out.append('<code>%s</code>' % html.escape(g))
            elif name == 'texttt':
                g, j = group(s, j); out.append('<code>%s</code>' % inl(g, refs))
            elif name == 'url':
                g, j = group(s, j); out.append('<a href="%s">%s</a>' % (html.escape(g), html.escape(g)))
            elif name == 'fillin':
                g, j = group(s, j); out.append('<span class="fill">%s</span>' % inl(g, refs))
            elif name == 'textcolor':
                _, j = group(s, j); g, j = group(s, j); out.append(inl(g, refs))
            elif name == 'ProjName':
                if s[j:j + 2] == '{}': j += 2
                out.append(PROJ)
            elif name == 'ref':
                g, j = group(s, j); out.append(refs.get(g, '??'))
            elif name == 'setcounter':
                _, j = group(s, j); _, j = group(s, j)
            elif name in DROP1 or name.rstrip('*') in DROP1:
                o, j = opt(s, j)
                if j < len(s) and s[j] == '{': _, j = group(s, j)
                if name.startswith('addcontentsline'):
                    for _ in range(2): _, j = group(s, j)
            elif name in DROP0: pass
            elif name == 'fontsize':
                _, j = group(s, j); _, j = group(s, j)
            elif name == 'rule':
                _, j = group(s, j); _, j = group(s, j)
            elif name == 'textmu': out.append('µ')
            elif name == 'textbackslash': out.append('\\')
            elif name == 'textbullet': out.append('•')
            elif name == '\\':
                _, j = opt(s, j); out.append('<br>')
            elif name == ',': out.append('\u2009')
            elif name in ('%', '_', '#', '$', '{', '}'): out.append(name)
            elif name == '&': out.append('&amp;')
            elif name == ' ': out.append(' ')
            else:
                UNKNOWN.add(name); out.append(html.escape(name))
            i = j; continue
        if c == '$':
            j = s.index('$', i + 1); out.append('<span class="m">%s</span>' % mconv(s[i + 1:j])); i = j + 1; continue
        if c in '{}': i += 1; continue
        if s.startswith('---', i): out.append('—'); i += 3; continue
        if s.startswith('--', i): out.append('–'); i += 2; continue
        if s.startswith('``', i): out.append('“'); i += 2; continue
        if s.startswith("''", i): out.append('”'); i += 2; continue
        if c == '~': out.append('\u00a0'); i += 1; continue
        out.append(html.escape(c, quote=False)); i += 1
    return ''.join(out)

# ============================================================ tables
def parse_spec(spec):
    cols, i = [], 0
    pre = ''
    while i < len(spec):
        c = spec[i]
        if c in '| ': i += 1; continue
        if c == '>':
            pre, i = group(spec, i + 1); continue
        if c in 'pP':
            w, i = group(spec, i + 1); cols.append(dict(w=w, label='labelbg' in pre)); pre = ''; continue
        if c in 'LX':
            cols.append(dict(w=None, label='labelbg' in pre)); pre = ''; i += 1; continue
        if c in 'lcr':
            cols.append(dict(w=None, label=False)); pre = ''; i += 1; continue
        if c == 'Y':           # stray, ignore with its group
            _, i = group(spec, i + 1); continue
        i += 1
    return cols

def split_cells(row):
    cells, cur, d, i = [], [], 0, 0
    while i < len(row):
        c = row[i]
        if c == '\\' and i + 1 < len(row): cur.append(row[i:i + 2]); i += 2; continue
        if c == '{': d += 1
        if c == '}': d -= 1
        if c == '&' and d == 0: cells.append(''.join(cur)); cur = []; i += 1; continue
        cur.append(c); i += 1
    cells.append(''.join(cur))
    return cells

def tabularx(inner):
    width, j = group(inner, 0)
    spec, j = group(inner, j)
    body = inner[j:]
    m = re.match(r'([\d.]*)\\linewidth', width.strip())
    pct = float(m.group(1) or 1) * 100 if m else 100
    return ph('TAB', dict(pct=pct, cols=parse_spec(spec), body=body))

def render_table(t, refs):
    rows = [r.strip() for r in re.split(r'\\\\(?:\[[^\]]*\])?', t['body'].replace('\\hline', ''))]
    rows = [r for r in rows if r]
    out = ['<table class="t" style="width:%g%%">' % t['pct'], '<colgroup>']
    for c in t['cols']:
        out.append('<col style="width:%s">' % c['w'].replace('cm', 'cm') if c['w'] else '<col>')
    out.append('</colgroup>')
    for r in rows:
        head = r.startswith('\\hdrow')
        if head: r = r[len('\\hdrow'):]
        cells = split_cells(r)
        tag = 'th' if head else 'td'
        out.append('<tr>' + ''.join('<%s%s>%s</%s>' % (tag, ' class="lab"' if (not head and k < len(t['cols']) and t['cols'][k]['label']) else '',
                                                        inl(c.strip(), refs), tag) for k, c in enumerate(cells)) + '</tr>')
    out.append('</table>')
    return ''.join(out)

# ============================================================ floats
def float_env(kind):
    return lambda inner: ph('FLT', dict(kind=kind, inner=inner))

def render_float(f, num, refs):
    inner = f['inner']
    cap = ''
    k = inner.find('\\caption{')
    if k >= 0:
        cap, _ = group(inner, k + len('\\caption'))
    parts = []
    for m in re.finditer(r'\\includegraphics(\[[^\]]*\])?\{([^}]*)\}|\x01[A-Z]+\d+\x01|\\\\(\[[^\]]*\])?', inner):
        if m.group(0).startswith('\x01'):
            parts.append(render_ph(m.group(0), refs))
        elif m.group(0).startswith('\\\\'):
            parts.append('<br>')
        else:
            o = m.group(1) or ''
            path = m.group(2)
            if path.endswith('.pdf'): path = path[:-4] + '.svg'
            style = ''
            mw = re.search(r'width=([\d.]+)\\linewidth', o); mh = re.search(r'height=([\d.]+)\\textheight', o)
            if mw: style = 'width:%g%%' % (float(mw.group(1)) * 100)
            if mh: style = 'height:%gmm' % (float(mh.group(1)) * 247)
            parts.append('<img src="../%s" style="%s">' % (path, style))
    label = 'Figure' if f['kind'] == 'figure' else 'Table'
    capd = '<div class="cap">%s %s: %s</div>' % (label, num, inl(cap, refs)) if cap else ''
    cls = 'fig' if f['kind'] == 'figure' else 'tbl'
    return '<div class="%s">%s%s</div>' % (cls, '<div class="imgs">%s</div>' % ''.join(parts) if f['kind'] == 'figure' else ''.join(parts), capd)

# ============================================================ placeholders
FLOATNUM = {}
def render_ph(key, refs):
    kind, p = PH[key]
    if kind == 'PRE': return '<pre>%s</pre>' % html.escape(p.strip('\n'))
    if kind == 'SVG': return SVGS[p]()
    if kind == 'MATH': return p
    if kind == 'TAB': return render_table(p, refs)
    if kind == 'FLT': return render_float(p, FLOATNUM.get(key, '?'), refs)
    if kind == 'ITEM':
        items = [x.strip() for x in p.split('\\item')[1:]]
        return '<ul>%s</ul>' % ''.join('<li>%s</li>' % inl(x, refs) for x in items)
    if kind == 'CALL': return '<div class="callout">%s</div>' % paras(p, refs)
    if kind == 'CENTER': return '<div class="center">%s</div>' % inl(p, refs)
    if kind == 'COVER': return render_cover(p, refs)
    if kind == 'TOC': return TOC_HTML[0]
    if kind == 'BREAK': return '<div class="pb"></div>'
    raise KeyError(kind)

BLOCKS = ('PRE', 'SVG', 'MATH', 'TAB', 'FLT', 'ITEM', 'CALL', 'CENTER', 'COVER', 'TOC', 'BREAK')
def paras(text, refs):
    """blank-line paragraphs; block placeholders stand on their own."""
    out = []
    for chunk in re.split(r'\n\s*\n', text):
        pieces = re.split(r'(\x01(?:%s)\d+\x01)' % '|'.join(BLOCKS), chunk)
        for pc in pieces:
            if not pc.strip(): continue
            if re.fullmatch(r'\x01[A-Z]+\d+\x01', pc.strip()):
                out.append(render_ph(pc.strip(), refs))
            else:
                t = inl(pc.strip(), refs).strip()
                if t: out.append('<p>%s</p>' % t)
    return '\n'.join(out)

def render_cover(inner, refs):
    sub = re.search(r'\\Large\\color\{subblue\}(.*?)\\par', inner).group(1)
    kind = re.search(r'\\large\\color\{capgray\}(.*?)\\par', inner).group(1)
    img = re.search(r'\\includegraphics\[[^\]]*\]\{([^}]*)\}', inner).group(1)
    cap = re.search(r'\\small\\itshape\\color\{capgray\}(.*?)\\par\}', inner, re.S).group(1)
    tabs = re.findall(r'\x01TAB\d+\x01', inner)
    team = re.search(r'\\large\\bfseries\\color\{navy\}(.*?)\\par', inner).group(1)
    return ('<div class="cover"><div class="ctitle">%s</div><div class="csub">%s</div><div class="crule"></div>'
            '<div class="ckind">%s</div><img class="cimg" src="../%s"><div class="ccap">%s</div>%s'
            '<div class="cteam">%s</div>%s</div>') % (
        PROJ, inl(sub), inl(kind), img, inl(cap), render_ph(tabs[0], refs), inl(team), render_ph(tabs[1], refs))

# ============================================================ SVG diagrams (the TikZ figures, redrawn)
C = dict(navy='#1B4F72', sub='#2E86C1', acc='#E67E22', gray='#7F8C8D', rule='#AAB7B8', text='#2C3E50',
         dgreen='#D5F0E3', dblue='#D6EAF8', dred='#FADBD8', dyellow='#FEF9E7', dpurple='#EFE6F5', dteal='#E8F8F5',
         dorange='#FDF0E6', dgray='#EAECEE', red='#9B2C2C', green='#2D7A4B')
DEFS = ('<defs><marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
        '<path d="M0,0 L10,5 L0,10 z" fill="%s"/></marker>'
        '<marker id="ahr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
        '<path d="M0,0 L10,5 L0,10 z" fill="%s"/></marker>'
        '<marker id="aho" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
        '<path d="M0,0 L10,5 L0,10 z" fill="%s"/></marker></defs>') % (C['navy'], C['red'], C['acc'])

def svg(w, h, body, width_pct):
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" style="width:%d%%;height:auto" '
            'font-family="Arial, Helvetica, sans-serif">%s%s</svg>') % (w, h, width_pct, DEFS, body)

def T(x, y, s, size=11, anchor='middle', weight='normal', fill=None, italic=False, rot=None):
    lines = s.split('\n')
    tr = ' transform="rotate(%g %g %g)"' % (rot, x, y) if rot else ''
    y0 = y - (len(lines) - 1) * size * 0.6
    sp = ''.join('<tspan x="%g" y="%g">%s</tspan>' % (x, y0 + k * size * 1.2, html.escape(l)) for k, l in enumerate(lines))
    return '<text text-anchor="%s" font-size="%g" font-weight="%s" fill="%s"%s%s dominant-baseline="middle">%s</text>' % (
        anchor, size, weight, fill or C['text'], ' font-style="italic"' if italic else '', tr, sp)

def R(x, y, w, h, fill, stroke, rx=4, sw=1, dash=None):
    return '<rect x="%g" y="%g" width="%g" height="%g" rx="%g" fill="%s" stroke="%s" stroke-width="%g"%s/>' % (
        x, y, w, h, rx, fill, stroke, sw, ' stroke-dasharray="%s"' % dash if dash else '')

def L(pts, stroke=None, sw=1.6, arrow=None, dash=None, start_arrow=False):
    d = 'M' + ' L'.join('%g,%g' % p for p in pts)
    m = ''
    if arrow: m = ' marker-end="url(#%s)"' % arrow
    if arrow and start_arrow: m += ' marker-start="url(#%s)"' % arrow
    return '<path d="%s" fill="none" stroke="%s" stroke-width="%g"%s%s/>' % (
        d, stroke or C['navy'], sw, m, ' stroke-dasharray="%s"' % dash if dash else '')

def fig_layers():
    rows = [('Host PC: web app (Web Serial) / host.py (pyserial)', 'dgreen'),
            ('USB serial line protocol: one command in, one JSON line out', 'dblue'),
            ('Command loop and settings (main.c, flash storage)', 'dred'),
            ('Pad-pair test: touch, classify, retry, verdict (tester.c)', 'dyellow'),
            ('Kinematics, homing, coordinated moves (motion.c)', 'dpurple'),
            ('MLP contact classifier 6-12-4 (ml.c)', 'dteal'),
            ('Drivers: half-step steppers, 50 Hz servo PWM, ADC features (hw.c)', 'dorange'),
            ('RP2040 hardware: GPIO, PWM slice, 12-bit ADC, flash', 'dgray')]
    b = [R(8, 8, 584, 400, '#FBFCFC', C['rule'], rx=0), T(300, 30, 'Software Architecture — Layered Design', 14, weight='bold', fill=C['navy'])]
    for k, (s, col) in enumerate(rows):
        y = 52 + k * 44
        if k: b.append(L([(300, y - 10), (300, y)], C['rule'], 1))
        b += [R(50, y, 500, 34, C[col], '#8FA3B0'), T(300, y + 17, s, 11.5, weight='bold')]
    return svg(600, 416, ''.join(b), 72)

def polar(P, ang, r): return (P[0] + r * math.cos(math.radians(ang)), P[1] + r * math.sin(math.radians(ang)))

def fig_geometry():
    k = 2.4; X0, Y1, W_, H_ = -75, 80, 240, 158          # math frame, y up: x -75..165, y 80..-78
    M = lambda p: ((p[0] - X0) * k, (Y1 - p[1]) * k)
    arc = lambda c, r, a1, a2, col, mk: '<path d="M%g,%g A%g,%g 0 0 0 %g,%g" fill="none" stroke="%s" stroke-width="1.6" marker-end="url(#%s)"/>' % (
        *M(polar(c, a1, r)), r * k, r * k, *M(polar(c, a2, r)), col, mk)
    b = [R(0, 0, W_ * k, H_ * k, '#F4F7F9', 'none', rx=0), T(*M((-72, 74)), 'Polar Geometry — Top View (mm)', 13, weight='bold', fill=C['navy'], anchor='start')]
    O = (0, 0); P = (100, 0); ARM = 192
    cx, cy = M(O)
    b.append('<circle cx="%g" cy="%g" r="%g" fill="#FBEDED" stroke="%s" stroke-width="1.6"/>' % (cx, cy, 58.5 * k, C['red']))
    b.append(T(*M((-72, -62)), 'turntable, 78T', 10, fill=C['red'], anchor='start'))
    a = math.radians(-20)
    corners = [(x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a)) for x, y in ((-35, -30), (35, -30), (35, 30), (-35, 30))]
    b.append('<polygon points="%s" fill="#E3F4E8" stroke="%s" stroke-width="1.2"/>' % (' '.join('%g,%g' % M(p) for p in corners), C['green']))
    b.append(T(*M((-14, 22)), 'board under test', 10, fill=C['green'], rot=20))
    b.append('<circle cx="%g" cy="%g" r="3" fill="black"/>' % M(O)); b.append(T(cx - 4, cy - 10, 'O', 10))
    b.append(L([M(P), M(O)], C['rule'], 1.2, dash='5,4'))
    b.append(L([M(P), M(polar(P, ARM, 140))], C['sub'], 3))
    b.append('<circle cx="%g" cy="%g" r="4.5" fill="%s"/>' % (*M(P), C['navy'])); b.append(T(*M((104, 6)), 'arm pivot P', 10, anchor='start'))
    b.append(arc(P, 30, 180, ARM, C['acc'], 'aho')); b.append(T(*M(polar(P, 186, 38)), 'φ', 13, fill=C['acc']))
    b.append(arc(O, 66, 30, 60, C['red'], 'ahr')); b.append(T(*M(polar(O, 45, 74)), 'θ', 13, fill=C['red']))
    T2, T1 = polar(P, ARM, 75), polar(P, ARM, 110)
    for t, lab in ((T2, 'pad A, probe 2'), (T1, 'pad B, probe 1')):
        b.append('<circle cx="%g" cy="%g" r="5" fill="#A93226"/>' % M(t))
        b.append(T(*M(polar(t, ARM - 90, 7)), lab, 10))
    for off, tip, lab in ((10, T2, 'r₂ (near)'), (20, T1, 'r₁ = r₂ + L (far)')):
        s_, e_ = polar(P, ARM + 90, off), polar(tip, ARM + 90, off)
        b.append(L([M(s_), M(e_)], C['navy'], 1.2, arrow='ah', start_arrow=True))
        mid = polar(((s_[0] + e_[0]) / 2, (s_[1] + e_[1]) / 2), ARM + 90, 4.5)
        b.append(T(*M(mid), lab, 10, rot=-(ARM - 180)))
    b.append(L([M((0, -68)), M((100, -68))], '#333', 1, arrow='ah', start_arrow=True)); b.append(T(*M((50, -73)), 'S = 100', 10))
    return svg(W_ * k, H_ * k, ''.join(b), 78)

def fig_workspace():
    k = 2.2; X0, Y1 = -80, 70
    # canvas: x -80..170, y 70..-82
    M = lambda p: ((p[0] - X0) * k, (Y1 - p[1]) * k)
    P = (100, 0); O = (0, 0)
    b = [R(0, 0, 250 * k, 152 * k, '#F4F7F9', 'none', rx=0), T(*M((95, 62)), 'Reachable Region', 13, weight='bold', fill=C['navy'])]
    a1, a2 = M(polar(P, 155, 62)), M(polar(P, 205, 62)); b1, b2 = M(polar(P, 205, 138)), M(polar(P, 155, 138))
    b.append('<path d="M%g,%g A%g,%g 0 0 0 %g,%g L%g,%g A%g,%g 0 0 1 %g,%g Z" fill="#BFDDF2" stroke="%s" stroke-width="1.2"/>' % (
        *a1, 62 * k, 62 * k, *a2, *b1, 138 * k, 138 * k, *b2, C['sub']))
    cx, cy = M(O)
    b.append('<circle cx="%g" cy="%g" r="%g" fill="none" stroke="%s" stroke-width="1.6"/>' % (cx, cy, 58.5 * k, C['red']))
    b.append('<circle cx="%g" cy="%g" r="%g" fill="none" stroke="%s" stroke-width="2.4" stroke-dasharray="7,5"/>' % (cx, cy, 59.5 * k, C['acc']))
    x0, y0 = M((-38.5, 38.5)); b.append(R(x0, y0, 77 * k, 77 * k, 'none', C['green'], rx=0, sw=1.2, dash='5,4'))
    b.append('<circle cx="%g" cy="%g" r="3" fill="black"/>' % (cx, cy)); b.append('<circle cx="%g" cy="%g" r="4.5" fill="%s"/>' % (*M(P), C['navy']))
    b.append(T(M(P)[0] + 8, M(P)[1] - 8, 'pivot', 10, anchor='start'))
    b.append(T(*M((100, -52)), 'tip region at one table angle\nr = 62–138 mm, φ = ±25°', 10, fill=C['sub']))
    b.append(T(*M((-62, -74)), 'reach: 59.5 mm from the table centre (orange)', 10, fill=C['acc'], anchor='start'))
    b.append(T(*M((-62, -66)), '77 × 77 mm clamp limit (dashed square)', 10, fill=C['green'], anchor='start'))
    return svg(250 * k, 152 * k, ''.join(b), 72)

def fig_flow():
    cx, bw = 300, 300
    b = []
    def box(y, s, x=cx, w=bw, h=34, fill=C['dblue'], stroke=C['sub']):
        b.append(R(x - w / 2, y, w, h, fill, stroke)); b.append(T(x, y + h / 2, s, 11))
    rows = [('PAIR id A B expect', 14), ('Homed? Add board offset, kin_solve_near()', 68), ('motion_goto(): lift to 10 mm, four steppers together', 122),
            ('Touch: lower to touch − press − extra, wait 120 ms', 176), ('Measure 64 samples → 6 features → MLP', 230)]
    for s, y in rows: box(y, s)
    b[1] = b[1].replace('>PAIR id A B expect<', ' font-weight="bold">PAIR id A B expect<')
    for (_, y1), (_, y2) in zip(rows, rows[1:]): b.append(L([(cx, y1 + 34), (cx, y2 - 2)], arrow='ah'))
    dy = 340
    b.append('<polygon points="%g,%g %g,%g %g,%g %g,%g" fill="%s" stroke="%s" stroke-width="1.2"/>' % (
        cx, dy - 50, cx + 170, dy, cx, dy + 50, cx - 170, dy, C['dorange'], C['acc']))
    b.append(T(cx, dy, 'confident (≥ 0.8) and not BAD_CONTACT,\nor 4th touch?', 11))
    b.append(L([(cx, 264), (cx, dy - 52)], arrow='ah'))
    box(424, 'Lift, verdict, one JSON line')
    b.append(L([(cx, dy + 50), (cx, 422)], arrow='ah')); b.append(T(cx + 14, 407, 'yes', 10, anchor='start'))
    b.append(R(500, dy - 34, 200, 68, C['dblue'], C['sub'])); b.append(T(600, dy, 'Retry\nBAD_CONTACT: press 0.5 mm harder\n(at most 2 mm); otherwise:\nlift and retouch', 10.5))
    b.append(L([(cx + 170, dy), (498, dy)], arrow='ah')); b.append(T(cx + 185, dy - 12, 'no', 10))
    b.append(L([(600, dy - 34), (600, 193), (cx + bw / 2 + 2, 193)], arrow='ah'))
    b.append(R(10, 68, 100, 34, C['dred'], '#922B21')); b.append(T(60, 85, 'error / SKIP', 11))
    b.append(L([(cx - bw / 2, 85), (112, 85)], arrow='ah')); b.append(T(60, 50, 'not homed /\nunreachable', 10))
    return svg(720, 470, ''.join(b), 86)

def zig(p, q, n=6, amp=6):
    (x1, y1), (x2, y2) = p, q
    L_ = math.hypot(x2 - x1, y2 - y1); ux, uy = (x2 - x1) / L_, (y2 - y1) / L_; nx, ny = -uy, ux
    pts = [p]
    for i in range(1, 2 * n):
        t = i / (2 * n); s = amp if i % 2 else -amp
        pts.append((x1 + ux * L_ * t + nx * s, y1 + uy * L_ * t + ny * s))
    pts.append(q)
    return L(pts, '#222', 1.6)

def fig_circuit():
    x = 250
    b = [T(x, 18, '3V3', 12, weight='bold'), L([(x, 28), (x, 50)], '#222', 1.6), zig((x, 50), (x, 112)), L([(x, 112), (x, 150)], '#222', 1.6),
         T(x - 16, 81, 'R1 = 2.35 kΩ', 11, anchor='end'),
         '<circle cx="%g" cy="150" r="4" fill="#222"/>' % x, T(x - 12, 150, 'PROBE_A', 11, anchor='end'),
         L([(x, 150), (x + 65, 150)], '#222', 1.6), zig((x + 65, 150), (x + 145, 150)), L([(x + 145, 150), (x + 220, 150)], '#222', 1.6),
         T(x + 105, 132, 'R2 = 10 kΩ', 11), T(x + 228, 150, 'ADC0 (GPIO 26)', 11, anchor='start'),
         L([(x, 150), (x, 190)], '#222', 1.6), zig((x, 190), (x, 252)), L([(x, 252), (x, 282)], '#222', 1.6),
         L([(x - 16, 282), (x + 16, 282)], '#222', 2), L([(x - 10, 288), (x + 10, 288)], '#222', 2), L([(x - 4, 294), (x + 4, 294)], '#222', 2),
         T(x - 36, 221, 'Rx (pads and trace under test)', 11, anchor='end'),
         R(x - 28, 180, 56, 82, 'none', C['gray'], rx=2, sw=1, dash='5,4'), T(x + 36, 221, 'two probe tips on the board', 10, anchor='start', fill=C['gray'])]
    return svg(640, 305, ''.join(b), 76)

def fig_timing():
    X = lambda t: 60 + t * 46; Y = lambda v: 200 - v * 58
    b = [T(330, 16, 'One Touch — Lift Height and Sampling Window', 13, weight='bold', fill=C['navy']),
         L([(X(0), Y(0)), (X(12.3), Y(0))], '#222', 1.2, arrow='ah'), T(X(12.3) + 6, Y(0), 'time', 10, anchor='start'),
         L([(X(0), Y(0)), (X(0), Y(2.9))], '#222', 1.2, arrow='ah'), T(X(0), Y(2.9) - 10, 'lift', 10),
         L([(X(t), Y(v)) for t, v in ((0, 2.5), (0.3, 2.5), (4.3, 0.5), (8.6, 0.5), (9.8, 1.15), (12, 1.15))], C['navy'], 2.6),
         T(X(0) - 6, Y(2.5), '10 mm', 10, anchor='end'), T(X(0) - 6, Y(0.5), '2 mm', 10, anchor='end')]
    for t in (4.3, 5.55, 6.15): b.append(L([(X(t), Y(0)), (X(t), Y(2.6))], C['gray'], 1, dash='4,3'))
    b += [T(X(2.3), Y(2.55), 'ramp 10 mm/s\n0.8 s', 10), T(X(4.92), Y(1.95), 'servo\nsettle\n250 ms', 10), T(X(5.85), Y(1.45), '120\nms', 10)]
    for i in range(16): b.append(L([(X(6.2) + i * 2.6, Y(0.6)), (X(6.2) + i * 2.6, Y(0.95))], '#A93226', 1.6))
    b += [T(X(6.9), Y(1.75), '64 samples, 20 µs apart', 10, anchor='start', fill='#A93226'),
          T(X(6.9), Y(1.5), '(window ≈ 1.5 ms, drawn wider)', 10, anchor='start', fill='#A93226'), T(X(10.9), Y(1.6), 'untouch: +1.5 mm', 10)]
    return svg(680, 215, ''.join(b), 86)

def fig_mlp():
    ins = ['v_mean', 'v_std', 'v_min', 'v_max', 'v_drift', 'log10_r']; outs = ['CONNECTED', 'OPEN', 'RESISTIVE', 'BAD_CONTACT']
    I = [(170, 70 + k * 46) for k in range(6)]; H = [(310, 46 + k * 25) for k in range(12)]; O = [(450, 100 + k * 56) for k in range(4)]
    b = [T(310, 18, 'MLP 6 – 12 ReLU – 4 softmax (136 weights + 12 normalisation values)', 12.5, weight='bold', fill=C['navy'])]
    for p in I:
        for q in H: b.append(L([p, q], '#C5D3DE', 0.7))
    for p in H:
        for q in O: b.append(L([p, q], '#C5D3DE', 0.7))
    for p, n in zip(I, ins): b += ['<circle cx="%g" cy="%g" r="9" fill="%s" stroke="%s"/>' % (*p, C['dblue'], C['navy']), T(p[0] - 16, p[1], n, 10.5, anchor='end')]
    for p in H: b.append('<circle cx="%g" cy="%g" r="7.5" fill="%s" stroke="%s"/>' % (*p, C['dyellow'], C['navy']))
    for p, n in zip(O, outs): b += ['<circle cx="%g" cy="%g" r="9" fill="%s" stroke="%s"/>' % (*p, C['dgreen'], C['navy']), T(p[0] + 16, p[1], n, 10.5, anchor='start')]
    return svg(620, 340, ''.join(b), 74)

def fig_dataflow():
    W, H_, gx = 122, 48, 14
    xs = [10 + k * (W + gx) for k in range(5)]
    b = []
    def box(x, y, s, col):
        b.append(R(x, y, W, H_, C[col], '#7F9DB5')); b.append(T(x + W / 2, y + H_ / 2, s, 10.5, weight='bold'))
    r1, r2 = 10, 110
    box(xs[0], r1, 'Gerbers +\nIPC-D-356', 'dgreen'); box(xs[1], r1, 'pairs\n(MST + isolation)', 'dblue')
    box(xs[2], r1, 'plan\n(2-opt)', 'dyellow'); box(xs[3], r1, 'run: PAIR\nper row', 'dred')
    box(xs[1], r2, 'MuJoCo sim\nfrom CAD', 'dpurple'); box(xs[2], r2, 'train + test\nMLP (15 s)', 'dteal')
    box(xs[3], r2, 'tester: move,\ntouch, MLP, retry', 'dorange'); box(xs[4], r2, 'results.csv\nPASS/FAIL/RETEST', 'dgray')
    for a, c in ((0, 1), (1, 2), (2, 3)): b.append(L([(xs[a] + W, r1 + H_ / 2), (xs[c] - 2, r1 + H_ / 2)], arrow='ah'))
    for a, c in ((1, 2), (2, 3), (3, 4)): b.append(L([(xs[a] + W, r2 + H_ / 2), (xs[c] - 2, r2 + H_ / 2)], arrow='ah'))
    b.append(T((xs[2] + W + xs[3]) / 2, r2 + H_ / 2 + 12, 'USB', 9.5))
    b.append(L([(xs[0] + W / 2, r1 + H_), (xs[0] + W / 2, r2 + H_ / 2), (xs[1] - 2, r2 + H_ / 2)], arrow='ah'))
    b.append(L([(xs[3] + W / 2, r1 + H_), (xs[3] + W / 2, r2 - 2)], arrow='ah'))
    return svg(xs[4] + W + 10, r2 + H_ + 10, ''.join(b), 96)

# TikZ pictures in document order -> their SVG versions
SVGS = [fig_layers, fig_geometry, fig_workspace, fig_flow, fig_circuit, fig_timing, fig_mlp, fig_dataflow]

# ============================================================ CSS
CSS = r"""
@page { size: A4; margin: 24mm 24mm 22mm 24mm;
  @top-left { content: "%(proj)s — Automated Bare-PCB Electrical Test System"; font: 8pt Arial; color: #7F8C8D;
              border-bottom: 0.8pt solid #1B4F72; vertical-align: bottom; padding-bottom: 3pt; }
  @top-center { content: ""; border-bottom: 0.8pt solid #1B4F72; }
  @top-right { content: "Technical Documentation Report"; font: 8pt Arial; color: #7F8C8D;
               border-bottom: 0.8pt solid #1B4F72; vertical-align: bottom; padding-bottom: 3pt; }
  @bottom-center { content: "Page " counter(page); font: 8pt Arial; color: #7F8C8D; border-top: 0.4pt solid #AAB7B8;
                   vertical-align: top; padding-top: 4pt; } }
@page cover { @top-left { content: none; border: none } @top-center { content: none; border: none }
              @top-right { content: none; border: none } @bottom-center { content: none; border: none } }
html { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
body { font-family: Arial, Helvetica, sans-serif; font-size: 10.5pt; line-height: 1.42; color: #2C3E50; margin: 0; }
p { margin: 0 0 7pt 0; text-align: justify; }
h1 { font-size: 22pt; color: #1B4F72; margin: 18pt 0 0 0; padding-bottom: 4pt; border-bottom: 2.4pt solid #E67E22;
     break-after: avoid; page-break-after: avoid; }
.h1r { border-bottom: 0.6pt solid #7FA7C2; margin: 2pt 0 11pt 0; break-before: avoid; }
h2 { font-size: 14.5pt; color: #2E86C1; margin: 13pt 0 5pt 0; break-after: avoid; page-break-after: avoid; }
h3 { font-size: 11.5pt; color: #111; margin: 10pt 0 4pt 0; break-after: avoid; page-break-after: avoid; }
ul { margin: 2pt 0 8pt 0; padding-left: 1.3em; } li { margin-bottom: 3pt; text-align: justify; }
code { font-family: Consolas, "Courier New", monospace; font-size: 0.9em; }
pre { font-family: Consolas, "Courier New", monospace; font-size: 8.3pt; line-height: 1.32; background: #F4F6F7;
      border: 0.6pt solid #AAB7B8; padding: 7pt 9pt; margin: 6pt 0 9pt 0; white-space: pre-wrap; break-inside: avoid; }
table.t { border-collapse: collapse; margin: 6pt auto 0 auto; font-size: 9.3pt; table-layout: fixed; }
table.t th { background: #2C3E50; color: #fff; text-align: left; padding: 5pt 6pt; border: 0.6pt solid #AAB7B8; }
table.t td { padding: 5pt 6pt; border: 0.6pt solid #AAB7B8; vertical-align: top; }
table.t td.lab { background: #EAF2F8; font-weight: bold; }
.tbl, .fig { break-inside: avoid; page-break-inside: avoid; margin: 8pt 0 12pt 0; text-align: center; }
.tbl table { text-align: left; }
.imgs img { max-width: 100%%; vertical-align: top; margin: 0 0.4%%; }
.imgs svg { display: block; margin: 0 auto; }
.cap { font-size: 9pt; font-style: italic; color: #7F8C8D; margin-top: 4pt; text-align: center; }
.callout { background: #EBF5FB; border: 0.6pt solid #2E86C1; border-left: 4pt solid #2E86C1; border-radius: 3pt;
           padding: 7pt 10pt; margin: 8pt 0 10pt 0; font-size: 9.5pt; break-inside: avoid; }
.callout p { margin: 0; text-align: left; }
.fill { background: #FFF1A1; font-style: italic; font-size: 0.92em; padding: 0 2pt; }
.center { text-align: center; font-size: 15pt; font-weight: bold; color: #1B4F72; margin: 4pt 6%% 10pt 6%%; line-height: 1.3; }
.m { font-family: "Cambria Math", Cambria, "Times New Roman", serif; white-space: nowrap; }
.eq { font-family: "Cambria Math", Cambria, "Times New Roman", serif; text-align: center; margin: 4pt 0; font-size: 11.5pt; }
.up { font-style: normal; }
.mat { display: inline-grid; grid-template-columns: auto auto; column-gap: 10pt; vertical-align: middle;
       border-left: 1pt solid #2C3E50; border-right: 1pt solid #2C3E50; border-radius: 6pt; padding: 0 6pt; font-size: 0.9em; }
.pb { break-after: page; }
.cover { page: cover; text-align: center; break-after: page; padding-top: 8mm; }
.ctitle { font-size: 40pt; font-weight: bold; color: #1B4F72; }
.csub { font-size: 16pt; color: #2E86C1; margin-top: 10pt; }
.crule { width: 42%%; margin: 14pt auto 8pt auto; border-bottom: 2pt solid #E67E22; }
.ckind { font-size: 13pt; color: #7F8C8D; margin-bottom: 14pt; }
.cimg { width: 82%%; }
.ccap { font-size: 9pt; font-style: italic; color: #7F8C8D; margin: 3pt 0 14pt 0; }
.cteam { font-size: 13pt; font-weight: bold; color: #1B4F72; margin: 16pt 0 6pt 0; }
.cover table.t { font-size: 9.5pt; text-align: left; }
.toc h1 { margin-top: 0; }
.toc a { color: inherit; text-decoration: none; }
.toc .e { display: flex; align-items: baseline; margin: 3pt 0; }
.toc .e.s2 { padding-left: 1.6em; font-size: 9.8pt; margin: 1.5pt 0; }
.toc .e .d { flex: 1; border-bottom: 1px dotted #7F8C8D; margin: 0 4pt; transform: translateY(-3pt); }
.toc .e .n { min-width: 1.6em; text-align: right; }
.toc { break-after: page; }
"""

# ============================================================ build
TOC_HTML = ['']

def build(pages=None):
    PH.clear(); FLOATNUM.clear()
    src = open(os.path.join(HERE, 'main.tex'), encoding='utf-8').read()
    body = src.split('\\begin{document}', 1)[1].split('\\end{document}', 1)[0]
    # verbatim first, then comments
    body = replace_envs(body, 'lstlisting', lambda s: ph('PRE', s))
    body = '\n'.join(re.sub(r'(?<!\\)%.*$', '', l) for l in body.split('\n'))
    # pictures in order
    n = [0]
    def pic(_):
        k = ph('SVG', n[0]); n[0] += 1; return k
    body = re.sub(r'\\begin\{(tikzpicture|circuitikz)\}.*?\\end\{\1\}', lambda m: pic(m), body, flags=re.S)
    assert n[0] == len(SVGS), 'TikZ pictures in main.tex (%d) and SVG drawings (%d) differ' % (n[0], len(SVGS))
    body = replace_envs(body, 'align*', lambda s: ph('MATH', display_math(s, align=True)))
    body = re.sub(r'(?<!\\)\\\[(.*?)\\\]', lambda m: ph('MATH', display_math(m.group(1))), body, flags=re.S)
    body = replace_envs(body, 'tabularx', tabularx)
    body = replace_envs(body, 'figure', float_env('figure'))
    body = replace_envs(body, 'table', float_env('table'))
    body = replace_envs(body, 'itemize', lambda s: ph('ITEM', s))
    body = replace_envs(body, 'callout', lambda s: ph('CALL', s))
    body = replace_envs(body, 'center', lambda s: ph('CENTER', s))
    body = replace_envs(body, 'titlepage', lambda s: ph('COVER', s))
    body = body.replace('\\tableofcontents', ph('TOC', None)).replace('\\clearpage', '')
    # strip position options from env begin lines like [H]
    # ---- numbering pass: headings and floats in order, labels
    refs, heads = {}, []
    sec = sub = subsub = 0; fig = tab = 0; last = None
    tok = re.compile(r'\\(section|subsection|subsubsection)(\*?)\{|\x01FLT\d+\x01|\\label\{([^}]*)\}')
    i = 0
    while True:
        m = tok.search(body, i)
        if not m: break
        if m.group(1):
            title, j = group(body, m.end() - 1)
            kind, star = m.group(1), m.group(2)
            if kind == 'section' and not star: sec += 1; sub = subsub = 0; fig = tab = 0; num = '%d' % sec
            elif kind == 'section': num = ''
            elif kind == 'subsection': sub += 1; subsub = 0; num = '%d.%d' % (sec, sub)
            else: subsub += 1; num = '%d.%d.%d' % (sec, sub, subsub)
            heads.append(dict(kind=kind, num=num, title=title, start=m.start(), end=j, id='h%d' % len(heads)))
            last = num; i = j
        elif m.group(0).startswith('\x01'):
            f = PH[m.group(0)][1]
            if f['kind'] == 'figure': fig += 1; num = '%d.%d' % (sec, fig)
            else: tab += 1; num = '%d.%d' % (sec, tab)
            FLOATNUM[m.group(0)] = num
            lm = re.search(r'\\label\{([^}]*)\}', f['inner'])
            if lm: refs[lm.group(1)] = num
            i = m.end()
        else:
            refs[m.group(3)] = last; i = m.end()
    # ---- table of contents
    toc = ['<div class="toc"><h1>Table of Contents</h1><div class="h1r"></div>']
    for h in heads:
        if h['kind'] == 'subsubsection': continue
        pg = str(pages.get(h['id'], '')) if pages else ''
        lab = ('%s. ' % h['num'] if h['kind'] == 'section' and h['num'] else ('%s ' % h['num'] if h['num'] else '')) + inl(h['title'])
        toc.append('<div class="e %s"><a href="#%s">%s</a><span class="d"></span><span class="n">%s</span></div>' % (
            's1' if h['kind'] == 'section' else 's2', h['id'], lab, pg))
    toc.append('</div>')
    TOC_HTML[0] = ''.join(toc)
    # ---- render: text between headings
    out, pos = [], 0
    for h in heads:
        out.append(paras(body[pos:h['start']], refs))
        t = inl(h['title'], refs)
        if h['kind'] == 'section':
            out.append('<h1 id="%s">%s%s</h1><div class="h1r"></div>' % (h['id'], ('%s. ' % h['num']) if h['num'] else '', t))
        elif h['kind'] == 'subsection':
            out.append('<h2 id="%s">%s %s</h2>' % (h['id'], h['num'], t))
        else:
            out.append('<h3 id="%s">%s %s</h3>' % (h['id'], h['num'], t))
        pos = h['end']
    out.append(paras(body[pos:], refs))
    doc = ('<!DOCTYPE html><html><head><meta charset="utf-8"><title>%s — Technical Documentation Report</title>'
           '<style>%s</style></head><body>%s</body></html>') % (PROJ, CSS % dict(proj=PROJ), '\n'.join(out))
    leftovers = re.findall(r'\\[A-Za-z]+', re.sub(r'<pre>.*?</pre>|<code>.*?</code>', '', doc, flags=re.S))
    return doc, heads, leftovers

def print_pdf(html_path, pdf_path):
    with tempfile.TemporaryDirectory() as prof:
        cmd = [EDGE[0], '--headless', '--disable-gpu', '--no-pdf-header-footer', '--user-data-dir=' + prof,
               '--virtual-time-budget=15000', '--run-all-compositor-stages-before-draw',
               '--print-to-pdf=' + pdf_path, 'file:///' + html_path.replace('\\', '/')]
        subprocess.run(cmd, check=True, capture_output=True, timeout=180)

def heading_pages(pdf_path, ids):
    """Page number of every named destination (heading id) in a Chromium PDF."""
    data = open(pdf_path, 'rb').read()
    objs = {int(m.group(1)): m.group(2) for m in re.finditer(rb'(\d+) 0 obj(.*?)endobj', data, re.S)}
    # object streams (PDF 1.5): unpack them too
    for num, body in list(objs.items()):
        if b'/Type /ObjStm' in body or b'/Type/ObjStm' in body:
            n = int(re.search(rb'/N (\d+)', body).group(1)); first = int(re.search(rb'/First (\d+)', body).group(1))
            raw = re.search(rb'stream\r?\n(.*)endstream', body, re.S).group(1)
            dec = zlib.decompress(raw)
            hdr = list(map(int, dec[:first].split()))
            for k in range(n):
                on, off = hdr[2 * k], hdr[2 * k + 1]
                end = hdr[2 * k + 3] if k + 1 < n else len(dec) - first
                objs[on] = dec[first + off:first + end]
    root = int(re.search(rb'/Root (\d+) 0 R', data).group(1))
    pages_ref = int(re.search(rb'/Pages (\d+) 0 R', objs[root]).group(1))
    order = []
    def walk(n):
        o = objs[n]
        kids = re.search(rb'/Kids\s*\[(.*?)\]', o, re.S)
        if kids and re.search(rb'/Type\s*/Pages', o):
            for k in re.findall(rb'(\d+) 0 R', kids.group(1)): walk(int(k))
        else: order.append(n)
    walk(pages_ref)
    index = {n: k + 1 for k, n in enumerate(order)}
    found = {}
    for o in objs.values():   # destinations: /hX [p 0 R /XYZ ...]  or  (hX) [p 0 R ...]
        for m in re.finditer(rb'[/(](h\d+)\)?\s*\[\s*(\d+) 0 R', o):
            found[m.group(1).decode()] = index.get(int(m.group(2)))
    return {i: found[i] for i in ids if found.get(i)}

def main():
    if not EDGE: sys.exit('Microsoft Edge not found')
    os.makedirs(BUILD, exist_ok=True)
    html_path = os.path.join(BUILD, 'report.html'); pdf_path = os.path.join(HERE, 'main.pdf')
    doc, heads, left = build()
    open(html_path, 'w', encoding='utf-8').write(doc)
    print_pdf(html_path, pdf_path)
    pages = heading_pages(pdf_path, [h['id'] for h in heads])
    print('pass 1: %d of %d headings located' % (len(pages), len(heads)))
    if pages:
        doc, heads, left = build(pages)
        open(html_path, 'w', encoding='utf-8').write(doc)
        print_pdf(html_path, pdf_path)
        pages2 = heading_pages(pdf_path, [h['id'] for h in heads])
        if pages2 != pages: print('note: page numbers moved in pass 2, re-run to settle')
    if UNKNOWN: print('unhandled LaTeX:', sorted(UNKNOWN))
    if left: print('leftover backslashes in HTML:', sorted(set(left))[:30])
    print('wrote', pdf_path)

if __name__ == '__main__':
    main()
