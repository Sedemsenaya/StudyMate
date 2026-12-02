"""
One-page LeetCode math sheets (PNG), in the poster style: navy panel headers, the example drawn,
the math step by step with the real numbers, why it works, complexity, takeaway and a "your turn".
Every number and drawing comes from the lesson data (computed, checked), never from an image model.

    sheet_html(d) -> HTML text            render_pngs([(html, out_png), ...])  (Chromium via Playwright)
"""
import html
import math

NAVY = "#1f4e79"
HL, GOOD, BAD = "#ffec99", "#b2f2bb", "#ffc9c9"
PC = ["#e03131", "#1971c2", "#2f9e44", "#9c36b5"]


def esc(s):
    return html.escape(str(s))


def _t(x, y, s, size=16, color="#212529", anchor="middle", weight="normal", bg=False):
    box = ""
    if bg:
        w = len(str(s)) * size * 0.58 + 6
        x0 = x - w / 2 if anchor == "middle" else x if anchor == "start" else x - w
        box = f'<rect x="{x0:.1f}" y="{y - size * 0.7:.1f}" width="{w:.1f}" height="{size * 1.4:.1f}" fill="#ffffff" rx="3"/>'
    return box + (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{color}" text-anchor="{anchor}" '
            f'dominant-baseline="central" font-weight="{weight}">{esc(s)}</text>')


def _arrow_defs():
    return ('<defs>' + "".join(
        f'<marker id="ah{k}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
        f'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{c}"/></marker>'
        for k, c in enumerate(["#212529"] + PC)) + '</defs>')


def _line(x1, y1, x2, y2, color="#212529", k=0, arrow=True, w=2):
    m = f' marker-end="url(#ah{k})"' if arrow else ""
    return f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{color}" stroke-width="{w}"{m}/>'


def _fill(i, f, default="#ffffff"):
    if i in (f.get("bad") or []):
        return BAD
    if i in (f.get("hl") or []):
        return HL
    if i in (f.get("good") or []):
        return GOOD
    return default


def svg(f, scale=1.0):
    """An SVG drawing of one frame (same kinds as lc_draw). Returns '' when there is nothing to draw."""
    kind, v = f.get("kind"), f.get("struct")
    if not kind or v is None:
        return ""
    if kind == "tree" and isinstance(v, dict):
        from lc_draw import tree_nodes
        v = tree_nodes(v.get("tree") or [])
    try:
        body, w, h = {"array": _array, "string": _array, "grid": _grid, "tree": _tree, "ll": _ll1, "lls": _lls,
                  "board": _board, "table": _table}.get(kind, lambda f, v: ("", 0, 0))(f, v)
    except Exception:
        return ""
    if not body:
        return ""
    return (f'<svg viewBox="0 0 {w:.0f} {h:.0f}" width="{w * scale:.0f}" style="max-width:100%;height:auto">'
            f'{_arrow_defs()}{body}</svg>')


def _array(f, items):
    items = list(items)[:24]
    c, ptrs = 52, f.get("pointers") or {}
    out = []
    for i, val in enumerate(items):
        fill = _fill(i, f, HL if i in ptrs.values() else "#ffffff")
        out.append(f'<rect x="{i * c + 2}" y="2" width="{c - 4}" height="{c - 4}" fill="{fill}" stroke="#212529" '
                   f'stroke-width="1.5" rx="4"/>')
        s = val if isinstance(val, str) else f"{val:g}" if isinstance(val, float) else str(val)
        out.append(_t(i * c + c / 2, c / 2, s[:5], 20 if len(s) < 4 else 14))
        out.append(_t(i * c + c / 2, c + 10, i, 12, "#868e96"))
    at = {}
    for name, idx in ptrs.items():
        if isinstance(idx, int) and 0 <= idx < len(items):
            at.setdefault(idx, []).append(name)
    h = c + 22
    for idx, names in at.items():
        for j, name in enumerate(names):
            k = list(ptrs).index(name) % 4
            x = idx * c + c / 2 + (j - (len(names) - 1) / 2) * 18
            out.append(_line(x, c + 50, x, c + 22, PC[k], k + 1))
            out.append(_t(x, c + 60, name, 15, PC[k], weight="bold"))
            h = c + 72
    return "".join(out), max(1, len(items)) * c + 4, h


