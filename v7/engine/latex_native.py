"""
StudyMate - draw a compiled LaTeX drawing as native Excalidraw strokes (hand-drawn, animated line by
line like every other StudyMate drawing) instead of pasting a picture.

    from latex_native import draw_native
    step = draw_native(cv, box, step, [pdf_stage1, pdf_stage2, ...], caption)

LaTeX still does the layout (tables, plots, circuits, molecules...). pdfvector reads the PDF's lines,
curves, fills and text; here they become Excalidraw lines / polygons / text in the scene's box:
  * table rules and fraction bars (thin filled boxes) -> one stroke
  * filled shapes (bars, pie slices, cell shading) -> a filled polygon, drawn first
  * curves -> smooth lines; long plotted curves are drawn with less wobble so they stay accurate
  * text -> the hand-drawn font, shrunk to the width LaTeX gave it so nothing overlaps
  * big brackets / roots -> drawn as strokes at their real height
Stages: an element appears in the stage where it first shows up (matched by its text or shape), so a
ledger still fills in row by row and a DFA still lights up state by state.
"""
import math
import re
from collections import Counter

from canvas import INK, MUTED, text_size
from pdfvector import vectorize

MIN_FONT = 11


def _bbox(pts):
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def _sig_path(p):
    pts = [q for sp in p["subpaths"] for q in sp]
    x0, y0, x1, y1 = _bbox(pts)
    return ("p", round(x1 - x0), round(y1 - y0), p.get("fill"), p.get("stroke"), len(p["subpaths"]))


def _sig_text(t):
    return ("t", t["s"].strip())


def _stages_of(vecs):
    """For every element of the last stage, the first stage it appears in."""
    final = vecs[-1]
    counts = [Counter([_sig_path(p) for p in v["paths"]] + [_sig_text(t) for t in v["texts"]]) for v in vecs]
    seen = Counter()
    out = {"paths": [], "texts": []}
    for kind, items, sig in (("paths", final["paths"], _sig_path), ("texts", final["texts"], _sig_text)):
        for it in items:
            s = sig(it)
            j = seen[s]
            seen[s] += 1
            st = next((k for k, c in enumerate(counts) if c[s] > j), len(vecs) - 1)
            out[kind].append(st)
    return out


def _col(c):
    if not c:
        return "transparent"
    c = c.lower()
    return INK if c in ("#000000", "#000") else c


def _fill_col(c):
    """LaTeX fills are often pale tints; keep them, but make pure black fills (arrow heads, dots) ink."""
    return _col(c)


def _bracket(cv, ch, x0, y0, x1, y1, step, col, sw):
    """A big delimiter drawn as a stroke from top (y0) to bottom (y1)."""
    w = max(4.0, (x1 - x0))
    h = y1 - y0
    if ch in "[":
        pts = [(x1, y0), (x0 + w * 0.25, y0), (x0 + w * 0.25, y1), (x1, y1)]
    elif ch == "]":
        pts = [(x0, y0), (x1 - w * 0.25, y0), (x1 - w * 0.25, y1), (x0, y1)]
    elif ch == "(":
        pts = [(x1, y0)] + [(x1 - w * 0.75 * math.sin(math.pi * k / 8), y0 + h * k / 8) for k in range(1, 8)] + [(x1, y1)]
    elif ch == ")":
        pts = [(x0, y0)] + [(x0 + w * 0.75 * math.sin(math.pi * k / 8), y0 + h * k / 8) for k in range(1, 8)] + [(x0, y1)]
    elif ch == "|":
        pts = [((x0 + x1) / 2, y0), ((x0 + x1) / 2, y1)]
    elif ch in "{}":
        m = (y0 + y1) / 2
        a, b = (x1, x0 + w * 0.5) if ch == "{" else (x0, x1 - w * 0.5)
        tip = x0 if ch == "{" else x1
        pts = [(a, y0), (b, y0 + h * 0.08), (b, m - h * 0.06), (tip, m), (b, m + h * 0.06), (b, y1 - h * 0.08), (a, y1)]
    elif ch == "√":
        pts = [(x0, y0 + h * 0.6), (x0 + w * 0.3, y0 + h * 0.55), (x0 + w * 0.55, y1), (x1, y0)]
    else:
        return False
    cv.line(pts, step, col, sw, roughness=0.6)
    return True


