"""
StudyMate - read ANY PDF into a document model the lesson planner can teach from.

    doc = read_pdf("uploads/Biology_Foundations.pdf", out_dir=".../assets")

    doc = {"title", "kind": "document"|"slides", "pages": n,
           "sections": [{"title", "level", "page", "blocks": [
               {"t": "para", "text"},
               {"t": "bullets", "items": [{"text", "level"}]},
               {"t": "table", "rows": [[cell, ...], ...]},
               {"t": "equation", "text"},
               {"t": "code", "code", "lang"},
               {"t": "figure", "image": png, "caption", "labels": [{"text", "x", "y"}], "page"}]}]}

Text comes from the PDF's text layer (pypdfium2). Pages with no text layer (scans, or slides
whose letters were turned into outlines, like the AWS VPC deck) are read with OCR
(rapidocr-onnxruntime, offline). Headers/footers/watermarks that repeat on many pages are
dropped. Figures are cut out of the page as pictures, and the words printed inside them are
kept as labels (their position too), so a scene can point at "Nucleus" on the picture.
"""
import re
import statistics
from collections import Counter
from pathlib import Path

BULLET = re.compile(r"^\s*([•●▪◦○■□➢►▶✓\-–—*·❖]|\d{1,2}[.)]|[a-z][.)])\s+")
CAPTION = re.compile(r"^\s*(Figure|Fig\.|Table|Diagram)\s*\d*(\.\d+)?\s*[.:\-–—]?\s*", re.I)
NUM_HEAD = re.compile(r"^\s*((Chapter|Part|Section|Unit|Lesson)\s+\d+|\d+(\.\d+)*\.?)\s+\S")
CODE_LINE = re.compile(r"^\s*(def |class |import |from \w+ import|for .+:\s*$|while .+:\s*$|if .+:\s*$|elif |else:|"
                       r"return\b|public |private |static |using System|#include|int |void |var |"
                       r"SELECT\b|FROM\b|WHERE\b|INSERT\b|CREATE TABLE|UPDATE\b|JOIN\b|GROUP BY|ORDER BY|"
                       r"System\.out|Console\.Write|print\(|[\w\]\)]+\s*(=|\+=|-=)\s*[^=]|\}\s*$|\{\s*$)")
MONO_FONT = re.compile(r"mono|courier|consol|code|menlo|inconsolata|source ?code|jetbrains|cascadia", re.I)


# ------------------------------------------------------------------ lines from a text layer
def text_lines(page, pno):
    tp = page.get_textpage()
    n = tp.count_chars()
    W, H = page.get_size()
    import ctypes
    import pypdfium2.raw as raw
    buf = ctypes.create_string_buffer(96)
    flags = ctypes.c_int()
    lines, cur = [], []

    def flush():
        if not cur:
            return
        chars = [c for c in cur if c["ch"].strip()]
        if not chars:
            cur.clear()
            return
        hs = [c["t"] - c["b"] for c in chars if c["ch"].isalnum() and c["t"] > c["b"]]
        ws = [c["r"] - c["l"] for c in chars if c["r"] > c["l"]]
        cw = statistics.median(ws) if ws else 4
        # split into cells at wide gaps (tables, columns)
        cells, s, start, last_r = [], "", None, None
        for c in cur:
            if c["ch"].strip():
                if last_r is not None and c["l"] - last_r > max(cw * 2.2, 9):
                    cells.append((start, s.strip()))
                    s, start = "", None
                if start is None:
                    start = c["l"]
                last_r = c["r"]
            s += c["ch"]
        if s.strip():
            cells.append((start, s.strip()))
        if len(cells) >= 2 and re.fullmatch(r"[•●▪◦○■□➢►▶✓\-–—*·❖]", cells[0][1]):
            cells = [(cells[0][0], cells[0][1] + " " + cells[1][1])] + cells[2:]     # bullet glyph + its text
        text = " ".join(c[1] for c in cells)
        lines.append({"text": text, "x0": chars[0]["l"], "x1": max(c["r"] for c in chars),
                      "y": statistics.median((c["t"] + c["b"]) / 2 for c in chars),
                      "h": statistics.median(hs) if hs else statistics.median(c["t"] - c["b"] for c in chars),
                      "font": chars[0]["font"], "bold": chars[0]["bold"], "cells": cells, "cw": cw, "page": pno,
                      "W": W, "H": H})
        cur.clear()
    for i in range(n):
        ch = tp.get_text_range(i, 1)
        if ch in ("\r", "\n"):
            if ch == "\n":
                flush()
            continue
        l, b, r, t = tp.get_charbox(i)
        font = ""
        bold = False
        if ch.strip():
            k = raw.FPDFText_GetFontInfo(tp.raw, i, buf, 96, ctypes.byref(flags))
            font = buf.value[: max(k - 1, 0)].decode("latin-1", "ignore")
            bold = "bold" in font.lower() or raw.FPDFText_GetFontWeight(tp.raw, i) >= 600
        cur.append({"ch": ch, "l": l, "b": b, "r": r, "t": t, "font": font, "bold": bold})
    flush()
    return lines


