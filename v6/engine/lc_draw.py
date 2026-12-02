"""
Drawings for the LeetCode math lessons (all computed from the real numbers, never guessed).

draw(cv, f, x, y, w, h, step) draws one picture of a frame f:
    kind "array" / "string"  boxes with indices; pointers {name: index}; hl / good / bad = index lists
    kind "grid"              2-D cells ("1"/"0", letters for marked islands)
    kind "tree"              struct = [[heap index, value], ...]; hl / good / bad = heap indices;
                             labels = {heap index: text under the node} (e.g. ranges "−∞ < 5 < +∞")
    kind "lls"               rows of linked lists: [{"name", "vals", "ptrs": {name: index}, "cycle": pos}]
    kind "board"             n×n chessboard: struct = n, queens = [[r, c]], hl = [[r, c]], bad = [[r, c]]
    kind "table"             2-D numbers with optional row/col headers; hl = [[r, c]], refs = [[r, c], ...]
Builders registered: lc_state (worked steps), lc_example (one drawn input), lc_poster (one-page summary).
"""
import math

from canvas import INK, MUTED, fit_text

BLUE, RED, GREEN, PURPLE = "#1971c2", "#e03131", "#2f9e44", "#9c36b5"
PCOLORS = [RED, BLUE, GREEN, PURPLE]
HL, GOOD, BAD = "#ffec99", "#b2f2bb", "#ffc9c9"
NAVY = "#1f4e79"


def _fill(i, f, default="#ffffff"):
    if i in (f.get("bad") or []):
        return BAD
    if i in (f.get("hl") or []):
        return HL
    if i in (f.get("good") or []):
        return GOOD
    return default


def _cells(lst):
    return [tuple(x) for x in lst or []]


def draw(cv, f, x0, y0, w, h, step, center=True):
    """Draw, then slide the drawing so it sits in the middle of the w-wide box."""
    first = len(cv.elements)
    try:
        used = _draw(cv, f, x0, y0, w, h, step)
    except Exception:
        return 0
    new = cv.elements[first:]
    if center and new:
        left = min(e["x"] for e in new)
        right = max(e["x"] + e["width"] for e in new)
        shift = x0 + (w - (right - left)) / 2 - left
        if shift > 1:
            for e in new:
                e["x"] += shift
    return used


def _draw(cv, f, x0, y0, w, h, step):
    kind = f.get("kind")
    v = f.get("struct")
    if v is None or not kind:
        return 0
    if kind in ("array", "string"):
        return _array(cv, f, list(v), x0, y0, w, h, step)
    if kind == "grid":
        return _grid(cv, f, v, x0, y0, w, h, step)
    if kind == "tree":
        if isinstance(v, dict):
            v = tree_nodes(v.get("tree") or [])
        return _tree(cv, f, v, x0, y0, w, h, step)
    if kind == "ll":
        return _lls(cv, f, [{"name": f.get("name", ""), "vals": v.get("ll", v) if isinstance(v, dict) else v,
                             "ptrs": f.get("pointers") or {}, "cycle": f.get("cycle")}], x0, y0, w, h, step)
    if kind == "lls":
        return _lls(cv, f, v, x0, y0, w, h, step)
    if kind == "board":
        return _board(cv, f, int(v), x0, y0, w, h, step)
    if kind == "table":
        return _table(cv, f, v, x0, y0, w, h, step)
    return 0


