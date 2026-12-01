"""
StudyMate - a vector PDF page (one compiled LaTeX drawing) -> plain shapes and text runs, so it
can be redrawn as Excalidraw strokes that animate line by line instead of a pasted picture.

    from pdfvector import vectorize
    page = vectorize(pdf_bytes)
    page["paths"]  [{"subpaths": [[(x, y), ...], ...], "closed": [...], "stroke": "#rrggbb"|None,
                     "fill": "#rrggbb"|None, "width": pt, "dash": bool}]
    page["texts"]  [{"s": "Net income", "x": left, "y": baseline, "size": pt, "color": "#rrggbb"}]
    page["w"], page["h"]   (points; y grows downwards, like the screen)

Reads the page with pdfium (pypdfium2): form XObjects are followed and every matrix applied,
Bezier curves are flattened, text objects on one baseline are joined into runs.
"""
import ctypes
import math

import pypdfium2 as pdfium
import pypdfium2.raw as raw

LINETO, BEZIERTO, MOVETO = 0, 1, 2


def _mat(obj):
    m = raw.FS_MATRIX()
    if raw.FPDFPageObj_GetMatrix(obj, ctypes.byref(m)):
        return (m.a, m.b, m.c, m.d, m.e, m.f)
    return (1, 0, 0, 1, 0, 0)


def _mul(m1, m2):
    """Apply m1 then m2 (row-vector convention, as in PDF)."""
    a, b, c, d, e, f = m1
    A, B, C, D, E, F = m2
    return (a * A + b * C, a * B + b * D, c * A + d * C, c * B + d * D, e * A + f * C + E, e * B + f * D + F)


def _ap(m, x, y):
    a, b, c, d, e, f = m
    return (a * x + c * y + e, b * x + d * y + f)


def _color(fn, obj):
    r, g, b, a = (ctypes.c_uint() for _ in range(4))
    if not fn(obj, ctypes.byref(r), ctypes.byref(g), ctypes.byref(b), ctypes.byref(a)):
        return None
    if a.value == 0:
        return None
    return "#%02x%02x%02x" % (r.value, g.value, b.value)


def _bezier(p0, p1, p2, p3, n=10):
    out = []
    for i in range(1, n + 1):
        t = i / n
        u = 1 - t
        out.append((u ** 3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t ** 3 * p3[0],
                    u ** 3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t ** 3 * p3[1]))
    return out


def _path(obj, M):
    n = raw.FPDFPath_CountSegments(obj)
    subs, closed, cur = [], [], []
    pend = []
    for i in range(n):
        seg = raw.FPDFPath_GetPathSegment(obj, i)
        x, y = ctypes.c_float(), ctypes.c_float()
        raw.FPDFPathSegment_GetPoint(seg, ctypes.byref(x), ctypes.byref(y))
        p = _ap(M, x.value, y.value)
        t = raw.FPDFPathSegment_GetType(seg)
        if t == MOVETO:
            if len(cur) > 1:
                subs.append(cur)
                closed.append(False)
            cur = [p]
        elif t == LINETO:
            cur.append(p)
        elif t == BEZIERTO:
            pend.append(p)
            if len(pend) == 3:
                start = cur[-1] if cur else pend[0]
                span = math.dist(start, pend[2])
                cur += _bezier(start, pend[0], pend[1], pend[2], max(3, min(16, int(span / 3) + 3)))
                pend = []
        if raw.FPDFPathSegment_GetClose(seg):
            if len(cur) > 1:
                subs.append(cur)
                closed.append(True)
            cur = [cur[0]] if cur else []
    if len(cur) > 1:
        subs.append(cur)
        closed.append(False)
    fillmode, stroke = ctypes.c_int(), ctypes.c_int()
    raw.FPDFPath_GetDrawMode(obj, ctypes.byref(fillmode), ctypes.byref(stroke))
    w = ctypes.c_float()
    raw.FPDFPageObj_GetStrokeWidth(obj, ctypes.byref(w))
    scale = math.sqrt(abs(M[0] * M[3] - M[1] * M[2])) or 1
    dash = False
    try:
        dash = raw.FPDFPageObj_GetDashCount(obj) > 0
    except Exception:
        pass
    return {"subpaths": subs, "closed": closed,
            "stroke": _color(raw.FPDFPageObj_GetStrokeColor, obj) if stroke.value else None,
            "fill": _color(raw.FPDFPageObj_GetFillColor, obj) if fillmode.value else None,
            "width": max(0.2, w.value * scale), "dash": dash}


CMEX = {0x00: "(", 0x01: ")", 0x02: "[", 0x03: "]", 0x08: "{", 0x09: "}", 0x0C: "|", 0x10: "(", 0x11: ")",
        0x12: "(", 0x13: ")", 0x14: "[", 0x15: "]", 0x1A: "{", 0x1B: "}", 0x20: "(", 0x21: ")", 0x22: "[", 0x23: "]",
        0x28: "{", 0x29: "}", 0x50: "Σ", 0x51: "Π", 0x52: "∫", 0x58: "Σ", 0x59: "Π", 0x5A: "∫",
        0x70: "√", 0x71: "√", 0x72: "√", 0x73: "√", 0x74: "√"}