# ------------------------------------------------------------------ lines from OCR
_OCR = None


def ocr_lines(page, pno, scale=2.0):
    global _OCR
    if _OCR is None:
        try:
            from rapidocr_onnxruntime import RapidOCR
            _OCR = RapidOCR()
        except Exception:
            _OCR = False
    if not _OCR:
        return []
    import numpy as np
    W, H = page.get_size()
    img = page.render(scale=scale).to_pil().convert("RGB")
    res, _ = _OCR(np.array(img))
    segs = []
    for box, text, score in res or []:
        if float(score) < 0.5 or not text.strip():
            continue
        xs = [p[0] / scale for p in box]
        ys = [H - p[1] / scale for p in box]
        w, h = max(xs) - min(xs), max(ys) - min(ys)
        if h > w * 1.5 and len(text) > 3:          # vertical watermark
            continue
        segs.append({"text": clean_ocr(text), "x0": min(xs), "x1": max(xs), "y": (max(ys) + min(ys)) / 2,
                     "h": h * 0.72, "font": "ocr", "bold": False, "page": pno, "W": W, "H": H})
    # segments on the same baseline become one line with cells
    segs.sort(key=lambda s: (-s["y"], s["x0"]))
    lines = []
    for s in segs:
        if lines and abs(lines[-1]["y"] - s["y"]) < min(lines[-1]["h"], s["h"]) * 0.6:
            L = lines[-1]
            L["cells"].append((s["x0"], s["text"]))
            L["x1"] = max(L["x1"], s["x1"])
        else:
            lines.append({**s, "cells": [(s["x0"], s["text"])], "cw": s["h"] * 0.55})
    for L in lines:
        L["cells"].sort()
        L["text"] = " ".join(c[1] for c in L["cells"])
        L["x0"] = L["cells"][0][0]
    return lines


def clean_ocr(s):
    s = s.replace("⇔", " ⇔ ").replace("：", ":")
    s = re.sub(r"^[·•]\s*", "• ", s)
    s = re.sub(r"^:\s+", "• ", s)
    return " ".join(s.split())


# ------------------------------------------------------------------ figures
def page_objects(page):
    import pypdfium2.raw as raw
    out = []
    for o in page.get_objects():
        try:
            l, b, r, t = o.get_bounds()
        except Exception:
            continue
        out.append({"type": o.type, "l": l, "b": b, "r": r, "t": t})
    return out


def render_crop(page, box, path, scale=2.5):
    W, H = page.get_size()
    l, b, r, t = box
    pad = 6
    l, b, r, t = max(0, l - pad), max(0, b - pad), min(W, r + pad), min(H, t + pad)
    img = page.render(scale=scale, crop=(l, b, W - r, H - t)).to_pil()
    img.save(path)
    return path