def _array(cv, f, items, x0, y0, w, h, step):
    items = items[:24]
    n = max(1, len(items))
    cw = min(120, w / n)
    ch = min(90, cw * 0.9, h * 0.45)
    ptrs = f.get("pointers") or {}
    for i, val in enumerate(items):
        fill = _fill(i, f, HL if i in ptrs.values() else "#ffffff")
        cv.rect(x0 + i * cw, y0, cw - 4, ch, step, fill, INK, 1.5, rounded=False)
        txt = val if isinstance(val, str) else f"{val:g}" if isinstance(val, float) else str(val)
        cv.text(x0 + i * cw + (cw - 4) / 2, y0 + ch / 2, txt[:6], step,
                max(12, min(30, ch * 0.42, (cw - 8) / max(1, len(txt[:6])) * 1.6)), INK, "center", "middle",
                math=False)
        cv.text(x0 + i * cw + (cw - 4) / 2, y0 + ch + 4, str(i), step, 14, MUTED, "center", "top", math=False)
    used = ch + 24
    # pointer arrows under the boxes; two pointers on one box are spread apart
    at = {}
    for name, idx in ptrs.items():
        at.setdefault(idx, []).append(name)
    for k, (idx, names) in enumerate(sorted(at.items())):
        for j, name in enumerate(names):
            px = x0 + idx * cw + (cw - 4) / 2 + (j - (len(names) - 1) / 2) * 22
            col = PCOLORS[list(ptrs).index(name) % 4]
            cv.arrow(px, y0 + ch + 62, px, y0 + ch + 24, step, color=col)
            cv.text(px, y0 + ch + 64, name, step, 18, col, "center", "top", math=False)
        used = ch + 90
    return used


def _grid(cv, f, rows, x0, y0, w, h, step):
    rows = rows[:12]
    nr, nc = len(rows), max(len(r) for r in rows) if rows else 1
    cs = min(80, w / max(nc, 1), h / max(nr, 1))
    colors = {"1": "#b2f2bb", "0": "#d0ebff", "X": "#ced4da", "O": "#fff3bf", "#": "#495057", "2": "#ffa8a8",
              "A": "#ffd8a8", "B": "#d0bfff", "C": "#99e9f2", "D": "#fcc2d7", "E": "#c0eb75"}
    hl, bad = _cells(f.get("hl")), _cells(f.get("bad"))
    for r, row in enumerate(rows):
        for c, val in enumerate(row[:16]):
            s = str(val)
            fill = BAD if (r, c) in bad else HL if (r, c) in hl else colors.get(s, "#ffffff")
            cv.rect(x0 + c * cs, y0 + r * cs, cs - 2, cs - 2, step, fill, "#868e96", 1, rounded=False)
            cv.text(x0 + c * cs + (cs - 2) / 2, y0 + r * cs + (cs - 2) / 2, s[:3], step, max(11, cs * 0.4), INK,
                    "center", "middle", math=False)
    return nr * cs + 6


def tree_nodes(level):
    """LeetCode level order ([5,1,4,null,null,3,6]) -> [[heap index, value], ...] for drawing."""
    if not level or level[0] is None:
        return []
    out, queue, i = [[0, level[0]]], [0], 1
    while queue and i < len(level):
        p = queue.pop(0)
        for side in (1, 2):
            if i < len(level):
                if level[i] is not None and 2 * p + side < 2 ** 6:
                    out.append([2 * p + side, level[i]])
                    queue.append(2 * p + side)
                i += 1
    return out


def _tree(cv, f, nodes, x0, y0, w, h, step):
    nodes = [(int(i), v) for i, v in nodes]
    if not nodes:
        cv.text(x0, y0 + 10, "empty tree", step, 20, MUTED, math=False)
        return 40
    levels = max(int(math.log2(i + 1)) for i, _ in nodes) + 1
    labels = {int(k): t for k, t in (f.get("labels") or {}).items()}
    r = min(24, h / (levels * 3))
    lh = min(92 if labels else 76, (h - 2 * r - (18 if labels else 0)) / max(1, levels - 1)) if levels > 1 else 0
    pos = {}
    for i, _ in sorted(nodes):
        lvl = int(math.log2(i + 1))
        k = i + 1 - 2 ** lvl
        pos[i] = (x0 + w * (k + 0.5) / (2 ** lvl), y0 + r + lvl * lh)
    for i, (x, y) in pos.items():
        p = (i - 1) // 2
        if i and p in pos:
            px, py = pos[p]
            d = math.hypot(x - px, y - py) or 1
            cv.line([(px + (x - px) * r / d, py + (y - py) * r / d), (x - (x - px) * r / d, y - (y - py) * r / d)],
                    step, MUTED, 1.5)
    val = dict(nodes)
    for i, (x, y) in pos.items():
        fill = _fill(i, f, "#e7f5ff")
        cv.ellipse(x - r, y - r, 2 * r, 2 * r, step, fill, BLUE if fill == "#e7f5ff" else INK, 1.8)
        cv.text(x, y, str(val[i]), step, max(12, r * 0.8), INK, "center", "middle", math=False)
        if i in labels:
            col = RED if i in (f.get("bad") or []) else GREEN if i in (f.get("good") or []) else "#495057"
            cv.text(x, y + r + 3, labels[i], step, 14, col, "center", "top", math=False)
    return (levels - 1) * lh + 2 * r + (22 if labels else 4)


