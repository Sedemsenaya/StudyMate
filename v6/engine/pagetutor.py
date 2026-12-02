"""
StudyMate - page tutor: teach ANY PDF page by page, every item on every page.

    python engine/run.py some.pdf --mode pages
    python engine/run.py worksheet.pdf --mode pages --pages 1-2 --model qwen3:4b

Why: the lesson planners summarise a document by section, so a worksheet with
40 questions became 6 sections and the numbers inside the pictures were never
read. This mode stays on one page until everything on it has been taught.

For every page, in order:
  1 layout     text lines with their boxes, part labels "(a)", "(b)"..., pictures
               (embedded images AND vector drawings), all with positions
  2 clean      running headers/footers, logos, links, "click here", copyright
               (anything repeated in the header/footer band of most pages)
  3 segment    blocks start at "Question 3", "Example 2", "Exercise 1.4", "5." or
               a big heading; parts "(a)".."(l)" inside a block; each picture goes
               to the part label above/left of it. Prose pages are cut into
               paragraphs under their headings.
  4 read       vision model reads each picture (with the PDF's own text and OCR
               found inside it, so numbers are copied, not guessed)
  5 tutor      one text-model call per item: kind, explanation, the givens, ONE
               equation in sympy syntax, and a drawing with the real numbers
  6 solve      Python (sympy) solves the equation, picks the real/positive root,
               rounds as the question asks, and writes the worked lines. If the
               set-up has no valid answer the model is told why and asked again.
  7 scenes     page overview -> question as printed -> one scene per part
               (the PDF's own picture + verified working) -> drawn-to-scale scene

The model never does arithmetic and never places coordinates: it chooses what
to show; the engine computes and draws. Nothing here is subject specific.
"""
import base64
import hashlib
import io
import json
import math
import re
import sys
import time
from pathlib import Path

from extract import _lines

BOILER_RX = re.compile(
    r"(?i)(https?://|www\.|\bclick here\b|©|\(c\)\s*(19|20)\d\d|all rights reserved|"
    r"^\s*page\s+\d+(\s+of\s+\d+)?\s*$|^\s*\d{1,4}\s*$|\bvideos?\s+\d+(\s*,\s*\d+)*\s+on\b|"
    r"^\s*(answers?|solutions?)\s*(on|at|:)?\s*$)")
HEAD_RX = re.compile(
    r"^\s*(?:(?P<word>question|q|exercise|example|worked example|problem|task|activity|"
    r"exam question|challenge|practice)\s*\.?\s*(?P<num>\d+(?:\.\d+)*[a-z]?)\b\s*[:.)\-]?"
    r"|(?P<n2>\d{1,2})[.)]\s+(?=[A-Za-z]))", re.I)
PART_RX = re.compile(r"(?<![\w(])\((?:[a-l]|i{1,3}|iv|vi{0,3}|ix|x)\)(?!\w)")
DP_RX = re.compile(r"(?i)\b(\d|one|two|three|four)\s+(?:decimal places?|d\.?\s?p\.?)")
SF_RX = re.compile(r"(?i)\b(\d|one|two|three|four)\s+significant figures?")
WORDNUM = {"one": 1, "two": 2, "three": 3, "four": 4}
# "5. Calculate x" is a question; "2. Next we read the input" is a numbered point in a text
NUM_HEAD = re.compile(r"^\s*(\d{1,2}(?:\.\d{1,2}){1,3})\.?\s+([A-Z][^\n]{1,70})$")   # "2.2.1 Bond length"
BULLET_RX = re.compile(r"^\s*(?:[•▪◦●○■➢►‣]\s*|[\-–]\s+(?=[A-Z]))")
CUE_RX = re.compile(r"\?|\b(calculate|find|work out|show that|prove|explain|write|determine|solve|compute|"
                    r"evaluate|simplify|what|how|why|which|describe|draw|sketch|state|give|estimate|"
                    r"convert|complete|identify|design|implement)\b", re.I)


def _wordy(s):
    """A real heading is mostly words. Typeset maths in the text layer is not ("r r y equals",
    "dt dt dt = = == pvv aF") and must not become a heading."""
    toks = s.split()
    if not toks or "=" in s:
        return False
    words = [t for t in toks if re.fullmatch(r"[A-Za-z][A-Za-z'’\-]{2,}[.:,]?", t)]
    return len(words) >= max(1, 0.5 * len(toks))


def _heading_ok(s):
    """A tall line is a heading only if it reads like one: starts with a capital or a number, does not end
    a sentence, and has no gaps where an inline formula was ("the surface tension is . 2"). Lines made
    tall by an inline fraction or symbol are ordinary text."""
    t = s.strip()
    return bool(_wordy(t) and re.match(r"[A-Z0-9]", t) and not t.endswith((".", ",", ";")) and
                not re.search(r"\s[.,]\s|\s[.,]$|,\s+[a-z]+\s+[a-z]+\s+[a-z]+\s+[a-z]+", t))


def _body_h(lines):
    """Height of the page's body text: the height that holds the most characters (a page full of small
    code or table text must not make every normal line look like a heading)."""
    w = {}
    for u in lines:
        if u["h"] > 0:
            k = round(u["h"] * 2) / 2
            w[k] = w.get(k, 0) + len(u["s"])
    return max(w, key=w.get) if w else 10


def _mathy(s):
    """A text-layer fragment of a typeset formula: short, mostly 1-2 letter tokens or symbols."""
    toks = s.split()
    return bool(toks) and len(s) < 40 and sum(len(t) <= 2 or not t.isalpha() for t in toks) >= 0.7 * len(toks)


# ======================================================================= 1-2 layout


def _part_labels(tp):
    """'(a)', '(b)'... on the page with their boxes (pdf coords, origin bottom-left)."""
    n = tp.count_chars()
    if not n:
        return []
    text = tp.get_text_range(0, n)
    idx, pos = [], 0
    for c in text:
        idx.append(pos)
        pos += 2 if ord(c) > 0xFFFF else 1
    out = []
    for m in PART_RX.finditer(text):
        ks = [idx[j] for j in range(m.start(), m.end()) if idx[j] < n]
        bx = [tp.get_charbox(k) for k in ks]
        bx = [b for b in bx if b[2] > b[0]]
        if not bx:
            continue
        out.append({"label": m.group(0), "l": min(b[0] for b in bx), "b": min(b[1] for b in bx),
                    "r": max(b[2] for b in bx), "t": max(b[3] for b in bx)})
    return out


def _merge_boxes(boxes, gap=8):
    boxes = [list(b) for b in boxes]
    changed = True
    while changed:
        changed = False
        out = []
        for b in boxes:
            for o in out:
                if b[0] <= o[2] + gap and o[0] <= b[2] + gap and b[1] <= o[3] + gap and o[1] <= b[3] + gap:
                    o[0], o[1], o[2], o[3] = min(o[0], b[0]), min(o[1], b[1]), max(o[2], b[2]), max(o[3], b[3])
                    o[4] = o[4] + b[4]
                    changed = True
                    break
            else:
                out.append(b)
        boxes = out
    return boxes


def _bounds(o):
    """(l, b, r, t) of a page object (pypdfium2 v5: get_bounds, v4: get_pos)."""
    f = getattr(o, "get_bounds", None) or getattr(o, "get_pos")
    return f()


def _figure_boxes(page, W, H):
    """Pictures on the page: embedded images + clusters of vector drawing paths."""
    import pypdfium2.raw as raw
    boxes = []
    for o in page.get_objects(filter=[raw.FPDF_PAGEOBJ_IMAGE], max_depth=3):
        try:
            l, b, r, t = _bounds(o)
        except Exception:
            continue
        if r - l > 25 and t - b > 20 and (r - l) * (t - b) < W * H * 0.85:
            boxes.append([l, b, r, t, 10])            # an image counts as 10 strokes
    paths = []
    for o in page.get_objects(filter=[raw.FPDF_PAGEOBJ_PATH], max_depth=3):
        try:
            l, b, r, t = _bounds(o)
        except Exception:
            continue
        w, h = r - l, t - b
        if w > W * 0.9 and h > H * 0.9:               # page border / background
            continue
        if (w < 1.5 and h < 1.5) or (h < 2.5 and w > W * 0.6) or (w < 2.5 and h > H * 0.6):
            continue                                   # dots, full-width rules, margins
        paths.append([l, b, r, t, 1])
    if len(paths) < 3000:                              # a scanned/vector-art page: skip clustering
        for c in _merge_boxes(paths, gap=6):
            area = (c[2] - c[0]) * (c[3] - c[1])
            if c[4] >= 3 and area > 2500 and area < W * H * 0.85 and min(c[2] - c[0], c[3] - c[1]) > 20:
                boxes.append(c)
    return [{"l": b[0], "b": b[1], "r": b[2], "t": b[3]} for b in _merge_boxes(boxes, gap=4)]