def find_figures(page, lines, pno, out_dir, kind):
    """Figure regions: (a) a 'Figure N' caption and the drawing above it, (b) big pictures,
    (c) on slides, a diagram of shapes that takes real space."""
    W, H = page.get_size()
    figs = []
    used = set()
    body_h = statistics.median([l["h"] for l in lines]) if lines else 10
    if lines and lines[0].get("font") == "ocr":
        # letters are outlines here, so shapes can't tell text from drawing: a slide of mostly
        # short labels is a diagram -> the whole slide is the picture, the words are its labels
        short = [k for k, L in enumerate(lines) if len(L["text"].split()) <= 3]
        multi = [k for k, L in enumerate(lines) if len(L.get("cells", [])) >= 3]
        if len(lines) >= 4 and (len(short) / len(lines) > 0.45 or len(multi) >= 2):
            tk = slide_title_index(lines, body_h)
            lab = [k for k in range(len(lines)) if k != tk]
            box = (min(lines[k]["x0"] for k in lab) - 20, min(lines[k]["y"] for k in lab) - 30,
                   max(lines[k]["x1"] for k in lab) + 20, max(lines[k]["y"] for k in lab) + 25)
            box = (max(0, box[0]), max(0, box[1]), min(W, box[2]), min(H, box[3]))
            figs.append(make_fig(page, box, pno, 0, out_dir, lines, lab, ""))
            used.update(lab)
        return figs, used
    objs = page_objects(page)
    shapes = [o for o in objs if o["type"] in (2, 3) and (o["r"] - o["l"]) * (o["t"] - o["b"]) < W * H * 0.6
              and (o["r"] - o["l"]) > 2 and (o["t"] - o["b"]) > 2]
    caps = [i for i, l in enumerate(lines) if CAPTION.match(l["text"]) and len(l["text"]) < 200]
    longs = [round(l["x0"]) for l in lines if len(l["text"]) > 60]
    margin = Counter(longs).most_common(1)[0][0] if longs else None

    def body_like(L):
        words = re.findall(r"[A-Za-z]{2,}", L["text"])
        if (L["x1"] - L["x0"]) > W * 0.55 and len(L["text"]) > 60:
            return True
        if len(words) >= 4 and margin is not None and abs(L["x0"] - margin) < 6 and abs(L["h"] - body_h) < body_h * 0.3:
            return True
        return (BULLET.match(L["text"]) or NUM_HEAD.match(L["text"]) or is_heading(L, body_h)) and len(words) >= 2 \
            and abs(L["x0"] - (margin or L["x0"])) < 8
    for ci in caps:
        cap = lines[ci]
        # the lines above the caption up to the nearest body text are the figure's labels
        top = H
        for L in sorted((l for l in lines if l["y"] > cap["y"]), key=lambda l: l["y"]):
            if body_like(L):
                top = L["y"] - L["h"]
                break
        region = [o for o in shapes if o["b"] >= cap["y"] - 2 and o["t"] <= top + 4]
        labels = [j for j, L in enumerate(lines) if cap["y"] + cap["h"] < L["y"] < top and j != ci]
        if not region and not labels:
            continue
        xs0 = [o["l"] for o in region] + [lines[j]["x0"] for j in labels]
        xs1 = [o["r"] for o in region] + [lines[j]["x1"] for j in labels]
        ys0 = [o["b"] for o in region] + [lines[j]["y"] - lines[j]["h"] for j in labels]
        ys1 = [o["t"] for o in region] + [lines[j]["y"] + lines[j]["h"] for j in labels]
        box = (min(xs0), max(min(ys0), cap["y"] + cap["h"] * 0.6), max(xs1), max(ys1))
        if (box[2] - box[0]) * (box[3] - box[1]) < W * H * 0.01:
            continue
        figs.append(make_fig(page, box, pno, len(figs), out_dir, lines, labels, CAPTION.sub("", cap["text"]).strip()
                             or cap["text"], caption_line=ci))
        used.update(labels)
        used.add(ci)
    # big raster pictures without a caption
    for o in objs:
        if o["type"] == 3 and (o["r"] - o["l"]) * (o["t"] - o["b"]) > W * H * 0.06:
            box = (o["l"], o["b"], o["r"], o["t"])
            if any(overlap(box, f["box"]) > 0.5 for f in figs):
                continue
            labels = [j for j, L in enumerate(lines) if inside(L, box) and j not in used]
            figs.append(make_fig(page, box, pno, len(figs), out_dir, lines, labels, ""))
            used.update(labels)
    # slides: a diagram made of shapes
    if kind == "slides" and not figs:
        big = [o for o in shapes if o["type"] == 2 and (o["r"] - o["l"]) * (o["t"] - o["b"]) > W * H * 0.004
               and o["t"] < H * 0.86]
        if len(big) >= 4:
            box = (min(o["l"] for o in big), min(o["b"] for o in big), max(o["r"] for o in big),
                   max(o["t"] for o in big))
            if (box[2] - box[0]) * (box[3] - box[1]) > W * H * 0.12:
                labels = [j for j, L in enumerate(lines) if inside(L, box) and len(L["text"]) < 60]
                figs.append(make_fig(page, box, pno, len(figs), out_dir, lines, labels, ""))
                used.update(labels)
    return figs, used