def _lls(cv, f, rows, x0, y0, w, h, step):
    rows = [r for r in rows if isinstance(r, dict)][:3]
    longest = max([len(r.get("vals") or []) for r in rows] + [1])
    name_w = 110 if any(r.get("name") for r in rows) else 0
    gap = 46
    r = min(40, (w - name_w) / max(1, longest) / 2 - gap / 2 + 4)
    r = max(14, r)
    rh = min(220, h / max(1, len(rows)))
    for k, row in enumerate(rows):
        vals = list(row.get("vals") or [])[:12]
        ptrs = row.get("ptrs") or {}
        top = 46 if ptrs else 0
        y = y0 + k * rh + top + r
        if row.get("name"):
            cv.text(x0, y, row["name"], step, 17, MUTED, "left", "middle", math=False)
        xs = [x0 + name_w + r + i * (2 * r + gap) for i in range(len(vals))]
        for i, (x, val) in enumerate(zip(xs, vals)):
            fill = _fill(i, row, "#ffffff")
            cv.ellipse(x - r, y - r, 2 * r, 2 * r, step, fill, INK, 1.8)
            cv.text(x, y, str(val), step, max(12, r * 0.75), INK, "center", "middle", math=False)
            if i < len(vals) - 1:
                cv.arrow(x + r + 2, y, xs[i + 1] - r - 2, y, step)
        if not vals:
            cv.text(x0 + name_w, y, "empty", step, 18, MUTED, "left", "middle", math=False)
        cyc = row.get("cycle")
        if isinstance(cyc, int) and 0 <= cyc < len(vals) and len(vals) > 1:
            xa, xb = xs[-1], xs[cyc]
            cv.line([(xa, y + r + 2), ((xa + xb) / 2, y + r + 44), (xb, y + r + 2)], step, INK, 2, arrow_end=True)
            cv.text((xa + xb) / 2, y + r + 46, f"tail → node {cyc}", step, 14, MUTED, "center", "top", math=False)
        at = {}
        for name, idx in ptrs.items():
            if isinstance(idx, int) and 0 <= idx < len(vals):
                at.setdefault(idx, []).append(name)
        for idx, names in at.items():
            for j, name in enumerate(names):
                px = xs[idx] + (j - (len(names) - 1) / 2) * 24
                col = PCOLORS[list(ptrs).index(name) % 4]
                cv.arrow(px, y - r - 34, px, y - r - 4, step, color=col)
                cv.text(px, y - r - 36, name, step, 17, col, "center", "bottom", math=False)
    return len(rows) * rh