def draw_native(cv, box, step, pdfs, caption=""):
    """Draw the stages (compiled PDFs, last = complete) into box. Returns the next free step, or None
    when the PDF holds nothing to draw (the caller then pastes the picture instead)."""
    vecs = [vectorize(p) for p in pdfs]
    fin = vecs[-1]
    if not fin["paths"] and not fin["texts"]:
        return None
    stage = _stages_of(vecs)
    x0, y0, x1, y1 = box
    cap = 30 if caption else 0
    bw, bh = x1 - x0 - 20, y1 - y0 - 20 - cap
    W, H = fin["w"], fin["h"]
    s = min(bw / W, bh / H, 3.0)
    ox, oy = x0 + (x1 - x0 - W * s) / 2, y0 + 10 + (bh - H * s) / 2
    X = lambda x: ox + x * s
    Y = lambda y: oy + y * s
    n0 = len(cv.elements)

    # 1 filled shapes first (so lines and text sit on top), then strokes, then text
    order = sorted(range(len(fin["paths"])), key=lambda i: 0 if (fin["paths"][i]["fill"] and not fin["paths"][i]["stroke"]
                                                                 and _area(fin["paths"][i]) > 60) else 1)
    for i in order:
        p = fin["paths"][i]
        st = step + stage["paths"][i]
        sw = max(1.0, min(4.0, p["width"] * s * 0.9))
        for sp, closed in zip(p["subpaths"], p["closed"]):
            pts = [(X(a), Y(b)) for a, b in sp]
            if len(pts) < 2:
                continue
            bx0, by0, bx1, by1 = _bbox(pts)
            thin = min(bx1 - bx0, by1 - by0)
            rough = 1 if len(pts) <= 6 else 0.4 if len(pts) <= 30 else 0
            if p["fill"] and not p["stroke"] and closed and thin < 3.5 and max(bx1 - bx0, by1 - by0) > 4:
                # a rule / fraction bar / table line: one stroke along its length
                if bx1 - bx0 >= by1 - by0:
                    my = (by0 + by1) / 2
                    cv.line([(bx0, my), (bx1, my)], st, _col(p["fill"]), max(1.0, min(3.0, thin)), roughness=0.5)
                else:
                    mx = (bx0 + bx1) / 2
                    cv.line([(mx, by0), (mx, by1)], st, _col(p["fill"]), max(1.0, min(3.0, thin)), roughness=0.5)
                continue
            if p["fill"] and (closed or len(pts) > 2):
                el = cv.polygon(pts, st, _fill_col(p["fill"]), _col(p["stroke"] or p["fill"]),
                                sw if p["stroke"] else 1)
                el["roughness"] = 0 if len(pts) > 30 else 1 if (bx1 - bx0) * (by1 - by0) > 400 else 0
                continue
            if p["stroke"]:
                if closed:
                    pts = pts + [pts[0]]
                el = cv.line(pts, st, _col(p["stroke"]), sw, dashed=p.get("dash", False), roughness=rough)
                if len(pts) > 2 and _corners(pts):
                    el["roundness"] = None           # keep table boxes and polylines sharp

    # 2 text in the hand-drawn font, no wider than LaTeX made it
    for t, sti in zip(fin["texts"], stage["texts"]):
        st = step + sti
        col = _col(t["color"])
        if t["big"]:
            tx0, ty0, tx1, ty1 = X(t["x"]), Y(t["lo"]), X(t["right"]), Y(t["hi"])
            ch = t["s"].strip()[:1]
            if ch in "[](){}|√" and _bracket(cv, ch, tx0, ty0, tx1, ty1, st, col, 2):
                continue
            size = max(MIN_FONT, (ty1 - ty0) * 0.85)
            cv.text((tx0 + tx1) / 2, (ty0 + ty1) / 2, t["s"], st, size, col, "center", "middle", math=False)
            continue
        t["s"] = t["s"].replace("∗", "*").replace("−", "-") if t["s"].strip() in ("∗", "−") else t["s"].replace("∗", "*")
        size = max(MIN_FONT, t["size"] * s * 0.95)
        target = max(8.0, (t["right"] - t["x"]) * s)
        if t.get("rot"):
            target = max(8.0, (t["hi"] - t["lo"]) * s)
        w, _ = text_size(t["s"], size)
        if w > target * 1.08:
            size = max(MIN_FONT, size * target * 1.08 / w)
        if t.get("rot"):
            cx, cy = X(t["x"]) - size * 0.35, (Y(t["lo"]) + Y(t["hi"])) / 2
            el = cv.text(cx, cy, t["s"], st, size, col, "center", "middle", math=False)
            if el:
                el["angle"] = 3 * math.pi / 2
            continue
        # LaTeX gives the baseline; Excalidraw places the top of the line box
        cv.text(X(t["x"]), Y(t["y"]) - size * 0.95, t["s"], st, size, col, "left", "top", math=False)

    last = step + max(stage["paths"] + stage["texts"] + [0])
    if caption:
        cv.text((x0 + x1) / 2, oy + H * s + 14, caption, last, 18, MUTED, "center", "top", math=False)
    return last + 1 if len(cv.elements) > n0 else None


def _area(p):
    pts = [q for sp in p["subpaths"] for q in sp]
    x0, y0, x1, y1 = _bbox(pts)
    return (x1 - x0) * (y1 - y0)


def _corners(pts):
    """True if the polyline has sharp turns (a box, a step function), not a smooth curve."""
    sharp = 0
    for a, b, c in zip(pts, pts[1:], pts[2:]):
        v1 = (b[0] - a[0], b[1] - a[1])
        v2 = (c[0] - b[0], c[1] - b[1])
        n1, n2 = math.hypot(*v1), math.hypot(*v2)
        if n1 > 1 and n2 > 1 and (v1[0] * v2[0] + v1[1] * v2[1]) / (n1 * n2) < 0.5:
            sharp += 1
    return sharp >= 1