def slide_title_index(lines, body_h):
    H = lines[0]["H"]
    top = [k for k, L in enumerate(lines) if L["y"] > H * 0.62 and len(L["text"]) < 110]
    if top:
        hmax = max(lines[k]["h"] for k in top)
        big = [k for k in top if lines[k]["h"] >= hmax * 0.85]
        return max(big, key=lambda k: lines[k]["y"])           # the highest of the biggest lines
    return max(range(len(lines)), key=lambda k: lines[k]["y"])


def inside(L, box):
    return box[0] - 2 <= L["x0"] and L["x1"] <= box[2] + 2 and box[1] - 2 <= L["y"] <= box[3] + 2


def overlap(a, b):
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    area = (a[2] - a[0]) * (a[3] - a[1]) or 1
    return ix * iy / area


def make_fig(page, box, pno, k, out_dir, lines, label_idx, caption, caption_line=None):
    path = Path(out_dir) / f"p{pno:03d}_fig{k + 1}.png"
    render_crop(page, box, path)
    bw, bh = box[2] - box[0], box[3] - box[1]
    labels = []
    for j in label_idx:
        L = lines[j]
        cells = L.get("cells", [(L["x0"], L["text"])])
        for ci_, (x, cell_text) in enumerate(cells):
            if not re.search(r"[A-Za-z0-9]", cell_text):
                continue
            x_end = cells[ci_ + 1][0] - 4 if ci_ + 1 < len(cells) else L["x1"]
            labels.append({"text": cell_text, "x": round((x + 3 - box[0]) / bw, 3),
                           "y": round((box[3] - L["y"]) / bh, 3), "w": round(max(x_end - x, 8) / bw, 3),
                           "h": round(L["h"] * 1.9 / bh, 3)})
    return {"t": "figure", "image": str(path), "caption": caption, "labels": labels[:24], "page": pno,
            "box": box, "aspect": round(bw / max(bh, 1), 3)}


# ------------------------------------------------------------------ blocks
def is_equation(t):
    if NUM_HEAD.match(t) and re.search(r"[A-Za-z]{4,}", t):
        return False
    if len(t) > 70 or len(t.split()) > 12 or "=" not in t:
        return False
    if re.search(r"[a-z]{4,}\s+[a-z]{4,}\s+[a-z]{4,}", t):          # a sentence
        return False
    return bool(re.search(r"[A-Za-z0-9)\]]\s*=\s*[-A-Za-z0-9(√π]", t))


def code_lang(code):
    if re.search(r"^\s*(SELECT|WITH|CREATE TABLE|INSERT INTO)\b", code, re.I | re.M) and \
            re.search(r"\bFROM\b", code, re.I):
        return "sql"
    if re.search(r"\b(System\.out|public\s+static\s+void\s+main|String\[\]|ArrayList<|HashMap<|import java)", code):
        return "java"
    if re.search(r"\b(Console\.Write|using System|public static void Main|List<\w+>\s+\w+\s*=\s*new|"
                 r"Dictionary<|\bvar\s+\w+\s*=\s*new\b|\.Length\b|\.Count\b)", code):
        return "csharp"
    if re.search(r"^\s*(def |class \w+.*:|import |from \w+ import)|:\s*$", code, re.M):
        return "python"
    if re.search(r"^\s*(public\s+|private\s+|static\s+)*[\w\[\]<>,]+\s+\w+\s*\([^)]*\)\s*\{?\s*$", code, re.M) and \
            re.search(r";\s*$", code, re.M):
        return "java"
    return None