LIGS = {"\x1b": "ff", "\x1c": "fi", "\x1d": "fl", "\x1e": "ffi", "\x1f": "ffl", "\ufb00": "ff", "\ufb01": "fi",
        "\ufb02": "fl", "\ufb03": "ffi", "\ufb04": "ffl"}


def _font(obj):
    try:
        f = raw.FPDFTextObj_GetFont(obj)
        n = raw.FPDFFont_GetBaseFontName(f, None, 0)
        buf = ctypes.create_string_buffer(n)
        raw.FPDFFont_GetBaseFontName(f, buf, n)
        return buf.value.decode(errors="ignore").upper()
    except Exception:
        return ""


def _walk(objs, M, tp, paths, texts):
    for obj in objs:
        t = raw.FPDFPageObj_GetType(obj)
        m = _mul(_mat(obj), M)
        if t == raw.FPDF_PAGEOBJ_PATH:
            p = _path(obj, m)                     # segment points are in the object's own space
            if p["subpaths"] and (p["stroke"] or p["fill"]):
                paths.append(p)
        elif t == raw.FPDF_PAGEOBJ_TEXT:
            pass                                  # text comes from the text page, character by character
        elif t == raw.FPDF_PAGEOBJ_FORM:
            kids = [raw.FPDFFormObj_GetObject(obj, i) for i in range(raw.FPDFFormObj_CountObjects(obj))]
            _walk(kids, m, tp, paths, texts)


def _chars(tp):
    """Every character with its baseline origin, box, size, font and colour (page space, y up)."""
    out = []
    n = raw.FPDFText_CountChars(tp)
    fbuf = ctypes.create_string_buffer(128)
    flags = ctypes.c_int()
    for i in range(n):
        if raw.FPDFText_IsGenerated(tp, i):
            continue
        u = raw.FPDFText_GetUnicode(tp, i)
        l, r, b, t = (ctypes.c_double() for _ in range(4))
        if not raw.FPDFText_GetCharBox(tp, i, ctypes.byref(l), ctypes.byref(r), ctypes.byref(b), ctypes.byref(t)):
            continue
        lr = raw.FS_RECTF()
        if raw.FPDFText_GetLooseCharBox(tp, i, ctypes.byref(lr)):     # advance-wide box: real gaps between letters
            l.value, r.value = min(lr.left, lr.right), max(lr.left, lr.right)
        ox, oy = ctypes.c_double(), ctypes.c_double()
        raw.FPDFText_GetCharOrigin(tp, i, ctypes.byref(ox), ctypes.byref(oy))
        m = raw.FS_MATRIX()
        sc = 1.0
        if raw.FPDFText_GetMatrix(tp, i, ctypes.byref(m)):
            sc = math.sqrt(abs(m.a * m.d - m.b * m.c)) or 1.0
        size = raw.FPDFText_GetFontSize(tp, i) * sc
        raw.FPDFText_GetFontInfo(tp, i, fbuf, 128, ctypes.byref(flags))
        font = fbuf.value.decode(errors="ignore").upper()
        rr, gg, bb, aa = (ctypes.c_uint() for _ in range(4))
        col = "#000000"
        if raw.FPDFText_GetFillColor(tp, i, ctypes.byref(rr), ctypes.byref(gg), ctypes.byref(bb), ctypes.byref(aa)):
            col = "#%02x%02x%02x" % (rr.value, gg.value, bb.value)
        big = "CMEX" in font or "EXTENSION" in font
        ang = raw.FPDFText_GetCharAngle(tp, i)
        rot = abs(ang - math.pi / 2) < 0.2 or abs(ang - 3 * math.pi / 2) < 0.2
        c = CMEX.get(u, "") if big else (LIGS.get(chr(u), chr(u)) if u >= 32 or chr(u) in LIGS else "")
        if not c or c.isspace():
            continue
        out.append({"c": c, "x": ox.value, "y": oy.value, "l": l.value, "r": r.value, "lo": b.value, "hi": t.value,
                    "size": size or (t.value - b.value), "big": big, "color": col, "rot": rot})
    return out