def _board(cv, f, n, x0, y0, w, h, step):
    cs = min(84, (h - 20) / max(1, n), w / max(1, n))
    queens, hl, bad = _cells(f.get("queens")), _cells(f.get("hl")), _cells(f.get("bad"))
    for r in range(n):
        cv.text(x0 - 8, y0 + r * cs + cs / 2, str(r), step, 13, MUTED, "right", "middle", math=False)
        for c in range(n):
            base = "#f1e4c9" if (r + c) % 2 == 0 else "#d9b98b"
            fill = BAD if (r, c) in bad else HL if (r, c) in hl else base
            cv.rect(x0 + c * cs, y0 + r * cs, cs, cs, step, fill, "#8d6e4a", 1, rounded=False)
            if (r, c) in queens or ((r, c) in bad and (r, c) not in queens and f.get("try") == [r, c]):
                cv.ellipse(x0 + c * cs + cs * 0.18, y0 + r * cs + cs * 0.18, cs * 0.64, cs * 0.64, step,
                           "#212529" if (r, c) in queens else "#c92a2a", "#212529", 1)
                cv.text(x0 + c * cs + cs / 2, y0 + r * cs + cs / 2, "Q", step, cs * 0.38, "#ffffff", "center",
                        "middle", math=False)
    for c in range(n):
        cv.text(x0 + c * cs + cs / 2, y0 + n * cs + 3, str(c), step, 13, MUTED, "center", "top", math=False)
    return n * cs + 20


def _table(cv, f, rows, x0, y0, w, h, step):
    rows = rows[:12]
    head = f.get("header") or {}
    rh_, ch_ = head.get("rows"), head.get("cols")
    nr, nc = len(rows), max(len(r) for r in rows) if rows else 1
    off_x, off_y = (34 if rh_ else 0), (26 if ch_ else 0)
    cs = min(84, (w - off_x) / max(nc, 1), (h - off_y) / max(nr, 1))
    hl, refs = _cells(f.get("hl")), _cells(f.get("refs"))
    if ch_:
        for c, t in enumerate(ch_[:nc]):
            cv.text(x0 + off_x + c * cs + cs / 2, y0 + off_y - 4, str(t), step, 15, BLUE, "center", "bottom",
                    math=False)
    for r, row in enumerate(rows):
        if rh_ and r < len(rh_):
            cv.text(x0 + off_x - 8, y0 + off_y + r * cs + cs / 2, str(rh_[r]), step, 15, BLUE, "right", "middle",
                    math=False)
        for c, val in enumerate(row[:16]):
            fill = HL if (r, c) in hl else "#d0ebff" if (r, c) in refs else "#ffffff"
            cv.rect(x0 + off_x + c * cs, y0 + off_y + r * cs, cs - 2, cs - 2, step, fill, "#868e96", 1, rounded=False)
            if val is not None and val != "":
                s = str(val)
                cv.text(x0 + off_x + c * cs + (cs - 2) / 2, y0 + off_y + r * cs + (cs - 2) / 2, s[:4], step,
                        max(11, min(cs * 0.42, (cs - 6) / max(1, len(s[:4])) * 1.7)), INK, "center", "middle",
                        math=False)
    return off_y + nr * cs + 6


# ====================================================================== builders