def _grid(f, rows):
    rows = rows[:12]
    c = 40
    colors = {"1": "#b2f2bb", "0": "#d0ebff", "X": "#ced4da", "O": "#fff3bf", "2": "#ffa8a8", "A": "#ffd8a8",
              "B": "#d0bfff", "C": "#99e9f2", "D": "#fcc2d7", "E": "#c0eb75"}
    hl, bad = [tuple(x) for x in f.get("hl") or []], [tuple(x) for x in f.get("bad") or []]
    out = []
    for r, row in enumerate(rows):
        for k, val in enumerate(row[:16]):
            s = str(val)
            fill = BAD if (r, k) in bad else HL if (r, k) in hl else colors.get(s, "#ffffff")
            out.append(f'<rect x="{k * c}" y="{r * c}" width="{c - 2}" height="{c - 2}" fill="{fill}" stroke="#868e96"/>')
            out.append(_t(k * c + c / 2 - 1, r * c + c / 2 - 1, s[:3], 15))
    return "".join(out), max(len(r) for r in rows) * c, len(rows) * c


def _tree(f, nodes):
    nodes = [(int(i), v) for i, v in nodes]
    if not nodes:
        return _t(60, 15, "empty tree", 16, "#868e96"), 120, 30
    levels = max(int(math.log2(i + 1)) for i, _ in nodes) + 1
    labels = {int(k): t for k, t in (f.get("labels") or {}).items()}
    w = max(320, 2 ** (levels - 1) * (110 if labels else 64))
    r, lh = 20, 84 if labels else 66
    pos = {}
    for i, _ in nodes:
        lvl = int(math.log2(i + 1))
        k = i + 1 - 2 ** lvl
        pos[i] = (w * (k + 0.5) / 2 ** lvl, r + 4 + lvl * lh)
    out = []
    for i, (x, y) in pos.items():
        p = (i - 1) // 2
        if i and p in pos:
            out.append(_line(pos[p][0], pos[p][1] + r, x, y - r, "#868e96", arrow=False, w=1.6))
    val = dict(nodes)
    for i, (x, y) in pos.items():
        fill = _fill(i, f, "#e7f5ff")
        out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{fill}" stroke="#1971c2" stroke-width="2"/>')
        out.append(_t(x, y, val[i], 17, weight="bold"))
        if i in labels:
            col = "#c92a2a" if i in (f.get("bad") or []) else "#2b8a3e" if i in (f.get("good") or []) else "#495057"
            out.append(_t(x, y + r + 12, labels[i], 13, col, bg=True))
    return "".join(out), w, (levels - 1) * lh + 2 * r + (30 if labels else 10)


def _ll1(f, v):
    vals = v.get("ll", v) if isinstance(v, dict) else v
    return _lls(f, [{"name": "", "vals": vals, "ptrs": f.get("pointers") or {}, "cycle": f.get("cycle")}])


def _lls(f, rows):
    rows = [r for r in rows if isinstance(r, dict)][:3]
    r, gap = 22, 30
    name_w = 76 if any(x.get("name") for x in rows) else 0
    out, y, wmax = [], 0, 120
    for row in rows:
        vals = list(row.get("vals") or [])[:12]
        ptrs = row.get("ptrs") or {}
        top = 40 if ptrs else 6
        cy = y + top + r
        if row.get("name"):
            out.append(_t(0, cy, row["name"], 14, "#868e96", "start"))
        xs = [name_w + r + i * (2 * r + gap) for i in range(len(vals))]
        for i, (x, val) in enumerate(zip(xs, vals)):
            fill = _fill(i, row, "#ffffff")
            out.append(f'<circle cx="{x}" cy="{cy}" r="{r}" fill="{fill}" stroke="#212529" stroke-width="2"/>')
            out.append(_t(x, cy, val, 16, weight="bold"))
            if i < len(vals) - 1:
                out.append(_line(x + r + 2, cy, xs[i + 1] - r - 3, cy))
        if not vals:
            out.append(_t(name_w, cy, "empty", 14, "#868e96", "start"))
        bottom = cy + r + 8
        cyc = row.get("cycle")
        if isinstance(cyc, int) and 0 <= cyc < len(vals) and len(vals) > 1:
            xa, xb = xs[-1], xs[cyc]
            out.append(f'<path d="M{xa},{cy + r + 2} Q{(xa + xb) / 2},{cy + r + 70} {xb},{cy + r + 3}" fill="none" '
                       f'stroke="#212529" stroke-width="2" marker-end="url(#ah0)"/>')
            bottom = cy + r + 46
        at = {}
        for name, idx in ptrs.items():
            if isinstance(idx, int) and 0 <= idx < len(vals):
                at.setdefault(idx, []).append(name)
        for idx, names in at.items():
            for j, name in enumerate(names):
                k = list(ptrs).index(name) % 4
                x = xs[idx] + (j - (len(names) - 1) / 2) * 20
                out.append(_line(x, cy - r - 26, x, cy - r - 4, PC[k], k + 1))
                out.append(_t(x, cy - r - 34, name, 14, PC[k], weight="bold"))
        wmax = max(wmax, (xs[-1] + r + 4) if xs else 160)
        y = bottom + 6
    return "".join(out), wmax, y