def group_blocks(lines, body_h, skip):
    blocks = []
    i = 0
    n = len(lines)
    col_x = statistics.median([l["x0"] for l in lines]) if lines else 0
    while i < n:
        if i in skip:
            i += 1
            continue
        L = lines[i]
        t = L["text"].strip()
        # code: monospace font or code-looking lines in a run of 2+
        if MONO_FONT.search(L.get("font", "")) or (CODE_LINE.match(t) and not BULLET.match(t)
                                                    and len(t) < 120 and not t.endswith(".")):
            run = [i]
            j = i + 1
            while j < n and j not in skip:
                tj = lines[j]["text"].strip()
                mono = MONO_FONT.search(lines[j].get("font", ""))
                if mono or CODE_LINE.match(tj) or (lines[j]["x0"] > L["x0"] + 4 and not tj.endswith(".")) \
                        or tj in ("{", "}", "};"):
                    run.append(j)
                    j += 1
                else:
                    break
            mono_run = any(MONO_FONT.search(lines[k].get("font", "")) for k in run)
            if len(run) >= 3 or (mono_run and len(run) >= 2):
                from codeblocks import rebuild_code
                code = rebuild_code([(lines[k]["x0"], lines[k]["y"], lines[k]["text"], lines[k]["cw"]) for k in run])
                lang = code_lang(code)
                if lang:
                    blocks.append({"t": "code", "code": code + "\n", "lang": lang})
                    i = j
                    continue
        # table: 2+ lines with 3+ cells (or 2 cells repeated) whose columns line up (not for OCR'd pages)
        if L.get("font") != "ocr" and len(L.get("cells", [])) >= 3 or (len(L.get("cells", [])) == 2 and len(t) < 80):
            run = [i]
            j = i + 1
            while j < n and j not in skip and len(lines[j].get("cells", [])) >= 2 and \
                    abs(len(lines[j]["cells"]) - len(L["cells"])) <= 1:
                run.append(j)
                j += 1
            if len(run) >= 2 and max(len(lines[k]["cells"]) for k in run) >= 2:
                rows = [[c[1] for c in lines[k]["cells"]] for k in run]
                if not all(BULLET.match(r[0]) for r in rows):
                    blocks.append({"t": "table", "rows": rows})
                    i = j
                    continue
        if is_equation(t):
            blocks.append({"t": "equation", "text": t})
            i += 1
            continue
        m = BULLET.match(t)
        if m:
            items = []
            base = L["x0"]
            while i < n and i not in skip:
                Lk = lines[i]
                tk = Lk["text"].strip()
                mk = BULLET.match(tk)
                if mk:
                    lvl = 0 if Lk["x0"] <= base + Lk["cw"] * 1.5 else (1 if Lk["x0"] <= base + Lk["cw"] * 6 else 2)
                    items.append({"text": tk[mk.end():].strip(), "level": lvl})
                elif items and Lk["x0"] > base + 2 and Lk["h"] <= body_h * 1.15 and not is_heading(Lk, body_h):
                    items[-1]["text"] += " " + tk          # continuation line
                else:
                    break
                i += 1
            blocks.append({"t": "bullets", "items": items})
            continue
        # paragraph
        para = [t]
        j = i + 1
        while j < n and j not in skip:
            Lj = lines[j]
            tj = Lj["text"].strip()
            gap = lines[j - 1]["y"] - Lj["y"]
            if BULLET.match(tj) or is_heading(Lj, body_h) or is_equation(tj) or CAPTION.match(tj) or \
                    gap > max(L["h"], 6) * 2.4 or len(Lj.get("cells", [])) >= 3 or abs(Lj["h"] - L["h"]) > body_h * 0.25:
                break
            para.append(tj)
            j += 1
        text = " ".join(para)
        text = re.sub(r"(\w)- (\w)", r"\1\2", text)
        prev = blocks[-1] if blocks else None
        if prev and prev["t"] == "bullets" and prev["items"] and not re.search(r"[.!?:]$", prev["items"][-1]["text"]) \
                and len(text) < 160:
            prev["items"][-1]["text"] += " " + text          # the end of a wrapped bullet
        else:
            blocks.append({"t": "para", "text": text})
        i = j
    return blocks