def register():
    import visuals
    from drawlib import _Track
    if "lc_poster" in visuals.BUILDERS:
        return

    def build_lc_state(cv, v, box, step):
        frames = [f for f in v.get("frames") or [] if isinstance(f, dict)][:16]
        if not frames:
            return step
        x0, y0, x1, y1 = box
        W, H = x1 - x0, y1 - y0
        math_h = 84
        for k, f in enumerate(frames):
            until = None if k == len(frames) - 1 else step + 1
            t = _Track(cv)
            cv.text(x0, y0, f"step {k + 1} of {len(frames)}", step, 16, MUTED, "left", "top", math=False)
            has_pic = f.get("struct") is not None and f.get("kind")
            vars_ = list((f.get("vars") or {}).items())[:6]
            pic_w = W * (0.64 if vars_ else 1.0) if has_pic else 0
            if has_pic:
                draw(cv, f, x0 + (14 if f.get("kind") == "board" else 0), y0 + 30, pic_w - 20, H - math_h - 50, step)
            rx = x0 + pic_w + (20 if has_pic else 0)
            rw = x1 - rx
            yy = y0 + 30
            for name, val in vars_:
                hot = name in (f.get("changed") or [])
                cv.rect(rx, yy, rw * 0.38, 38, step, "#fff4e6" if hot else "#f1f3f5", "#e8590c" if hot else "#adb5bd",
                        2 if hot else 1)
                nt, ns = fit_text(name, rw * 0.36, 34, 17, 11)
                cv.text(rx + 8, yy + 19, nt, step, ns, INK, "left", "middle", math=False)
                txt, sz = fit_text(str(val), rw * 0.6, 36, 19, 11)
                e = cv.text(rx + rw * 0.4, yy + 19, txt, step, sz, "#e8590c" if hot else INK, "left", "middle",
                            math=False)
                if e:
                    e["fontFamily"] = 3
                yy += 44
            if f.get("math"):
                mt, ms = fit_text(f["math"], W - 20, math_h - 10, 28, 15)
                bad = "✗" in f["math"] or "Invalid" in f["math"] or "not valid" in f["math"]
                cv.rect(x0 - 10, y1 - math_h, W + 20, math_h - 4, step, "#fff5f5" if bad else "#f8f9fa",
                        RED if bad else "#495057", 1.5)
                cv.text(x0 + 6, y1 - math_h / 2 - 2, mt, step, ms, INK, "left", "middle", math=False)
            t.tag(until=until, fade=True)
            step += 1
        return step

    def build_lc_example(cv, v, box, step):
        x0, y0, x1, y1 = box
        f = v.get("frame") or {}
        txt, sz = fit_text(v.get("text") or "", x1 - x0, 60, 24, 14)
        cv.text(x0, y0, txt, step, sz, INK, "left", "top", math=False)
        step += 1
        if f.get("kind"):
            ww = x1 - x0
            pw = min(ww, 760) if f.get("kind") in ("tree", "board", "table", "grid") else ww
            draw(cv, f, x0 + (ww - pw) / 2 + 14, y0 + 80, pw - 20, y1 - y0 - 110, step)
            step += 1
        if v.get("note"):
            nt, ns = fit_text(v["note"], x1 - x0, 40, 20, 13)
            cv.text(x0, y1 - 30, nt, step, ns, "#e8590c", "left", "top", math=False)
            step += 1
        return step

    def build_lc_poster(cv, v, box, step):
        """One-page summary: 6 panels with dark headers (like a study poster), all from the lesson's numbers."""
        x0, y0, x1, y1 = box
        panels = (v.get("panels") or [])[:6]
        cols = 3
        rows = max(1, math.ceil(len(panels) / cols))
        gap = 14
        pw = (x1 - x0 - gap * (cols - 1)) / cols
        ph = (y1 - y0 - gap * (rows - 1)) / rows
        for k, p in enumerate(panels):
            px = x0 + (k % cols) * (pw + gap)
            py = y0 + (k // cols) * (ph + gap)
            cv.rect(px, py, pw, ph, step, "#ffffff", NAVY, 2)
            cv.rect(px, py, pw, 38, step, NAVY, NAVY, 1)
            cv.text(px + pw / 2, py + 19, p.get("title", ""), step, 20, "#ffffff", "center", "middle", math=False)
            body_y, body_h = py + 46, ph - 52
            fr = p.get("frame")
            if fr and fr.get("kind"):
                draw(cv, fr, px + 20, body_y + 6, pw - 40, body_h - (40 if p.get("lines") else 10), step)
                if p.get("lines"):
                    lt, ls = fit_text(p["lines"][0], pw - 24, 36, 16, 11)
                    cv.text(px + 12, py + ph - 8, lt, step, ls, INK, "left", "bottom", math=False)
            else:
                body = "\n".join(p.get("lines") or [])
                bt, bs = fit_text(body, pw - 24, body_h - 6, 19, 11)
                color = GREEN if p.get("tone") == "answer" else INK
                cv.text(px + 12, body_y + 4, bt, step, bs, color, "left", "top", math=False)
            step += 1
        return step

    visuals.BUILDERS["lc_state"] = build_lc_state
    visuals.BUILDERS["lc_example"] = build_lc_example
    visuals.BUILDERS["lc_poster"] = build_lc_poster