def _board(f, n):
    n = int(n)
    c = 44
    q = [tuple(x) for x in f.get("queens") or []]
    hl, bad = [tuple(x) for x in f.get("hl") or []], [tuple(x) for x in f.get("bad") or []]
    out = []
    for r in range(n):
        out.append(_t(10, 18 + r * c + c / 2, r, 12, "#868e96"))
        for k in range(n):
            base = "#f1e4c9" if (r + k) % 2 == 0 else "#d9b98b"
            fill = BAD if (r, k) in bad else HL if (r, k) in hl else base
            out.append(f'<rect x="{22 + k * c}" y="{18 + r * c}" width="{c}" height="{c}" fill="{fill}" stroke="#8d6e4a"/>')
            if (r, k) in q:
                out.append(_t(22 + k * c + c / 2, 18 + r * c + c / 2 + 1, "♛", 30, "#212529"))
    for k in range(n):
        out.append(_t(22 + k * c + c / 2, 8, k, 12, "#868e96"))
    return "".join(out), 24 + n * c, 20 + n * c


def _table(f, rows):
    rows = rows[:12]
    head = f.get("header") or {}
    rh, ch = head.get("rows"), head.get("cols")
    nc = max(len(r) for r in rows) if rows else 1
    widths = [max(46, max((len(str(r[k])) if k < len(r) and r[k] is not None else 1) for r in rows) * 11 + 18,
                  (len(str(ch[k])) * 10 + 16) if ch and k < len(ch) else 0) for k in range(nc)]
    ox, oy, hgt = (30 if rh else 0), (28 if ch else 0), 36
    hl, refs = [tuple(x) for x in f.get("hl") or []], [tuple(x) for x in f.get("refs") or []]
    xs = [ox + sum(widths[:k]) for k in range(nc + 1)]
    out = []
    if ch:
        for k, t in enumerate(ch[:nc]):
            out.append(f'<rect x="{xs[k]}" y="0" width="{widths[k]}" height="{oy}" fill="#dbe4f0" stroke="#adb5bd"/>')
            out.append(_t(xs[k] + widths[k] / 2, oy / 2, t, 14, NAVY, weight="bold"))
    for r, row in enumerate(rows):
        if rh and r < len(rh):
            out.append(_t(ox - 12, oy + r * hgt + hgt / 2, rh[r], 14, "#1971c2", weight="bold"))
        for k in range(nc):
            val = row[k] if k < len(row) else None
            fill = HL if (r, k) in hl else "#d0ebff" if (r, k) in refs else "#ffffff" if r % 2 == 0 else "#f8f9fa"
            out.append(f'<rect x="{xs[k]}" y="{oy + r * hgt}" width="{widths[k]}" height="{hgt}" fill="{fill}" '
                       f'stroke="#adb5bd"/>')
            if val is not None and val != "":
                out.append(_t(xs[k] + widths[k] / 2, oy + r * hgt + hgt / 2, val, 16))
    return "".join(out), xs[-1] + 2, oy + len(rows) * hgt + 2


# ====================================================================== the page

CSS = """
*{box-sizing:border-box} body{margin:0;background:#eef2f7;font-family:'Segoe UI',Roboto,'Helvetica Neue',Arial,sans-serif;
color:#212529} #sheet{width:1600px;padding:18px;display:grid;grid-template-columns:1fr 1fr 1fr;gap:14px}
.p{background:#fff;border:2px solid #1f4e79;border-radius:12px;overflow:hidden;display:flex;flex-direction:column}
.p h2{margin:0;background:#1f4e79;color:#fff;font-size:24px;padding:8px 16px;font-weight:700}
.b{padding:12px 16px;font-size:18px;line-height:1.4;flex:1} .span2{grid-column:span 2} .span3{grid-column:span 3}
.title{grid-column:span 3;display:flex;justify-content:space-between;align-items:baseline;padding:0 6px}
.title h1{margin:0;font-size:34px;color:#1f4e79} .title span{color:#495057;font-size:18px}
.eq{background:#e7f0fb;border:1px solid #a5c3e8;border-radius:10px;padding:10px 14px;font-size:21px;margin:8px 0;
font-family:'Cambria Math','Cambria','Times New Roman',serif}
ol{margin:4px 0;padding-left:26px} li{margin:3px 0} .pics{display:flex;gap:14px;flex-wrap:wrap;align-items:flex-start}
.pic{text-align:center;font-size:14px;color:#495057} .ok{color:#2b8a3e;font-weight:700} .bad{color:#c92a2a;font-weight:700}
.take{background:#ebfbee;border:1px solid #8ce99a;border-radius:10px;padding:12px;font-size:21px;font-weight:600}
.turn{background:#fff9db;border:1px solid #ffd43b;border-radius:10px;padding:10px 12px}
.muted{color:#868e96;font-size:15px} .num{font-family:Consolas,'Cascadia Code',monospace}
"""


