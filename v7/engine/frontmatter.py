"""
StudyMate - skip the parts of a book that are not the material.

    from frontmatter import content_pages
    keep, skipped = content_pages("book.pdf")          # skipped: {page_index: reason}

Skipped:
  * at the START of the PDF (before the material begins): title / half-title pages, blank
    pages, copyright / ISBN pages, dedication, table of contents, list of figures / tables,
    preface, foreword ("forward" too), acknowledgments, about the author, "to the student",
    "how to use this book", and an introduction that comes BEFORE chapter 1
  * ANYWHERE: contents-like pages - chapter outlines, "in this chapter", agenda / outline
    slides, "contents" pages - when the page is mostly a list of entries, not teaching text

Kept: everything else. A preface's later pages are only skipped when the material's start
("Chapter 1", "Unit 1", "1.1 Something", "Part I") is found after them, so lecture notes
that begin straight away lose nothing. A page is never skipped for one keyword in its body:
the keyword has to be the page's heading (one of its first lines).

python frontmatter.py book.pdf      -> prints what would be skipped and why
"""
import re
import sys
from pathlib import Path

FRONT_HEAD = re.compile(
    r"(?i)^\s*(?:preface(?: to the .{1,30} edition)?|forewor(?:d|ds)|forward|prologue|"
    r"acknowledge?ments?|dedication|about the authors?|about this book|"
    r"to the (?:student|instructor|reader|teacher)s?|note to (?:the )?(?:student|instructor|reader)s?|"
    r"how to use this (?:book|text|guide)|using this (?:book|text)|features of this (?:book|text)|"
    r"list of (?:figures|tables|illustrations|abbreviations|symbols)|abbreviations|"
    r"(?:brief |detailed )?(?:table of )?contents(?: at a glance)?|contents in brief|"
    r"praise for .{0,60}|also by .{0,60}|other books by .{0,60}|copyleft.{0,30}|copyright.{0,30}|"
    r"(?:draft |licen[cs]e |legal )?notice|licen[cs]e|"
    r"introduction|intro)\s*[:.]?\s*$")
INTRO_HEAD = re.compile(r"(?i)^\s*(introduction|intro)\s*[:.]?\s*$")
OUTLINE_HEAD = re.compile(
    r"(?i)^\s*(?:chapter|unit|lesson|module|course|lecture|section)?\s*(?:\d+\s*)?[:\-]?\s*"
    r"(?:outline|agenda|contents|topics(?: covered)?|road ?map|what'?s (?:in|inside)|"
    r"in this (?:chapter|unit|lesson|module|lecture)|chapter (?:outline|contents|at a glance)|"
    r"(?:table of )?contents)\s*[:.]?\s*$")
LEGAL = re.compile(r"(?i)(copyright|©|all rights reserved|\bisbn\b|library of congress|cataloging|"
                   r"printed in|published by|first published|no part of this (?:book|publication)|"
                   r"permissions?\b.*\b(?:department|request)|trademarks?|edition\s*$|\bimprint\b|"
                   r"intentionally left blank)")
START = re.compile(
    r"(?i)^\s*(?:(?:chapter|unit|part|lesson|module|lecture|week|topic|section)\s+"
    r"(?:1|one|i|01)\b|1\s*[.:]\s*\S|1\.1\b|1\s+[A-Z][a-z]{2,})")
LEADER = re.compile(r"(?:\.\s?){3,}|…|_{3,}")
NUMBERED = re.compile(r"(?i)^\s*(?:(?:chapter|unit|part|lesson|module|appendix|section)\s+\w+|"
                      r"\d{1,2}(?:\.\d{1,2}){1,3}|[A-Z]\.\d{1,2})\b")
PAGE_END = re.compile(r"(?i)\s(?:\d{1,4}|\d{1,3}\s?[-–]\s?\d{1,4}|[ivxlc]{1,7})\s*$")
MATHY = re.compile(r"[=+×÷^<>±√%$?]|\b(find|calculate|solve|show|explain)\b", re.I)


def _entry(s):
    """A line of a contents / outline list: '3.2 Newton's laws ..... 45', 'Chapter 4 Waves 88'."""
    s = s.strip()
    if LEADER.search(s):                               # "3.1.2 Close packing . . . . . 45" (or the number wrapped)
        core = LEADER.split(s)[0].strip()
        return bool(re.search(r"[A-Za-z]{3,}", core)) and len(core) <= 110 and not MATHY.search(core)
    if len(s) > 110 or MATHY.search(s):
        return False
    if not re.search(r"[A-Za-z]{3,}", s):
        return False                                  # a row of numbers (a figure, a table) is not an entry
    if NUMBERED.match(s) and (PAGE_END.search(s) or (len(s.split()) <= 10 and not s.endswith("."))):
        return True
    return bool(PAGE_END.search(s) and len(s.split()) <= 8 and not s.endswith("."))


ROMAN = re.compile(r"(?i)^[ivxlc]{1,7}$")


def _page_lines(page):
    try:
        from extract import _lines
        return _lines(page.get_textpage())
    except Exception:
        tp = page.get_textpage()
        txt = tp.get_text_range(0, tp.count_chars())
        return [{"s": re.sub(r"\s+", " ", s).strip(), "h": 0} for s in txt.split("\r\n") if s.strip()]


