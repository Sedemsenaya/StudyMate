"""
StudyMate - read coding problems (and their code) out of a PDF.

    problems = extract_problems("uploads/DSA_20_Patterns_Python.pdf")
    -> [{"id": "p01_two_sum", "title", "pattern", "lc", "level", "statement", "example",
         "idea": [...], "code": "...python...", "time", "space", "tip", "page"}]

Code keeps its indentation: lines are rebuilt from each character's position (pypdfium2),
because plain PDF text loses leading spaces. Works for "LeetCode pattern" handouts like
DSA_20_Patterns_Python.pdf (PROBLEM NN / Pattern: ... · LeetCode N · Level / The idea /
Code: Python / Time: ... Space: ... / Interview tip: ...) and falls back to "any Python
function in the PDF" for other documents.
"""
import re
from pathlib import Path


def page_lines(page):
    """[(x0, y, text, char_w)] for one page in reading order. The text is pdfium's own line;
    x0 (the first visible character) is what lets us rebuild code indentation."""
    tp = page.get_textpage()
    n = tp.count_chars()
    out, cur, first_box, widths = [], "", None, []
    for i in range(n):
        ch = tp.get_text_range(i, 1)
        if ch == "\n" or ch == "\r":
            if ch == "\n":
                if cur.strip():
                    cw = sorted(widths)[len(widths) // 2] if widths else 5.0
                    out.append((first_box[0], (first_box[1] + first_box[3]) / 2, cur.rstrip(), cw))
                cur, first_box, widths = "", None, []
            continue
        cur += ch
        if ch.strip():
            box = tp.get_charbox(i)
            if first_box is None:
                first_box = box
            if box[2] > box[0]:
                widths.append(box[2] - box[0])
    if cur.strip() and first_box:
        cw = sorted(widths)[len(widths) // 2] if widths else 5.0
        out.append((first_box[0], (first_box[1] + first_box[3]) / 2, cur.rstrip(), cw))
    return out


def rebuild_code(lines, unit=4):
    """Indentation from x positions: each distinct indent position is one level (4 spaces)."""
    lines = [l for l in lines if l[2].strip()]
    if not lines:
        return ""
    cw = sorted(l[3] for l in lines)[len(lines) // 2] or 5.0
    levels = []
    for x in sorted(l[0] for l in lines):
        if not levels or x - levels[-1][-1] > cw * 0.9:
            levels.append([x])
        else:
            levels[-1].append(x)
    starts = [lv[0] for lv in levels]
    line_gap = sorted(lines[i][1] - lines[i + 1][1] for i in range(len(lines) - 1)
                      if lines[i][1] > lines[i + 1][1]) or [cw * 2]
    normal_gap = line_gap[len(line_gap) // 3]
    out, prev_y = [], None
    for x0, y, s, _ in lines:
        if prev_y is not None and prev_y - y > normal_gap * 1.6:          # a visible blank line
            out.append("")
        lvl = max(i for i, st in enumerate(starts) if x0 >= st - cw * 0.45)
        out.append(" " * (unit * lvl) + s.strip())
        prev_y = y
    return "\n".join(out)


def slug(s):
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")[:50]


FOOTER = re.compile(r"^\s*\d*\s*LeetCode Patterns\s*·.*\d+\s*$|^\s*20 LeetCode Patterns")


def extract_problems(pdf_path, pages=None):
    import pypdfium2 as pdfium
    pdf = pdfium.PdfDocument(str(pdf_path))
    all_lines = []
    for pi in range(len(pdf)):
        if pages and (pi + 1) not in pages:
            continue
        for x0, y, s, cw in page_lines(pdf[pi]):
            if FOOTER.match(s):
                continue
            all_lines.append((x0, y, s, cw, pi + 1))
    problems = []
    starts = [i for i, l in enumerate(all_lines) if re.match(r"^\s*PROBLEM\s+\d+", l[2])]
    for k, st in enumerate(starts):
        block = all_lines[st: starts[k + 1] if k + 1 < len(starts) else len(all_lines)]
        texts = [b[2].strip() for b in block]
        num = int(re.search(r"\d+", texts[0]).group(0))
        title = texts[1] if len(texts) > 1 else f"Problem {num}"
        p = {"num": num, "title": title, "page": block[0][4], "idea": []}
        for t in texts:
            m = re.match(r"^Pattern:\s*(.+?)\s*·\s*LeetCode\s*(\d+)\s*·\s*(\w+)", t)
            if m:
                p.update(pattern=m.group(1), lc=int(m.group(2)), level=m.group(3))
                break
        # sections
        def section(start_rx, end_rx):
            out, on = [], False
            for b in block:
                s = b[2].strip()
                if not on and re.match(start_rx, s):
                    on = True
                    continue
                if on and re.match(end_rx, s):
                    break
                if on:
                    out.append(b)
            return out
        stmt = section(r"^Pattern:", r"^Example\b")
        p["statement"] = " ".join(b[2].strip() for b in stmt)
        ex = section(r"^Example\b", r"^The idea\b")
        p["example"] = " ".join(b[2].strip() for b in ex[:1])
        idea = section(r"^The idea\b", r"^Code:")
        cur = None
        for b in idea:
            s = b[2].strip()
            m = re.match(r"^\d+\.\s*(.+)$", s)
            if m:
                cur = m.group(1)
                p["idea"].append(cur)
            elif p["idea"]:
                p["idea"][-1] += " " + s
        code = section(r"^Code:", r"^Step-by-step")
        p["code"] = rebuild_code([(b[0], b[1], b[2], b[3]) for b in code]) + "\n"
        for t in texts:
            m = re.match(r"^Time:\s*(.+?)\s+Space:\s*(.+)$", t)
            if m:
                p["time"], p["space"] = m.group(1).strip(), re.sub(r"\s*\(.*$", "", m.group(2)).strip()
            m = re.match(r"^Interview tip:\s*(.+)$", t)
            if m:
                tip_i = texts.index(t)
                tip = m.group(1)
                for more in texts[tip_i + 1: tip_i + 3]:
                    if more and not re.match(r"^(PROBLEM|Time:)", more):
                        tip += " " + more
                p["tip"] = tip.strip()
        p["id"] = f"p{num:02d}_{slug(title)}"
        problems.append(p)
    if not problems:
        problems = generic_functions(all_lines, pdf_path)
    return problems


def generic_functions(all_lines, pdf_path):
    """Any document: each top-level Python `def` block becomes a problem (call made up from its params)."""
    out, cur = [], None
    for x0, y, s, cw, pg in all_lines:
        if re.match(r"^\s*def\s+\w+\s*\(", s):
            cur = {"lines": [(x0, y, s, cw)], "page": pg}
            out.append(cur)
        elif cur is not None:
            if s.strip() and x0 > cur["lines"][0][0] + cw * 1.5:
                cur["lines"].append((x0, y, s, cw))
            else:
                cur = None
    probs = []
    for i, c in enumerate(out, start=1):
        code = rebuild_code(c["lines"]) + "\n"
        name = re.match(r"\s*def\s+(\w+)", code).group(1)
        probs.append({"num": i, "id": f"f{i:02d}_{slug(name)}", "title": name.replace("_", " ").title(),
                      "code": code, "idea": [], "page": c["page"], "pattern": Path(pdf_path).stem})
    return probs


if __name__ == "__main__":
    import json
    import sys
    ps = extract_problems(sys.argv[1])
    for p in ps:
        print(p["id"], p.get("lc"), p.get("pattern"), "| ideas:", len(p["idea"]), "| tip:", (p.get("tip") or "")[:40])
    if len(sys.argv) > 2:
        print(next(p for p in ps if p["id"].startswith(sys.argv[2]))["code"])