def read_layout(pdf, pages=None):
    """Every page's text lines, part labels and picture boxes (no rendering yet)."""
    import pypdfium2 as pdfium
    doc = pdfium.PdfDocument(str(pdf))
    want = {i for i in (pages if pages else range(len(doc))) if 0 <= i < len(doc)}
    out = []
    n = len(doc)                               # headers/footers are found by repeating, so a few
    extra = set(range(0, n, max(1, n // 12)))  # other pages are read too when --pages picks some
    for i in sorted(want | extra):
        page = doc[i]
        W, H = page.get_size()
        tp = page.get_textpage()
        out.append({"page": i + 1, "index": i, "W": W, "H": H, "lines": _lines(tp),
                    "labels": _part_labels(tp), "figs": _figure_boxes(page, W, H)})
    doc.close()
    _drop_boilerplate(out)
    return [P for P in out if P["index"] in want]


def _band(u, P):
    """True if a box sits in the header (top 13%) or footer (bottom 10%) band."""
    return u["t"] > P["H"] * 0.87 or u["b"] < P["H"] * 0.10


def _drop_boilerplate(pages):
    n = len(pages)
    need = max(2, math.ceil(n * 0.5))
    seen, figs = {}, {}
    for P in pages:
        for u in P["lines"]:
            if _band(u, P):
                seen[u["s"].strip().lower()] = seen.get(u["s"].strip().lower(), 0) + 1
        for f in P["figs"]:
            k = tuple(round(f[c] / 6) for c in "lbrt")
            figs[k] = figs.get(k, 0) + 1
    for P in pages:
        keep = []
        for u in P["lines"]:
            s = u["s"].strip()
            if BOILER_RX.search(s) or re.fullmatch(r"(?:(\w)\1{7,}\s*)+", s) or (n > 1 and _band(u, P) and seen.get(s.lower(), 0) >= need):
                P.setdefault("dropped", []).append(s)
                continue
            keep.append(u)
        P["lines"] = sorted(keep, key=lambda u: (-round(u["t"] / 3), u["l"]))
        P["figs"] = [f for f in P["figs"]
                     if not (n > 1 and figs[tuple(round(f[c] / 6) for c in "lbrt")] >= need)]
        P["labels"] = [lb for lb in P["labels"]          # "(c) 2018" in a dropped footer is not a part
                       if any(abs(lb["t"] - u["t"]) < 4 and u["l"] - 2 <= lb["l"] <= u["r"] + 2 for u in P["lines"])]


# ======================================================================= 3 segment


def _ctr(b):
    return (b["l"] + b["r"]) / 2, (b["b"] + b["t"]) / 2


def segment(P):
    """Page -> blocks [{label, text, top, bottom, parts:[{label, text, figs}], figs}]."""
    lines = P["lines"]
    med = _body_h(lines)
    heads = []
    section = ""
    top_sec = ""
    for k, u in enumerate(lines):
        nh = NUM_HEAD.match(u["s"]) if not _band(u, P) else None     # a running header is not a section
        if nh and not u["s"].rstrip().endswith((".", ",", ";", ":")) and _wordy(nh.group(2)) \
                and not (CUE_RX.search(nh.group(2)) and u["h"] <= med * 1.05):
            # a numbered section heading: 2.2 is a section, 2.2.1 a subsection of it
            if nh.group(1).count(".") <= 1:
                top_sec = u["s"].strip()
                section = top_sec
                heads.append((k, top_sec, top_sec))
            else:
                section = top_sec
                heads.append((k, u["s"].strip(), top_sec, "sub"))
            continue
        m = HEAD_RX.match(u["s"])
        big = (u["h"] > med * 1.35 and len(u["s"]) < 60 or u["h"] > med * 1.12 and len(u["s"]) < 40) \
            and not PART_RX.match(u["s"]) and _heading_ok(u["s"])
        if m and not m.group("word") and not (CUE_RX.search(u["s"]) or u["h"] > med * 1.15):
            num = re.match(r"\s*(\d+)", u["s"]).group(1)   # a numbered point in running text
            rest = HEAD_RX.sub("", u["s"], count=1).strip()
            heads.append((k, rest if len(rest) <= 50 and _wordy(rest) and rest[:1].isupper() else f"Point {num}",
                          section))
            continue
        if m:
            name = (f"{m.group('word').title()} {m.group('num')}" if m.group("word")
                    else f"Question {m.group('n2')}")
            heads.append((k, name.replace("Q ", "Question "), section))
        elif big:
            section = u["s"].strip()
            heads.append((k, section, section))
    blocks = []
    if not heads:                                       # prose page: paragraphs
        return _prose_blocks(P)
    starts = [h[0] for h in heads] + [len(lines)]
    if starts[0] > 0:                                   # text before the first heading continues the last page's section
        prev = P.get("prev_section") or ""
        heads.insert(0, (0, f"{prev} (continued)" if prev else "Introduction", ""))
        starts.insert(0, 0)
    for j, h in enumerate(heads):
        k, name, sec = h[:3]
        sub = len(h) > 3
        mine = lines[k:starts[j + 1]]
        if not mine:
            continue
        top = mine[0]["t"] + 4
        bottom = lines[starts[j + 1]]["t"] + 2 if starts[j + 1] < len(lines) else 0
        first = HEAD_RX.sub("", mine[0]["s"], count=1).strip() if HEAD_RX.match(mine[0]["s"]) else mine[0]["s"]
        is_heading_only = name == sec and len(mine) == 1
        blocks.append({"label": name if (sub or not (sec and name != sec)) else (f"{sec} · {name}" if sec else name),
                       "head": name, "section": sec, "lines": mine, "top": top, "bottom": bottom,
                       "first": first, "heading_only": is_heading_only, "figs": [], "parts": []})
    blocks = [b for b in blocks if not b["heading_only"]]
    for b in blocks:
        _parts(P, b)
    # a few words with no parts (a menu, "Examples  Workout") is navigation, not content
    blocks = [b for b in blocks if b["parts"] or len(re.findall(r"\w+", b["text"])) > 3]
    # pictures that fall in no block go to the nearest block above them
    for f in P["figs"]:
        if f.get("_used"):
            continue
        cy = _ctr(f)[1]
        cand = [b for b in blocks if b["top"] >= cy] or blocks
        if cand:
            min(cand, key=lambda b: b["top"] - cy if b["top"] >= cy else 1e9)["figs"].append(f)
    return blocks


def _parts(P, b):
    labs = [lb for lb in P["labels"] if b["bottom"] - 2 < lb["t"] <= b["top"] + 2]
    figs = [f for f in P["figs"] if b["bottom"] - 4 < _ctr(f)[1] <= b["top"] + 4 and not f.get("_used")]
    for f in figs:
        f["_used"] = True
    text_lines = []
    rows = []                                           # label rows: lines that contain part labels
    for u in b["lines"]:
        on = sorted([lb for lb in labs if abs(lb["t"] - u["t"]) < 5 and u["l"] - 3 <= lb["l"] <= u["r"] + 3],
                    key=lambda lb: lb["l"])
        if on:
            chunks = PART_RX.split(u["s"])
            texts = [c.strip() for c in chunks[1:]] if len(chunks) - 1 == len(on) else [""] * len(on)
            rows.append([dict(lb, text=t) for lb, t in zip(on, texts)])
        elif rows and len(rows[-1]) == 1 and not HEAD_RX.match(u["s"]):
            rows[-1][0]["text"] = (rows[-1][0]["text"] + " " + u["s"]).strip()   # wrapped part text
        else:
            text_lines.append(u["s"])
    b["text"] = " ".join([b["first"]] + text_lines[1:] if text_lines and text_lines[0] == b["lines"][0]["s"]
                         else [b["first"]] + text_lines).strip()
    parts = [p for r in rows for p in r]
    seen, uniq = set(), []
    for p in parts:                                     # "(a)" twice = a new list, keep order
        uniq.append(p)
        seen.add(p["label"])
    if not uniq:                                         # no (a)(b) parts: teach every bullet, or every paragraph
        body = [u for u in b["lines"] if u["s"].strip() not in (b.get("head") or "", b.get("label") or "")]
        pts, intro = [], []
        for u in body:
            if BULLET_RX.match(u["s"]):
                pts.append(BULLET_RX.sub("", u["s"]).strip())
            elif pts and not HEAD_RX.match(u["s"]) and not NUM_HEAD.match(u["s"]):
                pts[-1] = (pts[-1] + " " + u["s"].strip()).strip()     # a bullet wrapped onto the next line
            else:
                intro.append(u["s"].strip())
        if len(pts) >= 2:
            uniq = [{"label": f"point {i}", "text": t, "bullet": True} for i, t in enumerate(pts[:12], 1)]
            lead = " ".join(intro)
            if len(lead.split()) >= 20:                  # a real paragraph before the points: taught first
                uniq.insert(0, {"label": "introduction", "text": lead, "bullet": True})
            b["bullets"] = pts[:12]
            b["intro"] = " ".join(intro)
        elif len(b["text"]) > 900:
            body_txt = b["text"]
            if b.get("head") and body_txt.startswith(b["head"]):
                body_txt = body_txt[len(b["head"]):].strip()
            sents = re.split(r"(?<=[.!?])\s+", body_txt)
            chunks, cur = [], ""
            for s_ in sents:
                if cur and len(cur) + len(s_) > 600:
                    chunks.append(cur)
                    cur = s_
                else:
                    cur = (cur + " " + s_).strip()
            if cur:
                chunks.append(cur)
            if len(chunks) > 1:
                uniq = [{"label": f"part {i}", "text": t, "bullet": True} for i, t in enumerate(chunks[:8], 1)]
    for p in uniq:
        p["figs"] = []
        p["text"] = re.sub(r"[\x00-\x08\x0b-\x1f\ufffd]", "", p.get("text") or "").strip()
    grid = uniq and all(not p["text"] for p in uniq)    # "(a) (b) (c)" over pictures
    for f in figs:
        if grid:
            fx, fy = f["l"], f["t"]
            best, score = None, 1e9
            for p in uniq:
                dx = fx - p["l"]
                if dx < -40 or p["t"] < f["b"] - 4:     # label must be left of / above the picture
                    continue
                s = abs(p["t"] - fy) + 0.6 * abs(dx)
                if s < score:
                    best, score = p, s
            (best["figs"] if best else b["figs"]).append(f)
        else:
            b["figs"].append(f)
    b["parts"] = uniq


def _overview(b):
    """What a section is about before its points are taught one by one."""
    head = b.get("head") or b["label"]
    if b.get("bullets"):
        lead = [" ".join(t.split()[:6]).rstrip(",;:") for t in b["bullets"]]
        return _short(f"{head}. {b.get('intro') or ''} This part has {len(lead)} points: " + "; ".join(lead) +
                      ". Let's take them one at a time.", 700)
    return _short(f"{head}. We will go through it step by step.", 300)


def _next_part(label):
    """'Page 14' -> 'Page 14 (part 2)' -> 'Page 14 (part 3)' (never 'Page 14 (cont.) (cont.)')."""
    m = re.match(r"^(.*?) \(part (\d+)\)$", label)
    return f"{m.group(1)} (part {int(m.group(2)) + 1})" if m else f"{label} (part 2)"


def _prose_blocks(P, max_chars=900):
    lines = P["lines"]
    med = _body_h(lines)
    blocks, cur = [], None
    for u in lines:
        big = u["h"] > med * 1.25 and len(u["s"]) < 90 and _heading_ok(u["s"])
        if cur is None or big or len(cur["text"]) > max_chars and re.search(r"[.!?:]$", cur["text"]):
            cur = {"label": u["s"] if big else (_next_part(blocks[-1]["label"]) if blocks else f"Page {P['page']}"),
                   "head": u["s"] if big else "", "section": "", "lines": [], "top": u["t"] + 4,
                   "bottom": 0, "first": "", "text": "", "figs": [], "parts": []}
            blocks.append(cur)
            if big:
                cur["lines"].append(u)
                continue
        cur["lines"].append(u)
        cur["text"] = (cur["text"] + " " + u["s"]).strip()
    for a, b in zip(blocks, blocks[1:]):
        a["bottom"] = b["top"] - 2
    blocks = [b for b in blocks if b["text"]]
    for f in P["figs"]:
        cy = _ctr(f)[1]
        cand = [b for b in blocks if b["top"] >= cy] or blocks
        if cand:
            min(cand, key=lambda b: b["top"] - cy if b["top"] >= cy else 1e9)["figs"].append(f)
    return blocks


# ======================================================================= pictures


def render_page(pdf, index, scale=2.0):
    import pypdfium2 as pdfium
    doc = pdfium.PdfDocument(str(pdf))
    img = doc[index].render(scale=scale).to_pil().convert("RGB")
    doc.close()
    return img


def crop(img, P, box, scale, pad=6, max_side=1100):
    l, b, r, t = box["l"] - pad, box["b"] - pad, box["r"] + pad, box["t"] + pad
    x0, y0 = max(0, int(l * scale)), max(0, int((P["H"] - t) * scale))
    x1, y1 = min(img.width, int(r * scale)), min(img.height, int((P["H"] - b) * scale))
    im = img.crop((x0, y0, max(x0 + 2, x1), max(y0 + 2, y1)))
    if max(im.size) > max_side:
        k = max_side / max(im.size)
        im = im.resize((max(1, int(im.width * k)), max(1, int(im.height * k))))
    buf = io.BytesIO()
    im.save(buf, "PNG", optimize=True)
    return {"type": "figure", "png": base64.b64encode(buf.getvalue()).decode(), "w": im.width, "h": im.height}


def text_inside(P, box, pad=4):
    return [u["s"] for u in P["lines"]
            if u["l"] >= box["l"] - pad and u["r"] <= box["r"] + pad and u["b"] >= box["b"] - pad
            and u["t"] <= box["t"] + pad]


_OCR = {"engine": None, "tried": False}


def ocr_words(png_b64):
    """Words written inside a picture (RapidOCR, optional). Copies numbers exactly."""
    if not _OCR["tried"]:
        _OCR["tried"] = True
        try:
            from rapidocr_onnxruntime import RapidOCR
            _OCR["engine"] = RapidOCR()
        except Exception:
            _OCR["engine"] = None
    if not _OCR["engine"]:
        return []
    try:
        import numpy as np
        from PIL import Image
        img = Image.open(io.BytesIO(base64.b64decode(png_b64))).convert("RGB")
        res, _ = _OCR["engine"](np.array(img))
        return [r[1].strip() for r in (res or []) if r and r[2] > 0.5 and r[1].strip()]
    except Exception:
        return []


FIG_PROMPT = """You are reading ONE picture from a page of a study PDF so a tutor can teach it.
The picture belongs to: {context}
Text found inside the picture (copy these exactly, do not invent others): {words}
Describe ONLY what is really in this picture. If you cannot tell what it is, say so in "what".
Never name a topic, formula, theorem or shape that you do not actually see in it, and never copy
the format examples below as facts.
Return JSON:
 what: one sentence, what the picture shows (diagram, graph, table, photo, drawing, map, code...)
 labels: every number, letter, word or unit written in the picture, exactly as written
 facts: up to 4 short facts (max 15 words each) a student needs, about WHERE each label is and how
        parts relate. Format only: <label> is <where>, or <label> points to <label>"""
FIG_SCHEMA = {"type": "object", "properties": {
    "what": {"type": "string"}, "labels": {"type": "array", "items": {"type": "string"}},
    "facts": {"type": "array", "items": {"type": "string"}}}, "required": ["what", "labels", "facts"]}


def read_figure(ai, fig, context, words):
    """Vision model -> {"what", "labels", "facts"} (cached). Without vision: the words only."""
    base = {"what": "", "labels": words, "facts": []}
    if not (ai and getattr(ai, "vision", None)):
        return base
    if len(" ".join(words).split()) >= 12 and not fig.get("math"):
        return base          # a table / text box: its words are already in the PDF, no need to look
    from PIL import Image
    img = Image.open(io.BytesIO(base64.b64decode(fig["png"]))).convert("RGB")
    if max(img.size) > 640:                  # fewer image tokens: ~2x faster on a CPU
        k = 640 / max(img.size)
        img = img.resize((int(img.width * k), int(img.height * k)))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=90)
    jpg = base64.b64encode(buf.getvalue()).decode()
    prompt = FIG_PROMPT.format(context=context[:400], words=", ".join(words) or "(none found)")

    def call():
        t = time.perf_counter()
        try:
            r = ai.client.chat(model=ai.vision, messages=[{"role": "user", "content": prompt, "images": [jpg]}],
                               format=FIG_SCHEMA, keep_alive="30m",
                               options={"temperature": 0, "num_predict": 380, "num_ctx": 4096})
            ai._count(r, t)
            txt = r["message"]["content"]
            try:
                return json.loads(txt[txt.find("{"):txt.rfind("}") + 1])
            except ValueError:                 # cut off mid-answer: keep what was finished
                what = re.search(r'"what"\s*:\s*"([^"]*)"', txt)
                labels = re.findall(r'"([^"]{1,30})"', (re.search(r'"labels"\s*:\s*\[([^\]]*)', txt) or
                                                         re.match("", "")).group(1) or "")
                facts = re.findall(r'"([^"]{8,})"', (re.search(r'"facts"\s*:\s*\[(.*)', txt, re.S) or
                                                     re.match("", "")).group(1) or "")
                if what or labels:
                    ai.log(f"[pages] picture read cut off after {time.perf_counter() - t:.0f}s; kept the part read")
                    return {"what": what.group(1) if what else "", "labels": labels, "facts": facts[:4]}
                raise
        except Exception as ex:
            ai.log(f"[pages] picture read failed after {time.perf_counter() - t:.0f}s ({type(ex).__name__})")
            return None
    key = prompt + hashlib.sha1(jpg.encode()).hexdigest()
    out = ai._cached("pagefig_" + ai.vision.replace(":", "_"), key, call)
    if not isinstance(out, dict):
        return base
    out["labels"] = [str(x) for x in out.get("labels") or []] or words
    out["facts"] = [str(x) for x in out.get("facts") or []][:5]
    out["what"] = str(out.get("what") or "")
    out = ground_figure(out, " ".join([context] + list(words) + out["labels"]))
    return out


from grounding import ground_figure, ground_text, ground_tutor  # noqa: E402,F401  (off-topic guard)


# ======================================================================= 5 tutor (text model)

TUTOR_SYSTEM = """You are an expert, patient tutor making a video lesson from ONE item on a page of a
study PDF. Teach it fully and vividly, using only the item, its page context and the picture reading.
Stay on THIS item's subject: never bring in a topic, theorem, formula or shape that the item, its
page or the picture reading does not mention. If the item is unclear, explain what it does say.
kind: "problem" if it asks the student to find, calculate, prove, decide or explain something;
      "example" for a worked example given in the text; "concept" if it explains an idea; "info" otherwise.
title: max 7 words.
intuition: 1-2 short spoken sentences linking the item to something the student already knows.
explain: 3-5 short spoken sentences: what we are given, which rule or idea applies and WHY, and how
         to set it up. {point} Do NOT state the final numeric answer: the engine computes it.{extras}
terms: up to 3 key terms or keywords from the item that a beginner must know, each {"term", "meaning"}:
       meaning in plain words (max 15 words) and true to the text. [] if there are none.
example: one short concrete example (max 30 words) that makes the idea real; "" for a problem to solve
         (its worked solution is the example).
checkpoint: one short question asking the student to predict the answer or the next step, WITHOUT
            the answer. checkpoint_answer: its answer in one sentence, only if it is not a number to
            calculate (the engine gives those); else "".
For a problem or example with a numeric answer, also fill:
  known: every given quantity [{"name", "value", "unit"}]: value a plain number, unit exactly as
         printed ("cm", "mm", "km/h", "kg"). Do NOT convert units: the engine converts them.
  unknown: the symbol to find (e.g. "x"); unit: the unit the answer should be in
  equation: ONE equation linking them, Python/sympy syntax with a single "=", using those names,
            e.g. "F = m*a" or "A = pi*r**2". Functions: sqrt, pi, sin, cos, tan, rad(deg).
  decimals: decimal places the question asks for, -1 if it does not say
  Equations are only for maths/science calculations with numbers: NEVER put code, SQL or logic in
  equation, and leave it "" for a derivation with no numbers ("show that...").
  work: for a limit, derivative, integral or simplification (no single unknown to find), the
        engine works it out step by step: {"op": "limit"|"derivative"|"integral"|"simplify"|"factor"|
        "expand", "expr": the expression in Python/sympy syntax (e.g. "(sqrt(625-(7+dx)**2)-24)/dx"),
        "var": the variable ("dx" for Δx), "at": the value it goes to (limit only), "from"/"to"
        (definite integral only)}; then leave equation "". {} when there is nothing to work out.
  For yes/no, "explain why" or "find the mistake" items leave equation "" and put the reasoning
  (with the numbers) in explain.
takeaway: max 12 words, the one thing to remember.
visual: ONE drawing of this item with its REAL numbers and labels, with EVERY field it needs filled
        (a diagram needs nodes AND edges, a flow needs steps, a plot needs a formula in x only).
        Whatever explain points at must be a label in it. e.g.
{visual_help}
JSON only."""
EXTRAS = """
analogy: one short, concrete everyday comparison if it genuinely helps; otherwise "".
misconception: the one mistake beginners most often make here, in one sentence; otherwise "".
           Only a mistake you are sure is a real, common one."""
POINT_PICTURE = ('Refer to parts of the picture only by labels listed under "Labels in the picture"; '
                 'never invent a label.')
POINT_DRAWING = ('This item has NO picture on the page: never say "as you can see" or "in the picture"; '
                 'when you say "this points to that", it must be a part of YOUR visual below.')
SMALL_MODEL = re.compile(r"(^|[:\-])(0\.\d+|1(\.\d+)?)b\b", re.I)     # qwen3:1.7b, llama3.2:1b ...


def _small(ai):
    """Models this small invent analogies and 'common mistakes': they are not asked for them."""
    return bool(SMALL_MODEL.search(str(getattr(ai, "model", ""))))


CORE_HELP = ('{"type": "diagram", "nodes": [{"id": "a", "label": "..."}], "edges": [{"from": "a", "to": "b", '
             '"label": "..."}]}  <- any idea no special drawing fits: its 3-8 parts (words from the text) and '
             'how they connect\n'
             '{"type": "flow", "steps": [...]}  |  {"type": "table", "columns": [...], "rows": [[...]]}  |  '
             '{"type": "tree", "root": {"label": "...", "children": [...]}}  |  '
             '{"type": "cycle", "steps": [...]}  |  {"type": "timeline", "events": [...]}  |  '
             '{"type": "plot", "functions": [{"expr": "x^2 - 3", "label": "y = x² - 3"}], "x_range": [-3, 3]}')
EXTRA_FIELDS = {    # extra fields some drawings understand (the rules' example shows the rest)
    "right_triangle": 'a, b = the two shorter sides, c = the longest side (opposite the right angle); '
                      'a/b/c = the label as printed ("8cm", "x"); a_value/b_value/c_value = numbers '
                      '(leave out the unknown one); unknown = "a"|"b"|"c"',
}

TUTOR_SCHEMA = {"type": "object", "properties": {
    "kind": {"type": "string", "enum": ["problem", "example", "concept", "info"]},
    "title": {"type": "string"}, "intuition": {"type": "string"}, "explain": {"type": "string"},
    "analogy": {"type": "string"}, "misconception": {"type": "string"},
    "checkpoint": {"type": "string"}, "checkpoint_answer": {"type": "string"},
    "terms": {"type": "array", "items": {"type": "object", "properties": {
        "term": {"type": "string"}, "meaning": {"type": "string"}}, "required": ["term", "meaning"]}},
    "example": {"type": "string"},
    "known": {"type": "array", "items": {"type": "object", "properties": {
        "name": {"type": "string"}, "value": {"type": "number"}, "unit": {"type": "string"}},
        "required": ["name", "value"]}},
    "unknown": {"type": "string"}, "unit": {"type": "string"}, "equation": {"type": "string"},
    "decimals": {"type": "integer"}, "takeaway": {"type": "string"},
    "work": {"type": "object"}, "visual": {"type": "object"}},
    # every teaching field is required (an empty value is allowed): small models skip optional ones
    "required": ["kind", "title", "intuition", "explain", "terms", "example", "checkpoint",
                 "checkpoint_answer", "takeaway", "work", "visual"]}


def _visual_help(text):
    """Only the drawings that fit this item: keeps the prompt short (CPU prompt time)."""
    try:
        from teach import rules_visual
        rv = rules_visual(text)
    except Exception:
        rv = None
    lines = []
    if rv:
        shown = {k: x for k, x in rv.items() if k != "example"}
        lines.append(json.dumps(shown, ensure_ascii=False)[:700] + "   <- best fit: put this item's real values in it")
        if rv.get("type") in EXTRA_FIELDS:
            lines.append(f'{rv["type"]} fields: {EXTRA_FIELDS[rv["type"]]}')
    lines.append(CORE_HELP)
    return "\n".join(lines), rv


def tutor_item(ai, item_text, context, picture, feedback=""):
    help_txt, rv = _visual_help(item_text + " " + context)
    small = _small(ai)
    sysmsg = (TUTOR_SYSTEM.replace("{visual_help}", help_txt).replace("{extras}", "" if small else EXTRAS)
              .replace("{point}", POINT_PICTURE if picture else POINT_DRAWING))
    schema = json.loads(json.dumps(TUTOR_SCHEMA))
    if small:
        for k in ("analogy", "misconception"):
            schema["properties"].pop(k, None)
    pic = ""
    if picture:
        pic = (f"\nPicture: {picture.get('what', '')}\nLabels in the picture: {', '.join(picture.get('labels') or [])}"
               f"\nPicture facts: {'; '.join(picture.get('facts') or [])}")
    prompt = f"Page context: {context}\nItem: {item_text}{pic}"
    if feedback:
        prompt += f"\n\nYour previous answer had a problem: {feedback}\nRe-read the picture facts and answer again."

    def call():
        t = time.perf_counter()
        try:
            r = ai.client.chat(model=ai.model, messages=[{"role": "system", "content": sysmsg},
                                                         {"role": "user", "content": prompt}],
                               format=schema, think=False, keep_alive="30m",
                               options={"temperature": 0.1, "num_predict": 800 if small else 1400,
                                        "num_ctx": 4096})
            ai._count(r, t)
            txt = re.sub(r"<think>.*?</think>", "", r["message"]["content"], flags=re.S)
            ai.page_timeouts = 0
            return json.loads(txt[txt.find("{"):txt.rfind("}") + 1])
        except Exception as ex:
            ai.log(f"[pages] tutor call failed after {time.perf_counter() - t:.0f}s "
                   f"({type(ex).__name__}: {str(ex)[:80]})")
            ai.stats["fallback"] += 1
            if "timeout" in type(ex).__name__.lower() or "timed out" in str(ex).lower():
                ai.page_timeouts = getattr(ai, "page_timeouts", 0) + 1
            return None
    if not ai:
        return None, rv
    if getattr(ai, "page_timeouts", 0) >= 3:          # 3 timeouts in a row: this PC is too slow for it
        if not getattr(ai, "_page_gave_up", False):
            ai._page_gave_up = True
            ai.log("[pages] 3 AI calls in a row timed out: the rest uses the page's own words "
                   "(try --model qwen3:4b, a larger --ai-timeout, or --ollama-host with a GPU)")
        return None, rv
    out = ai._cached("pagetutor3_" + ai.model.replace(":", "_"), sysmsg + prompt, call)
    pic_src = " ".join([picture.get("what", ""), " ".join(picture.get("labels") or []),
                        " ".join(picture.get("facts") or [])]) if picture else ""
    return ground_tutor(out, f"{context} {item_text} {pic_src}", ai.log, _short(item_text, 40)), rv


# ======================================================================= 6 solve (sympy)


def _plain(expr):
    s = str(expr).replace("**", "^").replace("*", "·")
    s = re.sub(r"(\d)·([A-Za-z(])", r"\1\2", s)          # 2·x -> 2x
    return s


def _decimals(asked, context, value):
    if isinstance(asked, int) and asked >= 0:
        return asked
    m = DP_RX.search(context or "")
    if m:
        g = m.group(1).lower()
        return WORDNUM.get(g, int(g) if g.isdigit() else 2)
    if abs(value - round(value)) < 1e-9:
        return 0
    if value == 0:
        return 2
    return int(min(6, max(2, 2 - math.floor(math.log10(abs(value))))))   # 3 significant figures


_UREG = {}


def _ureg():
    if "u" not in _UREG:
        try:
            import pint
            _UREG["u"] = pint.UnitRegistry()
        except Exception:                      # pip install pint (optional)
            _UREG["u"] = None
    return _UREG["u"]


def _unit(u, ureg):
    s = str(u or "").strip().replace("²", "**2").replace("³", "**3").replace("^", "**").replace("µ", "u")
    s = re.sub(r"(?i)^(sq\.?|square)\s*(\w+)$", r"\2**2", s)
    if not s or not re.search(r"[A-Za-z]", s):
        return None
    try:
        q = ureg.Quantity(1, s)
        return None if q.dimensionless else q
    except Exception:
        return None


def convert_units(known, unit=""):
    """Pint: put every given value into ONE consistent unit before sympy solves.
    One kind of quantity (lengths in cm and mm): all go to the answer's unit, else the most used one.
    Mixed kinds (km, h, kg): all go to SI base units and the answer is converted back to `unit`.
    Temperatures and unitless numbers are left alone. Returns (known, notes, to_answer)."""
    ureg = _ureg()
    if not ureg or not known:
        return known, [], None
    qs = []
    for k in known:
        q = _unit(k.get("unit"), ureg)
        if q is not None and "[temperature]" in str(q.dimensionality):
            q = None
        qs.append(q)
    have = [q for q in qs if q is not None]
    if not have:
        return known, [], None
    target = _unit(unit, ureg)
    dims = {str(q.dimensionality) for q in have}
    out, notes, to_answer = [], [], None
    if len(dims) == 1:
        d = have[0].dimensionality
        if target is not None and target.dimensionality == d:
            goal = target.units
        else:
            from collections import Counter
            goal = ureg.Unit(Counter(str(q.units) for q in have).most_common(1)[0][0])
    else:
        goal = None
        if target is not None:
            to_answer = (1 * target.to_base_units().units, target.units)
    for k, q in zip(known, qs):
        k = dict(k)
        if q is not None and isinstance(k.get("value"), (int, float)):
            src = ureg.Quantity(float(k["value"]), q.units)
            new = src.to(goal) if goal is not None else src.to_base_units()
            if abs(new.magnitude - src.magnitude) > 1e-12 or str(new.units) != str(src.units):
                notes.append(f"{src.magnitude:g} {src.units:~P} = {new.magnitude:.6g} {new.units:~P}")
            k["value"], k["unit"] = float(new.magnitude), f"{new.units:~P}"
        out.append(k)
    return out, notes, to_answer


FUNCS = {"sqrt", "pi", "sin", "cos", "tan", "asin", "acos", "atan", "rad", "deg", "log", "ln", "exp"}
# code / SQL / logic that a model sometimes puts in "equation": not a calculation, never re-asked
NOT_MATH = re.compile(r"(?i)\b(select|sum|count|avg|case|when|then|else|end|from|where|group|join|"
                      r"return|print|if|for|while|and|or|not|true|false|null)\s*[(\w]|['\"`]|==|!=|<=|>=|&&|\|\|")


def _safe_names(equation, unknown, known):
    """Every name becomes a plain symbol: 'gamma' is surface tension here, not sympy's gamma function;
    'yield' / 'lambda' (Python keywords) get a trailing underscore."""
    import keyword

    def fix(n):
        n = str(n or "").strip()
        return n + "_" if keyword.iskeyword(n) else n
    eq = re.sub(r"\b[A-Za-z_]\w*\b", lambda m: fix(m.group(0)), str(equation or ""))
    known = [dict(k, name=fix(k.get("name"))) for k in known or [] if isinstance(k, dict)]
    return eq, fix(unknown), known


def solve(equation, unknown, known, decimals=-1, context="", unit=""):
    """Never raises. Returns (solution, None) or (None, why); a why starting with "skip:" means the
    item is not a calculation and the model is not asked again."""
    if equation and NOT_MATH.search(str(equation)):
        return None, "skip: code or logic, not a calculation"
    try:
        eq2, unk2, known2 = _safe_names(equation, unknown, known)
        sol, why = _solve(eq2, unk2, known2, decimals, context, unit)
        if sol and unk2 != str(unknown).strip():           # show 'yield', not 'yield_'
            back = lambda t: re.sub(rf"\b{re.escape(unk2)}\b", str(unknown).strip(), t)
            sol = dict(sol, lines=[back(l) for l in sol["lines"]], setup=[back(l) for l in sol["setup"]],
                       answer=back(sol["answer"]), say=back(sol["say"]))
        return sol, why
    except Exception as ex:                            # a bad set-up must never stop a long run
        return None, f"skip: solver error ({type(ex).__name__}: {str(ex)[:60]})"


def _numeric_roots(expr, x, most=6):
    """Real roots of expr(x) = 0 by scanning for sign changes and refining each one (SciPy brentq;
    sympy nsolve without SciPy). For equations sympy has no formula for: x + e^x = 5, cos x = x."""
    import sympy as sp
    try:
        import numpy as np
        f = sp.lambdify(x, expr, "numpy")
        pos = np.logspace(-6, 6, 1200)
        grid = np.concatenate([-pos[::-1], [0.0], pos])
        with np.errstate(all="ignore"):
            ys = np.asarray(f(grid), dtype=float) * np.ones_like(grid)
    except Exception:
        return []
    try:
        from scipy.optimize import brentq
    except Exception:
        brentq = None
    roots = []
    for i in range(len(grid) - 1):
        a, b, fa, fb = grid[i], grid[i + 1], ys[i], ys[i + 1]
        if not (np.isfinite(fa) and np.isfinite(fb)):
            continue
        if fa == 0:
            r = a
        elif fa * fb < 0:
            try:
                r = brentq(f, a, b, xtol=1e-12) if brentq else float(sp.nsolve(expr, x, (a + b) / 2))
            except Exception:
                continue
        else:
            continue
        with np.errstate(all="ignore"):
            fr = float(f(r))
        scale = max(1.0, abs(fa), abs(fb))
        if np.isfinite(fr) and abs(fr) <= 1e-6 * scale and all(abs(r - q) > 1e-9 * max(1, abs(r)) for q in roots):
            roots.append(float(r))                    # a real root, not a jump across a pole
        if len(roots) >= most:
            break
    return [sp.Float(r, 15) for r in roots]


def _solve(equation, unknown, known, decimals=-1, context="", unit=""):
    """Solve the model's set-up exactly. Returns ({"lines", "value", "answer", "say"}, None) or (None, why)."""
    import sympy as sp
    try:
        known, conv_notes, to_answer = convert_units(known, unit)
    except Exception:
        conv_notes, to_answer = [], None
    from sympy.parsing.sympy_parser import (convert_xor, implicit_multiplication_application,
                                            parse_expr, standard_transformations)
    T = standard_transformations + (implicit_multiplication_application, convert_xor)
    if not equation or not unknown or not str(unknown).isidentifier():
        return None, "skip: no equation or unknown"
    s = (str(equation).replace("==", "=").replace("×", "*").replace("÷", "/").replace("²", "**2")
         .replace("³", "**3").replace("√", "sqrt").replace("π", "pi").replace("−", "-"))
    if s.count("=") != 1:
        return None, f"the equation '{equation}' must contain exactly one '='"
    names = {k.get("name") for k in known or [] if str(k.get("name", "")).isidentifier()} | {unknown}
    names |= set(re.findall(r"\b[A-Za-z_]\w*\b", s)) - FUNCS            # every name is a symbol
    loc = {n: sp.Symbol(n, real=True) for n in names}
    loc.update(pi=sp.pi, sqrt=sp.sqrt, sin=sp.sin, cos=sp.cos, tan=sp.tan, asin=sp.asin, acos=sp.acos,
               atan=sp.atan, rad=sp.rad, deg=sp.deg, log=sp.log, ln=sp.log, exp=sp.exp)
    try:
        L, R = s.split("=")
        lhs, rhs = parse_expr(L, local_dict=loc, transformations=T), parse_expr(R, local_dict=loc, transformations=T)
    except Exception as ex:
        return None, f"could not read the equation '{equation}' ({type(ex).__name__})"
    x = loc[unknown]
    vals = {}
    for k in known or []:
        n = k.get("name")
        if n in loc and n != unknown:
            try:
                vals[loc[n]] = sp.nsimplify(float(k.get("value")), rational=True)
            except Exception:
                pass
    if not (isinstance(lhs, sp.Basic) and isinstance(rhs, sp.Basic)):
        return None, f"skip: '{equation}' is not an equation sympy can read"
    l2, r2 = lhs.subs(vals), rhs.subs(vals)
    if l2 == x and r2.is_number and not vals and not re.search(r"[-+*/^()]", s.split("=", 1)[1]):
        return None, "skip: it only states a value, nothing to calculate"
    left = (l2 - r2).free_symbols - {x}
    if left:
        return None, f"no value was given for {', '.join(map(str, left))}"
    if x not in (l2 - r2).free_symbols:
        return None, f"the equation does not contain the unknown {unknown}"
    numeric, failed = False, False
    try:
        sols = sp.solve(sp.Eq(l2, r2), x)
    except Exception:                                  # e.g. cos x = x: no formula for it
        sols, failed = [], True
    if not sols:                                       # find the number instead (SciPy)
        sols = _numeric_roots(l2 - r2, x)
        numeric = bool(sols)
        if not sols and failed:
            return None, "sympy could not solve it and no number fits it"
    real = []
    for z in sols:
        zv = complex(sp.N(z))
        if abs(zv.imag) < 1e-9:
            real.append((z, zv.real))
    if not real:
        return None, (f"'{equation}' has no real solution with these values - a value is probably on the "
                      "wrong place - check which given value belongs to which name in the equation")
    pos = [r for r in real if r[1] >= 0]
    ureg = _ureg()
    uq = _unit(unit, ureg) if ureg else None
    measure = (uq is not None and "[length]" in str(uq.dimensionality)) or bool(
        re.search(r"(?i)\b(length|side|distance|height|width|perimeter|radius|diagonal)\b|how (far|long|high|tall)",
                  context or ""))
    if measure and not pos:
        return None, f"'{equation}' only gives a negative {unknown}, which cannot be a length"
    pos = [r for r in pos if r[1] > 0] or pos
    z, v = (pos or real)[0]
    if to_answer is not None:                          # SI result -> the unit the question asks for
        try:
            v2 = (v * to_answer[0]).to(to_answer[1]).magnitude
            if abs(v2 - v) > 1e-9 * max(1, abs(v)):
                v, z = v2, sp.nsimplify(v2)
                conv_notes.append(f"answer converted to {unit}")
        except Exception:
            pass
    d = _decimals(decimals, context, v)
    exact_int = abs(v - round(v)) < 1e-9
    num = f"{round(v):d}" if exact_int and d == 0 else f"{v:.{d}f}"
    decimal_inputs = bool(re.search(r"\d\.\d", s)) or any(
        abs(float(k.get("value") or 0) - round(float(k.get("value") or 0))) > 1e-9
        for k in known or [] if isinstance(k.get("value"), (int, float)))

    def show(e):
        e = sp.nsimplify(e) if not decimal_inputs else e
        if decimal_inputs and getattr(e, "is_number", False):
            return f"{float(e):.6g}"
        if decimal_inputs:
            e = e.xreplace({r: sp.Float(f"{float(r):.6g}") for r in e.atoms(sp.Rational) if r.q != 1})
        return _plain(e)
    lines = [s.replace("**", "^").replace("*", "·").strip()]
    head = [f"units: {'; '.join(conv_notes)}"] if conv_notes else []
    if vals:                                           # the given values put in, as written
        t = s
        for k in known or []:
            n = k.get("name")
            if n in loc and n != unknown and isinstance(k.get("value"), (int, float)):
                v_ = float(k["value"])
                t = re.sub(rf"\b{re.escape(n)}\b", f"{v_:g}" if v_ >= 0 else f"({v_:g})", t)
        lines.append(t.replace("**", "^").replace("*", "·").strip())
    sub = f"{show(l2)} = {show(r2)}"
    lines.append(sub)
    try:                                               # isolate a single power: x^2 + 25 = 64 -> x^2 = 39
        e = sp.expand(l2 - r2)
        p = sp.Poly(e, x)
        terms = p.terms()
        if len(terms) == 2 and terms[1][0] == (0,) and terms[0][0][0] >= 1:
            n_, A = terms[0][0][0], terms[0][1]
            B = terms[1][1]
            lines.append(f"{_plain(x ** n_)} = {show(-B / A)}")
    except Exception:
        pass
    ex_str = _plain(sp.nsimplify(z)) if not numeric else num
    if not exact_int and ex_str != num and not decimal_inputs and len(ex_str) <= 14:
        lines.append(f"{unknown} = {ex_str}")
    u = f" {unit}" if unit else ""
    lines.append(f"{unknown} {'=' if exact_int else '≈'} {num}{u}")
    say = (f"So {unknown} = {num}{u}." if exact_int else
           f"So {unknown} is about {num}{u}" + (f", to {d} decimal place{'s' if d != 1 else ''}."
                                                if d and ((isinstance(decimals, int) and decimals >= 0) or
                                                          DP_RX.search(context or "")) else "."))
    clean = []
    for l in lines:                                    # no line twice in a row
        if not clean or l.replace(" ", "") != clean[-1].replace(" ", ""):
            clean.append(l)
    if len(clean) > 5:
        clean = clean[:1] + clean[-4:]
    if numeric:
        say = "There is no neat formula for this one, so we find the number that makes both sides equal. " + say
    given = [n for n in conv_notes if not n.startswith("answer")]
    if given:
        say = f"First the units: {'; '.join(given)}. " + say
    return {"lines": head + clean, "value": v, "answer": f"{unknown} = {num}{u}", "say": say,
            "setup": (head + clean)[:len(head) + min(2, len(clean) - 1)]}, None


# ======================================================================= code on the page (v5 reader)

NUMBERED = re.compile(r"^\s*(\d{1,4})(?:\s+(.*))?$")


def _lang(code):
    """v5's language detection, plus C and JavaScript (v5 only knew Python/Java/C#/SQL)."""
    from pdfread import code_lang
    lang = code_lang(code)
    if lang in (None, "java") and re.search(r"#include\s*<|\bprintf\s*\(|\bscanf\s*\(|\bint\s+main\s*\(|malloc\(", code):
        return "c"
    if lang is None and re.search(r"\b(function\s+\w+\s*\(|const\s+\w+\s*=|let\s+\w+\s*=|console\.log|=>)", code):
        return "javascript"
    return lang


def find_code(pdf, index):
    """Code listings on a page with their boxes: [{"code", "lang", "l", "b", "r", "t"}].
    v5's rule: a monospace font, or 3+ code-looking lines in a row; listings with printed line
    numbers ("1 #include", "2 ...") are recognised and the numbers removed, keeping indentation."""
    import pypdfium2 as pdfium
    from codeblocks import rebuild_code
    from pdfread import BULLET, CODE_LINE, MONO_FONT, text_lines
    doc = pdfium.PdfDocument(str(pdf))
    try:
        lines = text_lines(doc[index], index + 1)
    finally:
        doc.close()
    rows = []
    for L in lines:                                   # strip printed line numbers, keep the code's x
        t = L["text"].strip()
        m = NUMBERED.match(t)
        num, x0, body = None, L["x0"], t
        if m and (m.group(2) is None or len(L.get("cells", [])) >= 2):
            num = int(m.group(1))
            body = (m.group(2) or "").strip()
            cells = L.get("cells") or []
            x0 = cells[1][0] if len(cells) >= 2 and cells[0][1].strip().isdigit() else L["x0"] + L["cw"] * (len(m.group(1)) + 1)
        rows.append({"L": L, "num": num, "x0": x0, "text": body})

    import ccna

    def codeish(r):
        t = r["text"]
        return bool(MONO_FONT.search(r["L"].get("font", "")) or ccna.LOOKS_IOS.match(t) or
                    (CODE_LINE.match(t) and not BULLET.match(t) and len(t) < 120 and not t.endswith(".")) or
                    re.match(r"^\s*(//|/\*|\*|#include|#define|\}|\{|\)\s*;?$)", t))

    caption = re.compile(r"^\s*(Code Sample|Listing|Program|Figure|Fig\.|Table|Example)\s*\d", re.I)

    def prose(t):                                     # "The full program can be found in Code"
        if re.search(r"\d+\.\d+\.\d+\.\d+|\b(up|down)\s*$", t):  # a row of show output (CCNA)
            return False
        return len(re.findall(r"[A-Za-z]{2,}", t)) >= 6 and not re.search(r"[;{}=()\[\]]|//|#", t)

    out, i = [], 0
    while i < len(rows):
        r = rows[i]
        numbered = r["num"] is not None
        if not (codeish(r) or numbered):
            i += 1
            continue
        run, j = [i], i + 1
        while j < len(rows):
            rj, prev = rows[j], rows[run[-1]]
            seq = rj["num"] is not None and prev["num"] is not None and 0 < rj["num"] - prev["num"] <= 3
            if caption.match(rj["text"]) or (not seq and prose(rj["text"])):
                break
            if seq or codeish(rj) or (rj["x0"] > r["x0"] + 4 and not rj["text"].endswith(".") and len(rj["text"]) < 100) \
                    or rj["text"] in ("{", "}", "};"):
                run.append(j)
                j += 1
            else:
                break
        nums = [rows[k]["num"] for k in run if rows[k]["num"] is not None]
        mono = any(MONO_FONT.search(rows[k]["L"].get("font", "")) for k in run)
        good = len(run) >= 3 or (mono and len(run) >= 2) or (len(nums) >= 2 and len(run) >= 2)
        if good:
            code = rebuild_code([(rows[k]["x0"], rows[k]["L"]["y"], rows[k]["text"], rows[k]["L"]["cw"])
                                 for k in run if rows[k]["text"]])
            lang = ccna.code_kind(code) or _lang(code)       # Cisco CLI / show output first (CCNA labs)
            if lang and code.strip():
                Ls = [rows[k]["L"] for k in run]
                out.append({"code": code.rstrip() + "\n", "lang": lang,
                            "l": min(L["x0"] for L in Ls) - 2, "r": max(L["x1"] for L in Ls) + 2,
                            "b": min(L["y"] - L["h"] for L in Ls) - 2, "t": max(L["y"] + L["h"] for L in Ls) + 2})
                i = j
                continue
        i += 1
    return out


def _inside(u, box, pad=1):
    cy = (u["b"] + u["t"]) / 2
    cx = (u["l"] + u["r"]) / 2
    return box["b"] - pad <= cy <= box["t"] + pad and box["l"] - pad <= cx <= box["r"] + pad


def sql_tables(source):
    """codefix's runnable SQL (-- setup / -- query) -> the v4 'sql' drawing's tables + query."""
    import sqlite3
    setup = source.split("-- query")[0].replace("-- setup", "")
    query = source.split("-- query")[1].strip().rstrip(";") if "-- query" in source else ""
    con = sqlite3.connect(":memory:")
    try:
        con.executescript(setup)
        tables = {}
        for (name,) in con.execute("SELECT name FROM sqlite_master WHERE type='table'"):
            cur = con.execute(f'SELECT * FROM "{name}" LIMIT 6')
            tables[name] = {"columns": [c[0] for c in cur.description], "rows": [list(r) for r in cur.fetchall()]}
        con.execute(query).fetchall()                   # the drawing runs it again; it must work here
        return {"type": "sql", "tables": tables, "query": query} if tables and query else None
    except Exception:
        return None
    finally:
        con.close()


def run_code(cb, context):
    """Make the page's code really run (v5 codefix) and trace it (v4 tracer) -> a drawing or None."""
    try:
        from codefix import make_runnable
        job = make_runnable(cb["code"], cb["lang"], context)
    except Exception:
        return None, None
    if not job:
        return None, None
    if job["lang"] == "python":
        from teach import _valid
        v = _valid({"type": "code_trace", "code": job["source"], "call": job["call"]})
        return v, job
    if job["lang"] == "sql":
        return sql_tables(job["source"]), job
    return None, job                       # Java/C#: runnable, but v4 draws traces for Python only


CODE_SYSTEM = """You are an expert programming tutor making a video lesson about ONE code listing from a
page of a textbook or handout. Use the page text for context.
title: max 7 words. explain: 3-5 short spoken sentences: what the program/function is for, how it
works overall, and the one idea a beginner must notice (e.g. integer division, an off-by-one, a loop
invariant). walkthrough: the important lines in order, up to 8 items {"line": number as shown in the
listing, "note": what that line does and why, max 18 words}. output: what it prints or returns for
its example input, or "" if it reads input or you are unsure. takeaway: max 12 words. JSON only."""
CODE_SCHEMA = {"type": "object", "properties": {
    "title": {"type": "string"}, "explain": {"type": "string"},
    "walkthrough": {"type": "array", "items": {"type": "object", "properties": {
        "line": {"type": "integer"}, "note": {"type": "string"}}, "required": ["line", "note"]}},
    "output": {"type": "string"}, "takeaway": {"type": "string"}},
    "required": ["title", "explain", "walkthrough", "takeaway"]}


def tutor_code(ai, cb, context):
    if not ai:
        return None
    numbered = "\n".join(f"{k:>3}| {ln}" for k, ln in enumerate(cb["code"].rstrip("\n").split("\n"), 1))
    prompt = f"Page context: {context[:1500]}\n\nLanguage: {cb['lang']}\nListing:\n{numbered}"

    def call():
        t = time.perf_counter()
        try:
            r = ai.client.chat(model=ai.model, messages=[{"role": "system", "content": CODE_SYSTEM},
                                                         {"role": "user", "content": prompt}],
                               format=CODE_SCHEMA, think=False, keep_alive="30m",
                               options={"temperature": 0.1, "num_predict": 600, "num_ctx": 4096})
            ai._count(r, t)
            txt = re.sub(r"<think>.*?</think>", "", r["message"]["content"], flags=re.S)
            return json.loads(txt[txt.find("{"):txt.rfind("}") + 1])
        except Exception as ex:
            ai.log(f"[pages] code call failed after {time.perf_counter() - t:.0f}s ({type(ex).__name__})")
            ai.stats["fallback"] += 1
            return None
    out = ai._cached("pagecode_" + ai.model.replace(":", "_"), CODE_SYSTEM + prompt, call)
    return out if isinstance(out, dict) else None


def code_scenes(cb, context, ai, title, sid, page):
    """One code listing -> scenes: really run and traced when possible, else an explained walk-through.
    Long listings are shown 20 lines at a time."""
    traced, job = run_code(cb, context)
    out = tutor_code(ai, cb, context)
    lines = cb["code"].rstrip("\n").split("\n")
    explain = _short((out or {}).get("explain") or "", 700)
    name = _short(f"{title}: {(out or {}).get('title') or cb['lang'] + ' code'}", 70)
    scenes = []
    if traced and traced.get("type") == "code_trace" and len(lines) <= 22:
        scenes.append({"id": sid, "title": name + " (run)", "idea_kind": "code", "visual_type": "code_trace",
                       "visuals": [traced], "narration": (explain + " Here it is running, line by line, with the "
                                                          "real values.").strip(),
                       "note": _short((out or {}).get("takeaway") or "", 110), "source": {"pages": [page]}})
        return scenes, "ran"
    if traced and traced.get("type") == "sql":
        scenes.append({"id": sid, "title": name + " (run)", "idea_kind": "code", "visual_type": "sql",
                       "visuals": [traced], "narration": (explain + " Here is the query running on sample "
                                                          "tables.").strip(),
                       "note": _short((out or {}).get("takeaway") or "", 110), "source": {"pages": [page]}})
        return scenes, "ran"
    walk = [w for w in (out or {}).get("walkthrough") or [] if isinstance(w, dict)
            and isinstance(w.get("line"), int) and 1 <= w["line"] <= len(lines) and w.get("note")]
    if not walk:                               # no AI: step through the lines that do something
        walk = [{"line": k, "note": ""} for k, ln in enumerate(lines, 1)
                if ln.strip() and not re.match(r"^\s*(//|/\*|\*|#include|\}|\{)", ln.strip())][:8]
    for c0 in range(0, len(lines), 20):        # 20 lines per screen
        chunk = lines[c0:c0 + 20]
        steps = [{"line": w["line"] - c0, "note": _short(w["note"], 140)} for w in walk if c0 < w["line"] <= c0 + 20]
        if not steps:
            steps = [{"line": 1, "note": ""}]
        part = f" ({c0 // 20 + 1}/{(len(lines) + 19) // 20})" if len(lines) > 20 else ""
        said = " ".join(w["note"].rstrip(". ") + "." for w in walk if c0 < w["line"] <= c0 + 20 and w["note"])
        narr = (explain + " " if c0 == 0 else "") + said
        if c0 + 20 >= len(lines) and (out or {}).get("output"):
            narr += f" It prints: {_short(out['output'], 120)}."
        scenes.append({"id": f"{sid}-C{c0 // 20 + 1}", "title": name + part,
                       "idea_kind": "code", "visual_type": "code_trace",
                       "visuals": [{"type": "code_trace", "code": "\n".join(chunk), "steps": steps}],
                       "narration": narr.strip() or f"Let's read this {cb['lang']} code.",
                       "note": _short((out or {}).get("takeaway") or "", 110) if c0 == 0 else "",
                       "source": {"pages": [page]}})
    return scenes, ("runs" if job else "explained")


# ======================================================================= 7 scenes


def _draws(v):
    """True if this visual really puts something on the screen (a test draw on a scratch canvas)."""
    import contextlib
    import io
    import visuals
    from canvas import Canvas
    try:
        cv = Canvas()
        kind = visuals.kind_of(v)
        with contextlib.redirect_stdout(io.StringIO()):
            visuals.BUILDERS[kind](cv, v, (60, 140, 1540, 720), 1)
        return len(cv.elements) >= 2
    except Exception:
        return False


def _salvage(v):
    """The words a drawing that failed still holds (its nodes, steps or labels) as a flow."""
    if not isinstance(v, dict):
        return None
    for val in v.values():
        if isinstance(val, list) and 2 <= len(val) <= 8:
            words = [x if isinstance(x, str) else (x.get("label") or x.get("name") or x.get("text") or "")
                     if isinstance(x, dict) else "" for x in val]
            words = [_short(w, 40) for w in words if isinstance(w, str) and w.strip()]
            if len(words) == len(val):
                kind = "cycle" if str(v.get("type")) == "cycle" else "flow"
                return {"type": kind, "steps": words}
    return None


def idea_visual(o, title):
    """The drawing for an item whose own visual draws nothing: what the failed visual still holds,
    else a map of the idea and its key terms, else None (the item's sentences as a list)."""
    got = _salvage((o or {}).get("visual"))
    if got and _draws(got):
        return got
    terms = [t for t in (o or {}).get("terms") or [] if isinstance(t, dict) and str(t.get("term", "")).strip()][:5]
    if len(terms) < 2:
        return None
    centre = _short(re.sub(r"^.*?:\s*", "", title or "") or "This idea", 40)
    nodes = [{"id": "idea", "label": centre}] + [
        {"id": f"t{i}", "label": _short(t["term"], 30)}          # the key-terms scene defines them
        for i, t in enumerate(terms)]
    v = {"type": "diagram", "nodes": nodes, "edges": [{"from": "idea", "to": f"t{i}"} for i in range(len(terms))]}
    return v if _draws(v) else None


def _visual_ok(v, rv):
    """A drawing the engine can draw (it is test-drawn first), with the item's own values on top of
    the rule's defaults. None when it would draw nothing."""
    out = _visual_fields(v, rv)
    return out if out and _draws(out) else None


def _visual_fields(v, rv):
    if not isinstance(v, dict) or not v.get("type"):
        return None
    import visuals
    t = str(v["type"]).strip()
    t = visuals.ALIASES.get(t, t) if hasattr(visuals, "ALIASES") else t
    if t in ("figure", "list", "equation") or t not in visuals.BUILDERS:
        return None
    try:
        from teach import _valid
        ok = _valid(dict(v, type=t))
        if ok:
            return ok
    except Exception:
        pass
    if rv and rv.get("type") == t:
        out = dict(rv)
        out.update({k: val for k, val in v.items() if val not in (None, "", [], {})})
        out.pop("formulas", None) if "formulas" not in v else None
        return out
    return dict(v, type=t)


GENERIC = {"diagram", "flow", "table", "tree", "cycle", "timeline", "list", "arch"}


def _exact_types():
    """Drawings whose rules only fire on an exact match (a named molecule, a ledger, a truss ...)."""
    try:
        import latexlib
        return set(latexlib.SPECS) | {"molecule2d", "electron_config", "balance", "punnett", "vsepr", "code_trace", "sql"}
    except Exception:
        return {"molecule2d", "electron_config", "balance", "punnett", "vsepr"}
PAUSE_S = 5.0          # silent seconds on a "your turn" card, to think before the answer
CHECKS_PER_PAGE = 2    # more than this and the video stops moving


def _register_card():
    """'prompt_card': a big question / answer card (the checkpoint scenes)."""
    import visuals
    if "prompt_card" in visuals.BUILDERS:
        return
    from canvas import INK, MUTED, fit_text

    def build_prompt_card(cv, v, box, step):
        x0, y0, x1, y1 = box
        W, H = x1 - x0, y1 - y0
        w, h = min(W, 980), min(H, 380)
        x, y = x0 + (W - w) / 2, y0 + (H - h) / 2
        answer = v.get("tone") == "answer"
        cv.rect(x, y, w, h, step, "#ebfbee" if answer else "#fff9db", "#2f9e44" if answer else "#f08c00", 2.5)
        cv.text(x + 36, y + 26, str(v.get("label") or ("Answer" if answer else "Your turn")), step, 26,
                "#2f9e44" if answer else "#e8590c", "left", "top", math=False)
        step += 1
        txt, sz = fit_text(str(v.get("text") or ""), w - 72, h - 110, 34, 18)
        cv.text(x + 36, y + 78, txt, step, sz, INK, "left", "top", math=False)
        step += 1
        if not answer:
            cv.text(x + w - 36, y + h - 24, "pause and think", step, 18, MUTED, "right", "bottom", math=False)
            step += 1
        return step
    visuals.BUILDERS["prompt_card"] = build_prompt_card

    def build_term_cards(cv, v, box, step):
        """Key terms as cards (an icon when one matches the term) and an example card below them."""
        x0, y0, x1, y1 = box
        terms = [t for t in v.get("terms") or [] if isinstance(t, dict) and t.get("term")][:3]
        ex = str(v.get("example") or "").strip()
        W, H = x1 - x0, y1 - y0
        ex_h = 150 if ex else 0
        n = max(1, len(terms))
        gap = 22
        ch = min(150, (H - ex_h - gap * n) / n) if terms else 0
        colors = [("#e7f5ff", "#1971c2"), ("#fff4e6", "#e8590c"), ("#f3f0ff", "#7048e8")]
        y = y0 + max(0, (H - ex_h - n * (ch + gap)) / 2) if terms else y0
        for i, t in enumerate(terms):
            fill, edge = colors[i % 3]
            cv.rect(x0, y, W, ch, step, fill, edge, 2)
            has_icon = cv.icon(str(t["term"]), x0 + 18, y + (ch - 84) / 2, 84, step)
            tx = x0 + (122 if has_icon else 28)
            name, nsz = fit_text(str(t["term"]), 300, ch - 24, 30, 18)
            cv.text(tx, y + ch / 2, name, step, nsz, edge, "left", "middle", math=False)
            mean, msz = fit_text(str(t.get("meaning") or ""), W - (tx - x0) - 360, ch - 24, 24, 15)
            cv.text(tx + 330, y + ch / 2, mean, step, msz, INK, "left", "middle", math=False)
            y += ch + gap
            step += 1
        if ex:
            ey = y1 - ex_h
            cv.rect(x0, ey, W, ex_h - 8, step, "#ebfbee", "#2f9e44", 2)
            cv.text(x0 + 28, ey + 18, "Example", step, 22, "#2f9e44", "left", "top", math=False)
            txt, sz = fit_text(ex, W - 56, ex_h - 70, 26, 15)
            cv.text(x0 + 28, ey + 52, txt, step, sz, INK, "left", "top", math=False)
            step += 1
        return step
    visuals.BUILDERS["term_cards"] = build_term_cards


def _short(s, n):
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    return s if len(s) <= n else s[:n - 1].rsplit(" ", 1)[0] + "…"


def tutor_pdf(pdf, pages=None, ai=None, log=print, lesson_no=1, scale=2.0, max_retry=1, title=None):
    """The whole PDF -> one lesson IR, page by page, every item taught."""
    from pathlib import Path
    pdf = Path(pdf)
    t0 = time.perf_counter()
    layout = read_layout(pdf, pages)
    plan = []
    last_section = ""
    for P in layout:
        try:                                            # code listings first (v5 reader), so code lines
            P["code"] = find_code(pdf, P["index"])      # never become fake headings or questions
        except Exception as ex:
            log(f"[pages] p{P['page']}: code reader skipped ({type(ex).__name__}: {str(ex)[:60]})")
            P["code"] = []
        for cb in P["code"]:
            P["lines"] = [u for u in P["lines"] if not _inside(u, cb)]
            P["labels"] = [lb for lb in P["labels"] if not _inside(lb, cb)]
        P["page_text"] = " ".join(u["s"] for u in P["lines"])
        P["prev_section"] = last_section
        P["blocks"] = segment(P)
        for b_ in P["blocks"]:
            if NUM_HEAD.match(b_.get("head") or "") or (b_.get("section") and not b_.get("head", "").startswith(("Question", "Exercise", "Example"))):
                last_section = (b_.get("head") if NUM_HEAD.match(b_.get("head") or "") else b_["section"]) or last_section
        for cb in P["code"]:                            # each listing belongs to the block it sits in
            cy = (cb["b"] + cb["t"]) / 2
            home = [b for b in P["blocks"] if b["bottom"] - 4 <= cy <= b["top"] + 4] or \
                   [b for b in P["blocks"] if b["top"] >= cy]
            if home:
                min(home, key=lambda b: b["top"] - cy).setdefault("code", []).append(cb)
            else:
                P["blocks"].append({"label": f"Code on page {P['page']}", "head": "Code", "section": "",
                                    "lines": [], "top": cb["t"], "bottom": cb["b"], "first": "", "text": "",
                                    "figs": [], "parts": [], "code": [cb], "code_only": True})
        med = _body_h(P["lines"])
        for b in P["blocks"]:                           # typeset maths: let the vision model read it
            frags = [u for u in b["lines"] if _mathy(u["s"]) or u["h"] < med * 0.6]
            if len(frags) >= 3 and not b["figs"]:
                b["figs"].append({"l": min(u["l"] for u in b["lines"]), "r": max(u["r"] for u in b["lines"]),
                                  "b": max(b["bottom"], min(u["b"] for u in b["lines"])), "t": b["top"],
                                  "math": True})
        n_items = sum(max(1, len(b["parts"])) if not b.get("code_only") else 0 for b in P["blocks"]) + len(P["code"])
        plan.append(n_items)
    total = sum(plan)
    # the running header is usually the document's title ("Pythagoras"); else the first line
    heads = [s for P in layout for s in P.get("dropped", []) if not BOILER_RX.search(s)]
    first_text = heads[0] if heads else next((u["s"] for P in layout for u in P["lines"]), pdf.stem)
    doc_title = title or _short(re.sub(r"[_-]+", " ", pdf.stem), 60)
    log(f"[pages] {pdf.name}: {len(layout)} pages, {total} items to teach "
        f"({', '.join('p%d:%d' % (P['page'], n) for P, n in zip(layout, plan))}), "
        f"AI: {getattr(ai, 'model', None) or 'off'}, pictures: {getattr(ai, 'vision', None) or 'text/OCR only'}")
    scenes = []
    stats = {"items": 0, "solved": 0, "retried": 0, "unsolved": 0, "pictures": 0, "drawn": 0, "code": 0,
             "checkpoints": 0, "terms": 0}
    _register_card()
    import ccna
    ccna.register()
    ccna_seen, topo_seen = set(), set()                  # subnetting questions / networks already drawn
    taught = set()                                       # a key term is taught once per lesson

    def add_terms(o, title, iid, page, kind, first_part):
        """One 'key terms & example' scene after the item's explanation (new terms only)."""
        if not o or not first_part:
            return
        terms = []
        for t in o.get("terms") or []:
            if isinstance(t, dict) and str(t.get("term") or "").strip() and str(t.get("meaning") or "").strip():
                k = re.sub(r"\W+", " ", str(t["term"]).lower()).strip()
                if k and k not in taught and len(k) < 40:
                    taught.add(k)
                    terms.append({"term": _short(t["term"], 40), "meaning": _short(t["meaning"], 140)})
        ex = _short(o.get("example"), 220) if kind != "problem" else ""
        if ex and ex.lower() in taught:                  # the same example is not shown twice
            ex = ""
        elif ex:
            taught.add(ex.lower())
        if not terms and not ex:
            return
        said = " ".join(f"{t['term']}: {t['meaning'].rstrip('.')}." for t in terms[:3])
        narr = (("Key terms. " + said) if terms else "") + ((" For example: " + ex) if ex else "")
        add({"id": iid + "-K", "title": _short(f"{title}: key terms" if terms else f"{title}: example", 70),
             "idea_kind": "terms", "visual_type": "term_cards",
             "visuals": [{"type": "term_cards", "terms": terms[:3], "example": ex}],
             "narration": narr.strip(), "note": "", "source": {"pages": [page]}})
        stats["terms"] += len(terms)
    done = 0

    def add(sc):
        sc.setdefault("units", [])
        sc.setdefault("note", "")
        sc.setdefault("concept", "")
        scenes.append(sc)

    for P in layout:
        tp0 = time.perf_counter()
        if not P["blocks"] and not P["figs"] and not P["code"]:
            log(f"[pages] page {P['page']}: blank (no text, pictures or code) - skipped")
            continue
        img = render_page(pdf, P["index"], scale)
        page_fig = crop(img, P, {"l": 0, "b": 0, "r": P["W"], "t": P["H"]}, scale, pad=0, max_side=1000)
        names = [f"{b['label']}" + (f" ({len(b['parts'])} parts)" if len(b["parts"]) > 1 else "")
                 for b in P["blocks"]]
        pid = f"L{lesson_no:02d}-P{P['page']:03d}"
        add({"id": pid, "title": f"Page {P['page']}" + (f": {P['blocks'][0]['section']}"
                                                         if P["blocks"] and P["blocks"][0]["section"] else ""),
             "idea_kind": "page", "visual_type": "figure", "visuals": [dict(page_fig, caption=f"page {P['page']}")],
             "narration": f"Page {P['page']}. " + (f"On this page: {'; '.join(names)}. We will go through everything."
                                                  if names else "Let's read it together."),
             "source": {"pages": [P["page"]]}})
        try:                                            # a CCNA lab's Addressing Table, drawn as the network
            rows = ccna.addressing_table([u["s"] for u in P["lines"]])
            key = tuple(sorted({r["device"] for r in rows}))
            if rows and key not in topo_seen:
                topo_seen.add(key)
                add(ccna.topology_scene(rows, pid, P["page"]))
                stats["ccna_topology"] = stats.get("ccna_topology", 0) + 1
                log(f"[ccna] p{P['page']}: addressing table, {len(rows)} rows -> network drawing")
        except Exception as ex:
            log(f"[ccna] p{P['page']}: addressing table skipped ({type(ex).__name__}: {str(ex)[:60]})")
        for bi, b in enumerate(P["blocks"], 1):
            try:
                context = f"{b['label']}: {b['text']}".strip()
                bid = f"{pid}-B{bi:02d}"
                items = [] if b.get("code_only") else (b["parts"] or [{"label": "", "text": "", "figs": []}])
                if b["parts"] and len(b["parts"]) > 1 or (b["parts"] and b["text"]):
                    box = {"l": 0, "r": P["W"], "t": b["top"] + 4, "b": max(0, b["bottom"])}
                    add({"id": bid, "title": b["head"] or b["label"], "idea_kind": "question", "visual_type": "figure",
                         "visuals": [crop(img, P, box, scale, pad=2)],
                         "narration": (_overview(b) if b.get("bullets") or b["parts"] and b["parts"][0].get("bullet")
                                       else _short(b["text"] or b["label"], 600) or b["label"]),
                         "source": {"pages": [P["page"]]}})
                shared = []
                for f in b["figs"]:                          # a picture for the whole question
                    fv = crop(img, P, f, scale)
                    words = text_inside(P, f) + ocr_words(fv["png"])
                    shared.append((fv, read_figure(ai, fv, context, list(dict.fromkeys(words)))))
                    stats["pictures"] += 1
                for ii, it in enumerate(items, 1):
                    done += 1
                    stats["items"] += 1
                    a = time.perf_counter()
                    mine = []
                    for f in it.get("figs", []):
                        fv = crop(img, P, f, scale)
                        words = text_inside(P, f) + ocr_words(fv["png"])
                        mine.append((fv, read_figure(ai, fv, f"{context} part {it['label']}",
                                                     list(dict.fromkeys(words)))))
                        stats["pictures"] += 1
                    pics = mine or shared
                    item_text = (f"{b['label']} {it['label']} {it['text']}".strip() if it["label"] else
                                 f"{b['label']}: {b['text']}")
                    picture = None
                    pics_real = [x for x in pics if x[1].get("what") or x[1].get("facts")]
                    if pics_real:
                        pics = pics_real
                    if pics_real:
                        picture = {"what": " ".join(p[1]["what"] for p in pics if p[1]["what"]),
                                   "labels": [x for p in pics for x in p[1]["labels"]],
                                   "facts": [x for p in pics for x in p[1]["facts"]]}
                    out, rv = tutor_item(ai, item_text, context, picture) if ai else \
                        (None, _visual_help(item_text + " " + context)[1])     # exact drawings need no AI
                    sol, why = None, None
                    tries = 0
                    has_numbers = bool(re.search(r"\d", item_text + " " + " ".join((picture or {}).get("labels") or [])))
                    while isinstance(out, dict) and out.get("equation") and tries <= max_retry:
                        sol, why = solve(out.get("equation"), out.get("unknown"), out.get("known"),
                                         out.get("decimals", -1), context + " " + it["text"], out.get("unit") or "")
                        fixable = not why or not (why.startswith("skip:") or
                                                  (why.startswith("no value") and not has_numbers))
                        if sol or tries == max_retry or not fixable:
                            break
                        tries += 1
                        stats["retried"] += 1
                        log(f"[pages] p{P['page']} {b['label']} {it['label']}: {why}; asking again")
                        again, _ = tutor_item(ai, item_text, context, picture, feedback=why)
                        if isinstance(again, dict):
                            out = again
                        else:
                            break
                    if sol:
                        stats["solved"] += 1
                    elif isinstance(out, dict) and out.get("equation") and why and not why.startswith("skip:") \
                            and has_numbers:
                        stats["unsolved"] += 1
                        log(f"[pages] p{P['page']} {b['label']} {it['label']}: not solved ({why}); "
                            "explanation only")
                    der = None                                 # a limit / derivative / integral, worked out
                    if not sol and isinstance(out, dict) and isinstance(out.get("work"), dict) and out["work"]:
                        from derive import derive
                        der = derive(out["work"])
                        if der:
                            stats["derived"] = stats.get("derived", 0) + 1
                    iid = f"{bid}-I{ii:02d}"
                    title = (f"{b['head'] or b['label']} {it['label']}".strip() if it["label"]
                             else (b["head"] or b["label"]))
                    if isinstance(out, dict):
                        title = _short(f"{title}: {out.get('title', '')}" if out.get("title") else title, 70)
                    o = out if isinstance(out, dict) else {}
                    explain = _short(o.get("explain") or "", 700)
                    lesson = " ".join(x for x in [_short(o.get("intuition"), 300), explain,
                                                  _short(o.get("analogy"), 240),
                                                  ("Watch out: " + _short(o.get("misconception"), 240))
                                                  if o.get("misconception") else ""] if x)
                    if not lesson:                            # no AI answer: the page's own words
                        lesson = f"{title}. " + (it["text"] or b["text"] or "") + (
                            " " + " ".join(p[1]["what"] for p in pics if p[1]["what"]) if pics else "")
                    fig = [p[0] for p in pics[:1]]
                    own = (_visual_ok(o.get("visual"), rv) or idea_visual(o, title)) if o else None
                    # the engine has an exact drawing for this item (molecule, Lewis structure, ledger, truss...)
                    # but the model drew a generic box diagram: the exact drawing wins
                    mv = o.get("visual") if isinstance(o.get("visual"), dict) else {}
                    # decided on the item's OWN words (a bullet, or a part + its question), not the whole section,
                    # and only for drawings whose rules are exact (molecules, LaTeX drawings, configurations ...)
                    own_txt = " ".join([b.get("head") or b["label"], it["text"] or b["text"]] +
                                       ([b["text"]] if it.get("label") and not it.get("bullet") else []))
                    rv2 = _visual_help(own_txt)[1]
                    if rv2 and rv2.get("type") in _exact_types() and not rv2.get("example") \
                            and (not own or own.get("type") in GENERIC) \
                            and mv.get("type") != rv2.get("type"):
                        exact = _visual_ok(dict(rv2), rv2)
                        if exact:
                            own = exact
                            stats["exact"] = stats.get("exact", 0) + 1
                    plain = [{"type": "list", "items": re.split(r"(?<=[.!?])\s+", it["text"] or b["text"])[:5]}]
                    cp = _short(o.get("checkpoint"), 220)
                    cp_ans = sol["say"] if sol else _short(o.get("checkpoint_answer"), 260)
                    # pause-and-predict: once per question (its first part), only when there is an answer to
                    # reveal, and never when the question itself already gives the answer away
                    ask = bool(cp and cp_ans and ii == 1 and o.get("kind") != "info" and
                               P.setdefault("checks", 0) < CHECKS_PER_PAGE and
                               not (sol and sol["answer"].split("=", 1)[1].strip().split(" ")[0] in cp))
                    kind = o.get("kind", "item")
                    note = _short(o.get("takeaway") or (sol["answer"] if sol else ""), 110)
                    if der:
                        # the working, at most 4 typeset lines per scene, each with what was done
                        from derive import chunks
                        parts = chunks(der)
                        if cp and o.get("kind") != "info" and P.setdefault("checks", 0) < CHECKS_PER_PAGE:
                            add({"id": iid, "title": title, "idea_kind": kind,
                                 "visuals": fig + [{"type": "equation", "lines": der["lines"][:1], "wide": True}],
                                 "visual_type": "+".join(["figure"] * len(fig) + ["equation"]),
                                 "narration": lesson, "source": {"pages": [P["page"]]}})
                            add({"id": iid + "-Q", "title": "Your turn: pause and predict", "idea_kind": "checkpoint",
                                 "visual_type": "prompt_card", "visuals": [{"type": "prompt_card", "label": "Your turn",
                                                                             "text": cp}],
                                 "narration": f"Your turn. {cp} Pause the video and try it.", "hold": PAUSE_S,
                                 "source": {"pages": [P["page"]]}})
                            stats["checkpoints"] += 1
                            P["checks"] += 1
                            lead = ""
                        else:
                            lead = lesson + " "
                        for pi, (ls, say) in enumerate(parts, 1):
                            last = pi == len(parts)
                            add({"id": f"{iid}-W{pi}", "idea_kind": "working",
                                 "title": _short(f"{title}: working" + (f" ({pi}/{len(parts)})" if len(parts) > 1 else ""), 70),
                                 "visual_type": "equation",
                                 "visuals": [{"type": "equation", "lines": ls, "wide": True,
                                              "boxed": "last" if last else "none"}],
                                 "narration": (lead if pi == 1 else "") + say,
                                 "note": _short(der["answer"], 110) if last else "",
                                 "source": {"pages": [P["page"]]}})
                        add_terms(o, title, iid, P["page"], kind, ii == 1)
                    elif ask:
                        # 1 set-up (no answer yet) -> 2 your turn (silent hold) -> 3 the verified answer
                        units = [l[7:] for l in sol["setup"] if l.startswith("units: ")] if sol else []
                        setup = fig + ([{"type": "equation", "boxed": "first",
                                         "lines": [l for l in sol["setup"] if not l.startswith("units: ")]}] if sol else
                                       [own] if own else [])
                        add({"id": iid, "title": title, "idea_kind": kind, "visuals": setup or ([own] if own else plain),
                             "visual_type": "+".join(v["type"] for v in setup or ([own] if own else plain)),
                             "narration": lesson, "note": _short("Units: " + "; ".join(units), 110) if units else "",
                             "source": {"pages": [P["page"]]}})
                        add_terms(o, title, iid, P["page"], kind, ii == 1)
                        add({"id": iid + "-Q", "title": "Your turn: pause and predict", "idea_kind": "checkpoint",
                             "visual_type": "prompt_card", "visuals": [{"type": "prompt_card", "label": "Your turn",
                                                                         "text": cp}],
                             "narration": f"Your turn. {cp} Pause the video and try it.", "hold": PAUSE_S,
                             "note": "", "source": {"pages": [P["page"]]}})
                        done_vis = (fig + [{"type": "equation", "lines": sol["lines"], "boxed": "last"}] if sol else
                                    [{"type": "prompt_card", "label": "Answer", "text": cp_ans, "tone": "answer"}])
                        add({"id": iid + "-A", "title": _short(f"{title}: the answer", 70), "idea_kind": "answer",
                             "visual_type": "+".join(v["type"] for v in done_vis), "visuals": done_vis,
                             "narration": cp_ans, "note": note, "source": {"pages": [P["page"]]}})
                        stats["checkpoints"] += 1
                        P["checks"] += 1
                    else:
                        # the page's own picture (or the question box) AND the engine's drawing, side by side;
                        # before, a cropped question box hid the drawing the narration talks about
                        visuals = fig + ([{"type": "equation", "lines": sol["lines"], "boxed": "last"}] if sol else
                                         [own] if own else [])
                        visuals = visuals or plain
                        add({"id": iid, "title": title, "idea_kind": kind,
                             "visual_type": "+".join(v["type"] for v in visuals), "visuals": visuals,
                             "narration": " ".join(x for x in [lesson, sol["say"] if sol else ""] if x),
                             "note": note if o else "", "source": {"pages": [P["page"]]}})
                        add_terms(o, title, iid, P["page"], kind, ii == 1)
                    drawn = _visual_ok(out.get("visual"), rv) if isinstance(out, dict) else None
                    if drawn and sol:                          # the unknown's label shows the answer
                        u = str(out.get("unknown") or "")
                        drawn = {k: (f"{u} ≈ {sol['answer'].split('=', 1)[1].strip()}" if isinstance(val, str)
                                     and val.strip() == u else val) for k, val in drawn.items()}
                    if drawn and pics and sol:                 # solved: the same thing drawn to scale with the answer
                        stats["drawn"] += 1
                        add({"id": iid + "-D", "title": _short(f"{title} - drawn", 70), "idea_kind": "drawn",
                             "visual_type": drawn["type"], "visuals": [drawn],
                             "narration": (f"Here it is drawn to scale: {sol['answer']}." if sol else
                                           _short((out or {}).get("takeaway") or "Here it is redrawn.", 200)),
                             "source": {"pages": [P["page"]]}})
                    el = time.perf_counter() - t0
                    if ai:
                        log(f"[pages] {done}/{total} p{P['page']} {_short(title, 40)!r}: "
                            f"{'solved ' + sol['answer'] if sol else (out or {}).get('kind', 'no AI answer') if isinstance(out, dict) else 'no AI answer'}"
                            f" ({time.perf_counter() - a:.0f}s, ETA {el / done * (total - done):.0f}s)")
                sub_text = " ".join([b.get("head") or "", b["text"] or ""] + [it.get("text") or "" for it in b["parts"]])
                for x in ccna.subnet_scenes(sub_text, b["head"] or b["label"], bid, P["page"], ccna_seen):
                    add(x)                                     # CCNA: subnetting worked out in plain numbers
                    stats["ccna_subnet"] = stats.get("ccna_subnet", 0) + 1
                for ci, cb in enumerate(b.get("code") or [], 1):    # the block's code: run it or walk through it
                    done += 1
                    stats["code"] += 1
                    a = time.perf_counter()
                    ctx = f"{context}\n{P['page_text']}"
                    if cb["lang"] in ("ios", "ios_show"):        # CCNA: typed walkthrough / output explained
                        fn = ccna.cli_scenes if cb["lang"] == "ios" else ccna.show_scenes
                        sc = fn(cb["code"], b["head"] or b["label"], f"{bid}-K{ci:02d}", P["page"])
                        how = "cisco_cli" if cb["lang"] == "ios" else "cisco_show"
                        if not sc:
                            sc, how = code_scenes(cb, ctx, ai, b["head"] or b["label"], f"{bid}-K{ci:02d}",
                                                  P["page"])
                    else:
                        sc, how = code_scenes(cb, ctx, ai, b["head"] or b["label"], f"{bid}-K{ci:02d}", P["page"])
                    stats["code_" + how] = stats.get("code_" + how, 0) + 1
                    for x in sc:
                        add(x)
                    log(f"[pages] {done}/{total} p{P['page']} code ({cb['lang']}, {cb['code'].count(chr(10))} lines): "
                        f"{how} ({time.perf_counter() - a:.0f}s)")
            except Exception as ex:                      # one bad item never stops a long run
                import traceback
                log(f"[pages] p{P['page']} {b.get('label', '?')}: skipped after an error "
                    f"({type(ex).__name__}: {str(ex)[:80]}) at {traceback.extract_tb(ex.__traceback__)[-1].lineno}")
                stats["errors"] = stats.get("errors", 0) + 1
        log(f"[pages] page {P['page']} done in {time.perf_counter() - tp0:.0f}s")
    log(f"[pages] {stats['items']} items, {stats['solved']} solved by sympy ({stats['retried']} re-asked, "
        f"{stats['unsolved']} unsolved), {stats['pictures']} pictures, {stats['drawn']} redrawn, "
        f"{stats['code']} code listings ({stats.get('code_ran', 0)} really run), "
        f"{stats.get('derived', 0)} worked step by step, {stats.get('exact', 0)} exact engine drawings, "
        f"{stats['checkpoints']} pause-and-predict checkpoints, {stats['terms']} key terms, "
        f"CCNA: {stats.get('code_cisco_cli', 0)} CLI, {stats.get('code_cisco_show', 0)} show outputs, "
        f"{stats.get('ccna_subnet', 0)} subnetting, {stats.get('ccna_topology', 0)} networks, "
        f"{time.perf_counter() - t0:.0f}s")
    return {"title": doc_title, "subject": _short(first_text, 40) or "Lesson", "source_pdf": pdf.name,
            "scenes": scenes, "all_units": [], "page_stats": stats}