SUB = dict(zip("0123456789+-=()aehklmnopstx", "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₕₖₗₘₙₒₚₛₜₓ"))
SUP = dict(zip("0123456789+-−=()in*", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁻⁼⁽⁾ⁱⁿ*"))


def _script(r, c):
    """c is a small character right after run r, raised or lowered: its Unicode super/subscript, or None."""
    if c["size"] > 0.85 * r["size"] or c["l"] - r["right"] > 0.25 * r["size"] or c["l"] < r["right"] - 0.3 * r["size"]:
        return None
    dy = c["y"] - r["y"]
    if dy > 0.15 * r["size"]:
        return SUP.get(c["c"])
    if dy < -0.08 * r["size"]:
        return SUB.get(c["c"])
    return None


def _runs(chars, walls=()):
    """Characters -> words (no gap) -> runs (words on one baseline, a normal space apart, same size and
    colour, never across a table's vertical rule: walls = [(x, top, bottom)] in page space)."""
    runs = []
    rot = sorted([c for c in chars if c.get("rot")], key=lambda c: (round(c["x"] / max(1.0, c["size"] * 0.3)), c["y"]))
    for c in rot:                                         # text turned 90 degrees (an axis label): read upwards
        if runs and abs(c["x"] - runs[-1]["x"]) < 0.3 * c["size"] and -0.4 * c["size"] <= c["y"] - runs[-1]["top"] < 0.6 * c["size"]:
            r = runs[-1]
            r["s"] += (" " if c["y"] - r["top"] > 0.15 * c["size"] else "") + c["c"]
            r["top"] = c["hi"]
            r["hi"] = max(r["hi"], c["hi"])
            continue
        runs.append({"s": c["c"], "x": c["x"], "y": c["y"], "size": c["size"], "right": c["r"], "lo": c["lo"],
                     "hi": c["hi"], "top": c["hi"], "big": False, "color": c["color"], "rot": True})
    chars = sorted([c for c in chars if not c.get("rot")], key=lambda c: (-round(c["y"] / max(1.0, c["size"] * 0.3)), c["x"]))
    for c in chars:
        if runs and not c["big"] and not runs[-1]["big"] and not runs[-1].get("rot"):
            r = runs[-1]
            gap = c["l"] - r["right"]
            if (abs(c["y"] - r["y"]) < 0.25 * max(r["size"], c["size"]) and abs(c["size"] - r["size"]) < 0.15 * r["size"]
                    and c["color"] == r["color"] and -0.3 * r["size"] < gap < 0.5 * r["size"]
                    and not any(r["right"] - 0.5 <= wx <= c["l"] + 0.5 and lo - 2 <= c["y"] <= hi + 2
                                for wx, lo, hi in walls)):
                r["s"] += (" " if gap > 0.12 * r["size"] else "") + c["c"]
                r["right"] = max(r["right"], c["r"])
                r["lo"], r["hi"] = min(r["lo"], c["lo"]), max(r["hi"], c["hi"])
                continue
        runs.append({"s": c["c"], "x": c["l"], "y": c["y"], "size": c["size"], "right": c["r"], "lo": c["lo"],
                     "hi": c["hi"], "big": c["big"], "color": c["color"]})
    return _merge_scripts(runs)


def _merge_scripts(runs):
    """A small run just after a bigger one, raised or lowered, made of digits / signs: written as
    Unicode super/subscripts on the end of that run (x², H₂O, 10⁻², R₁)."""
    keep = [True] * len(runs)
    for i, s in enumerate(runs):
        if s.get("rot") or s["big"]:
            continue
        best = None
        for j, r in enumerate(runs):
            if j == i or not keep[j] or r.get("rot") or r["big"] or s["size"] > 0.85 * r["size"]:
                continue
            gap = s["x"] - r["right"]
            dy = s["y"] - r["y"]
            if -0.3 * r["size"] <= gap <= 0.3 * r["size"] and 0.08 * r["size"] < abs(dy) < 0.75 * r["size"]:
                best = (j, dy, r)
                break
        if not best:
            continue
        j, dy, r = best
        table = SUP if dy > 0 else SUB
        txt = s["s"].replace(" ", "")
        if not txt or not all(ch in table for ch in txt):
            continue
        r["s"] += "".join(table[ch] for ch in txt)
        r["right"] = max(r["right"], s["right"])
        keep[i] = False
    return [r for r, k in zip(runs, keep) if k]


def vectorize(pdf_bytes):
    doc = pdfium.PdfDocument(pdf_bytes)
    try:
        page = doc[0]
        W, H = page.get_size()
        tp = page.get_textpage()
        objs = [raw.FPDFPage_GetObject(page.raw, i) for i in range(raw.FPDFPage_CountObjects(page.raw))]
        paths, texts = [], []
        _walk(objs, (1, 0, 0, 1, 0, 0), tp.raw, paths, texts)
        chars = _chars(tp.raw)
        for p in paths:                       # y down, like the screen
            p["subpaths"] = [[(x, H - y) for x, y in sp] for sp in p["subpaths"]]
        walls = []
        for p in paths:
            for sp in p["subpaths"]:
                xs, ys = [q[0] for q in sp], [q[1] for q in sp]
                if max(xs) - min(xs) < 2.5 and max(ys) - min(ys) > 6:
                    walls.append(((max(xs) + min(xs)) / 2, H - max(ys), H - min(ys)))   # back to y up
        runs = _runs(chars, walls)
        for t in runs:
            t["y"], t["lo"], t["hi"] = H - t["y"], H - t["hi"], H - t["lo"]
        return {"w": W, "h": H, "paths": paths, "texts": runs}
    finally:
        doc.close()