def _labels(pdf):
    """PDF page labels ('i', 'ii', ..., '1', '2') if the PDF has them (needs pypdf), else None."""
    try:
        from pypdf import PdfReader
        r = PdfReader(str(pdf))
        labs = list(r.page_labels)
        return labs if any(ROMAN.match(x or "") for x in labs[:40]) else None
    except Exception:
        return None


def _heads(lines, n=4):
    """The page's first few lines, page numbers and running headers stripped."""
    out = []
    for u in lines:
        s = u["s"].strip()
        if not s or re.fullmatch(r"[\divxlc]{1,6}", s, re.I):
            continue
        out.append(s)
        if len(out) >= n:
            break
    return out


def classify(lines, index, n_pages):
    """-> (kind, reason). kind: 'front' (front matter), 'list' (contents/outline), 'start'
    (the material begins here), 'blank', or 'text'."""
    words = sum(len(u["s"].split()) for u in lines)
    if words <= 3:
        return "blank", "blank page"
    heads = _heads(lines)
    entries = sum(1 for u in lines if _entry(u["s"]))
    listy = len(lines) >= 5 and entries >= 4 and entries >= 0.65 * len(lines)
    prose = sum(1 for u in lines if len(u["s"].split()) >= 9 and not _entry(u["s"]))
    legal = sum(1 for u in lines if LEGAL.search(u["s"]))
    short = sum(1 for u in lines[1:] if len(u["s"].split()) <= 8)
    if any(OUTLINE_HEAD.match(h) for h in heads[:3]) and (listy or entries >= 3 or
                                                         (short >= 3 and short >= 0.7 * (len(lines) - 1))) \
            and prose <= 6:
        return "list", f"outline / contents page ('{heads[0][:40]}')"
    if listy and prose <= 4:
        return "list", f"contents-like page ({entries} of {len(lines)} lines are entries)"
    shorts = sum(1 for u in lines if len(u["s"].split()) <= 9)
    if entries >= 5 and entries >= 0.25 * len(lines) and prose <= max(2, 0.12 * len(lines)) and shorts >= 0.8 * len(lines):
        return "list", f"chapter outline ({entries} entries with page numbers, no running text)"
    if legal >= 2 and words < 450 and prose <= 6:
        return "front", "copyright / publication page"
    h = next((h for h in heads[:3] if FRONT_HEAD.match(h)), None)
    if h:
        return ("intro" if INTRO_HEAD.match(h) else "front"), f"'{h[:40]}'"
    if any(START.match(x) for x in heads[:3]):
        return "start", f"material starts ('{next(x for x in heads[:3] if START.match(x))[:40]}')"
    if index <= 2 and words < 45 and prose <= 1:
        return "front", "title page"
    return "text", ""


def _bookmarks(doc):
    """Top-level bookmarks [(title, page, has_children)] (the book's own chapter list), or []."""
    try:
        items = []
        for b in doc.get_toc(max_depth=3):
            d = b.get_dest()
            items.append((b.level, (b.get_title() or "").strip(), d.get_index() if d else None))
    except Exception:
        return []
    items = [x for x in items if x[2] is not None]
    if not items:
        return []
    top = min(l for l, _, _ in items)
    tops = [x for x in items if x[0] == top]
    if len(tops) == 1 and len(items) > 1:                # one root (the book's title): use its children
        top += 1
        tops = [x for x in items if x[0] == top]
    out = []
    for k, (l, t, p) in enumerate(items):
        if l != top:
            continue
        nxt = next((x for x in items[k + 1:] if x[0] <= top), None)
        kids = any(x[0] > top for x in items[k + 1:items.index(nxt) if nxt else len(items)])
        out.append((t, p, kids))
    return out


def _front_title(t, kids):
    return bool((INTRO_HEAD.match(t) and not kids) or (FRONT_HEAD.match(t) and not INTRO_HEAD.match(t)))


def _bookmark_start(marks, kinds):
    """Page where the material begins according to the PDF's bookmarks, or None."""
    seen = set()
    for t, p, kids in marks:
        key = t.lower()
        dup = key in seen
        seen.add(key)
        if p is None or p < 1 or dup:
            continue
        if _front_title(t, kids):                       # preface, contents, a short introduction ...
            continue
        if kinds.get(p, ("text",))[0] in ("front", "list", "blank"):
            continue
        return p
    return None


def _header_start(doc, kinds, window):
    """First page whose running header says 'Chapter 1 <title>'; steps back to the chapter's
    opening page when the page before starts with that title."""
    rx = re.compile(r"(?i)\b(?:chapter|unit|part|lesson|module)\s+(?:1|one|i)\b\s*[:.\-]?\s*([A-Za-z][^0-9]{2,60})?")
    for i in range(window):
        if kinds[i][0] != "text":
            continue
        lines = _page_lines(doc[i])
        band = [u["s"] for u in lines[:2] + lines[-2:]]
        for s in band:
            m = rx.search(s)
            if m and len(s.split()) <= 10:
                title = (m.group(1) or "").strip().lower()
                for back in (1, 2):
                    j = i - back
                    if j >= 0 and kinds[j][0] == "text" and title:
                        hd = _heads(_page_lines(doc[j]), 2)
                        if hd and hd[0].strip().lower() == title:
                            return j
                return i
    return None