def is_heading(L, body_h):
    t = L["text"].strip()
    if is_equation(t) or not re.search(r"[A-Za-z]{3,}", t):
        return False
    if not t or len(t) > 90 or t.endswith((".", ",", ";")) and not NUM_HEAD.match(t):
        return False
    if L["h"] >= body_h * 1.18:
        return True
    if L.get("bold") and len(t) < 70 and not BULLET.match(t):
        return True
    return bool(NUM_HEAD.match(t)) and len(t) < 70 and not t.endswith(".") and t[:1].isdigit() and \
        not re.match(r"^\d+(\.\d+)?\s*(%|x|px|cm|mm|kg|m|s)\b", t)


# ------------------------------------------------------------------ the document
def read_pdf(path, out_dir, pages=None, ocr="auto", progress=None):
    import pypdfium2 as pdfium
    pdf = pdfium.PdfDocument(str(path))
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    npages = len(pdf)
    sel = [p for p in range(1, npages + 1) if not pages or p in pages]
    per_page = {}
    sizes = []
    for pno in sel:
        page = pdf[pno - 1]
        lines = text_lines(page, pno)
        if len("".join(l["text"] for l in lines)) < 15 and ocr != "off":
            lines = ocr_lines(page, pno)
        per_page[pno] = lines
        W, H = page.get_size()
        sizes.append((W, H))
        if progress:
            progress(pno, len(sel))
    landscape = sum(1 for W, H in sizes if W > H * 1.15)
    kind = "slides" if landscape > len(sizes) * 0.6 else "document"
    # repeated header/footer lines
    norm = lambda s: re.sub(r"\d+", "#", s.lower()).strip()
    counts = Counter()
    for lines in per_page.values():
        for t_ in {norm(l["text"]) for l in lines}:
            counts[t_] += 1
    if len(per_page) >= 3:
        rep = {k for k, c in counts.items() if c >= max(2, len(per_page) * 0.4)}
    else:
        rep = set()
    for pno, lines in per_page.items():
        H = lines[0]["H"] if lines else 792
        per_page[pno] = [l for l in lines if norm(l["text"]) not in rep and
                         not re.fullmatch(r"\s*(page\s*)?\d+(\s*(of|/)\s*\d+)?\s*", l["text"], re.I) and
                         not re.search(r"not for distribution|all rights reserved|©|^\s*@\s*\w+|confidential|"
                                       r"^\s*(www\.)?[\w.-]+\.(com|org|net|io)\s*$", l["text"], re.I)]
    all_h = [l["h"] for ls in per_page.values() for l in ls if len(l["text"]) > 30]
    body_h = statistics.median(all_h) if all_h else 9
    sections = []
    title = None
    for pno in sel:
        page = pdf[pno - 1]
        lines = per_page[pno]
        figs, used = find_figures(page, lines, pno, out_dir, kind)
        if kind == "slides":
            # slide title: the biggest line near the top
            if not lines:
                if figs:
                    sections.append({"title": f"Slide {pno}", "level": 1, "page": pno, "blocks": figs})
                continue
            top_k = slide_title_index(lines, body_h)
            stitle = BULLET.sub("", lines[top_k]["text"].strip()).strip() or lines[top_k]["text"].strip()
            used.discard(top_k)
            if title is None and len(stitle) < 16:
                # a short first-slide title ("CSC6203:") continues on the next big line
                nxt = sorted((l for k, l in enumerate(lines) if k != top_k and l["y"] < lines[top_k]["y"]),
                             key=lambda l: -l["y"])
                if nxt and nxt[0]["h"] >= body_h * 1.1:
                    stitle = (stitle.rstrip(":") + ": " + nxt[0]["text"].strip())
            rest = [l for k, l in enumerate(lines) if k != top_k and k not in used]
            blocks = group_blocks(rest, body_h, set())
            sections.append({"title": stitle, "level": 1, "page": pno, "blocks": blocks + figs})
            title = title or stitle
            continue
        # documents: split at headings; figures go where they sit on the page
        fig_at = {}
        for f in figs:
            # put the figure before the first line below it
            below = [k for k, l in enumerate(lines) if l["y"] < f["box"][1] and k not in used]
            fig_at.setdefault(below[0] if below else len(lines), []).append(f)
        chunk, chunk_idx = [], []
        def ensure():
            if not sections:
                sections.append({"title": title or Path(path).stem.replace("_", " "), "level": 0, "page": pno,
                                 "blocks": []})

        def close():
            if not sections and not chunk:
                return
            if not sections:
                sections.append({"title": title or Path(path).stem.replace("_", " "), "level": 0, "page": pno,
                                 "blocks": []})
            blocks = group_blocks(chunk, body_h, set())
            sections[-1]["blocks"].extend(blocks)
            chunk.clear()
        for k, L in enumerate(lines):
            for f in fig_at.get(k, []):
                close()
                ensure()
                sections[-1]["blocks"].append(f)
            if k in used:
                continue
            if is_heading(L, body_h):
                close()
                t_ = L["text"].strip()
                if title is None and pno == sel[0] and L["h"] >= body_h * 1.4:
                    title = t_
                    sections.append({"title": t_, "level": 0, "page": pno, "blocks": []})
                    continue
                lvl = 1 if (L["h"] >= body_h * 1.35 or re.match(r"^(Chapter|Part|Unit)\b", t_, re.I) or
                            re.match(r"^\d+\.?\s", t_)) else 2
                # a heading right after another heading (subtitle) joins it
                if sections and not sections[-1]["blocks"] and sections[-1]["page"] == pno and lvl >= sections[-1]["level"] \
                        and len(sections[-1]["title"]) + len(t_) < 110 and sections[-1]["level"] > 0:
                    sections[-1]["title"] += " — " + t_
                    continue
                sections.append({"title": t_, "level": lvl, "page": pno, "blocks": []})
            else:
                chunk.append(L)
        close()
        for f in fig_at.get(len(lines), []):
            ensure()
            sections[-1]["blocks"].append(f)
    sections = [s for s in sections if s["blocks"] or s["level"] == 0]
    # a level-0 title section with only a subtitle line: fold into the next
    doc_title = title or Path(path).stem.replace("_", " ")
    return {"title": doc_title, "kind": kind, "pages": npages, "selected": sel, "sections": sections,
            "source": str(path)}


if __name__ == "__main__":
    import json
    import sys
    pg = None
    if len(sys.argv) > 2:
        a, _, b = sys.argv[2].partition("-")
        pg = set(range(int(a), int(b or a) + 1))
    d = read_pdf(sys.argv[1], "/tmp/pdfread_assets", pages=pg)
    print(d["title"], d["kind"], d["pages"], "sections:", len(d["sections"]))
    for s in d["sections"]:
        print(f"## [{s['level']}] p{s['page']} {s['title']}")
        for b in s["blocks"]:
            if b["t"] == "para":
                print("   para:", b["text"][:100])
            elif b["t"] == "bullets":
                for it in b["items"]:
                    print("   " + "  " * it["level"] + "• " + it["text"][:90])
            elif b["t"] == "table":
                for r in b["rows"][:4]:
                    print("   | " + " | ".join(r)[:100])
            elif b["t"] == "figure":
                print("   FIG", b["caption"][:60], [l["text"] for l in b["labels"]][:8], b["image"].split("/")[-1])
            elif b["t"] == "code":
                print("   CODE", b["lang"], b["code"][:80].replace("\n", " ⏎ "))
            else:
                print("  ", b["t"], b.get("text", "")[:80])