def _steps_html(lines):
    return "<ol>" + "".join(f"<li>{_mark(esc(l))}</li>" for l in lines) + "</ol>"


def _mark(s):
    return s.replace("✓", '<span class="ok">✓</span>').replace("✗", '<span class="bad">✗</span>')


def sheet_html(d):
    ex, pr = d.get("ex") or {}, d.get("practice") or {}
    steps = ex.get("frames") or []
    lines = [f["math"] for f in steps if f.get("math")]
    if len(lines) > 12:
        lines = lines[:9] + ["…"] + lines[-2:]
    # pictures for the steps: the start, a middle step and the end (one picture for tables and boards)
    pics = []
    drawn = [f for f in steps if f.get("kind")]
    if drawn:
        if drawn[-1]["kind"] in ("table", "board", "grid", "tree") or len(drawn) < 3:
            pick = [len(drawn) - 1]
        else:
            pick = [0, len(drawn) // 2, len(drawn) - 1]
        for k in dict.fromkeys(pick):
            s = svg(drawn[k], 0.9 if len(pick) > 1 else 1.0)
            if s:
                pics.append(f'<div class="pic">{s}<div>step {steps.index(drawn[k]) + 1}</div></div>')
    ex_pic = svg(ex.get("frame") or {}) or ""
    pr_pic = svg(pr.get("frame") or {}) or ""
    time_, space = d.get("time", ""), d.get("space", "")
    nums = "".join(f"<div class='num'>{esc(x)}</div>" for x in d.get("cost_numbers", []) if not x.endswith("in numbers:"))
    check = ((f"<div>Output: <b class='num'>{esc(ex.get('answer', ''))}</b></div>" if ex.get("has_answer") else "") +
             f"<div>Expected: <b class='num'>{esc(ex.get('output', ''))}</b> "
             f"{'<span class=ok>✓ matches</span>' if ex.get('ok') else ''}</div>") if ex else ""
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>{CSS}</style></head><body>
<div id="sheet">
 <div class="title"><h1>{esc(d['title'])}</h1><span>{esc(d['difficulty'])} · {esc(d['category'])}</span></div>
 <div class="p"><h2>The Problem</h2><div class="b">{esc(d['short'])}</div></div>
 <div class="p"><h2>The Rule (math)</h2><div class="b"><div class="eq">{esc(d['eq'])}</div>{esc(d['idea'])}</div></div>
 <div class="p"><h2>Example</h2><div class="b"><div class="num">{esc(ex.get('input', ''))}</div>
   <div class="pics" style="justify-content:center;margin-top:8px">{ex_pic}</div>
   <div class="muted">Output: {esc(ex.get('output', ''))}</div></div></div>
 <div class="p span2"><h2>Step-by-Step, with the real numbers</h2><div class="b">
   <div class="pics">{''.join(pics)}</div>{_steps_html(lines)}</div></div>
 <div class="p"><h2>Check &amp; Why It Works</h2><div class="b">{check}
   <p>{esc(d['why'])}</p><div class="muted">{esc(ex.get('why', ''))}</div></div></div>
 <div class="p"><h2>Complexity</h2><div class="b"><div>Time: <b>{esc(time_)}</b></div>
   {f"<div>Space: <b>{esc(space)}</b></div>" if space else ""}<div style="margin-top:8px">{nums}</div></div></div>
 <div class="p"><h2>Takeaway</h2><div class="b"><div class="eq">{esc(d['eq'])}</div>
   <div class="take">✔ {esc(d['take'])}</div></div></div>
 <div class="p"><h2>Your Turn</h2><div class="b"><div class="turn">Work it out:
   <div class="num" style="margin:6px 0">{esc(pr.get('input', ''))}</div>
   <div class="pics" style="justify-content:center">{pr_pic}</div></div>
   <div class="muted" style="margin-top:8px;transform:rotate(180deg);text-align:right">answer: {esc(pr.get('output', ''))}</div>
 </div></div>
</div></body></html>"""


def render_pngs(jobs):
    """jobs: [(html text, png path)]. One Chromium for all of them."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1640, "height": 1000}, device_scale_factor=1)
        for text, out in jobs:
            pg.set_content(text, wait_until="load")
            pg.locator("#sheet").screenshot(path=str(out))
        b.close()