def _has_pictures(page):
    try:
        return any(True for _ in page.get_objects(filter=(3, 4), max_depth=2))     # image / shading objects
    except Exception:
        return False


def content_pages(pdf, pages=None, log=None):
    """-> (kept page indexes, {skipped index: reason}). pages: the indexes to consider (None = all)."""
    import pypdfium2 as pdfium
    doc = pdfium.PdfDocument(str(pdf))
    n = len(doc)
    want = sorted(i for i in (pages if pages is not None else range(n)) if 0 <= i < n)
    labels = _labels(pdf)
    try:
        w0, h0 = doc[0].get_size()
        slides = w0 > h0 * 1.15
    except Exception:
        slides = False
    window = min(n, max(25, n // 6))                      # front matter lives in the first pages
    kinds = {}
    for i in sorted(set(want) | set(range(window))):
        try:
            k = classify(_page_lines(doc[i]), i, n)
            if k[0] == "blank" and _has_pictures(doc[i]):
                k = ("cover", "cover picture") if i <= 2 and not slides else ("text", "")   # else: a picture is material
            if k[0] == "front" and k[1] == "title page" and slides and i > 0:
                k = ("text", "")                           # a slide with few words is not a title page
            kinds[i] = k
        except Exception:
            kinds[i] = ("text", "")

    skip = {}
    # --- where the material starts: page labels (roman -> arabic 1), bookmarks, then headings
    start, how = None, ""
    if labels:
        for i, lab in enumerate(labels[:window]):
            if (lab or "").strip() == "1" and any(ROMAN.match(x or "") for x in labels[:i]):
                start, how = i, "page numbering starts at 1"
                break
    marks = _bookmarks(doc)
    if start is None:
        start = _bookmark_start(marks, kinds)
        how = "first chapter in the bookmarks" if start is not None else ""
        if start is not None and start >= window:
            start = None
    if start is None:
        hs = _header_start(doc, kinds, window)
        st = next((i for i in range(window) if kinds[i][0] == "start"), None)
        cands = [x for x in (hs, st) if x is not None]
        if cands:
            start, how = min(cands), "chapter 1 heading"
    doc.close()

    if start is not None and how == "page numbering starts at 1":
        for i in range(start):                             # roman-numbered pages are front matter by definition
            skip[i] = kinds.get(i, ("", ""))[1] or "front matter"
    elif start is not None and how.startswith("first chapter"):
        for i in range(start):                             # inside a front bookmark (Preface...) or front-like
            cover = [(t, p, k) for t, p, k in marks if p is not None and p <= i]
            in_front = bool(cover) and _front_title(cover[-1][0], cover[-1][2])
            if in_front or kinds.get(i, ("text",))[0] in ("front", "list", "blank", "intro", "cover"):
                skip[i] = kinds.get(i, ("", ""))[1] or f"front matter ({cover[-1][0][:30]})"
    else:
        seen_front, cont = False, []
        for i in range(start if start is not None else window):
            k, why = kinds[i]
            roman = bool(labels and ROMAN.match(labels[i] or ""))
            if k in ("front", "list", "blank", "cover") or (k == "intro" and (start is not None or seen_front or roman)):
                skip[i] = why if not roman else f"{why or 'front matter'} (page {labels[i]})"
                seen_front = True
                if start is not None or roman:
                    skip.update({c: "continues the front matter" for c in cont})
                cont = []
            elif k == "intro":
                break                                      # notes that begin with an introduction: keep
            elif roman:
                skip[i] = f"front matter (page {labels[i]})"
                seen_front = True
            elif seen_front and start is not None:
                cont.append(i)                             # e.g. page 2 of the preface
            else:
                break                                      # the material: stop looking
        if start is not None:
            skip.update({c: "continues the front matter" for c in cont})
    # --- contents-like pages anywhere (chapter outlines, agenda slides)
    for i in want:
        if kinds.get(i, ("", ""))[0] == "list":
            skip.setdefault(i, kinds[i][1])
    kept = [i for i in want if i not in skip]
    if not kept:                                           # never throw the whole PDF away
        return want, {}
    skipped = {i: skip[i] for i in want if i in skip}
    if log and skipped:
        log(f"[front] {Path(pdf).name}: skipping {len(skipped)} page(s) that are not the material"
            + (f" (start p{start + 1}: {how})" if start is not None else "") + ": " +
            "; ".join(f"p{i + 1} {r}" for i, r in list(skipped.items())[:12]) +
            (" ..." if len(skipped) > 12 else ""))
    return kept, skipped


if __name__ == "__main__":
    for p in sys.argv[1:]:
        k, s = content_pages(p, log=print)
        print(f"{p}: keep {len(k)} pages, skip {len(s)}")
        for i, r in s.items():
            print(f"  p{i + 1}: {r}")
