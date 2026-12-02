"""
LeetCode -> math lessons (StudyMate). For personal study.

    python engine/leetcode.py --parquet LeetCode_train.parquet --parquet LeetCode_test.parquet
                              [--list neetcode150 | --all] [--only two-sum,climbing-stairs] [--out DIR]
    python engine/run.py DIR --tts kokoro --ai off          (make the videos)

For every problem it writes  NNN_slug.lesson.json  (a ready lesson for the video engine) and
NNN_slug.md  (the same lesson as a text "math sheet"). Each lesson is about the MATH, not the code:

    1 the problem            4 your turn (pause and predict)     7 how fast, in numbers (n = 10, 1,000, 100,000)
    2 the math (condition,   5 the example worked out step by    8 the takeaway for the pattern
      key idea)                step with the real values
    3 the example            6 check the answer + why it's correct

The numbers come from really running the dataset's correct solution on the problem's own example
(the code is never shown); the math notes for the NeetCode 150 are in lc_notes.py.
"""
import argparse
import json
import math
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "tracers"))

import lc_math  # noqa: E402
from lc_notes import NOTES, SUBSTITUTE, TAKEAWAY  # noqa: E402
from neetcode150 import NEETCODE150  # noqa: E402

POINTERS = re.compile(r"^(i|j|k|l|r|lo|hi|low|high|left|right|mid|m|start|end|p|q|slow|fast|idx|index|x|y)$")


# ====================================================================== reading the dataset

def load(parquets):
    import pyarrow.parquet as pq
    rows = {}
    for p in parquets:
        for r in pq.read_table(p).to_pylist():
            rows.setdefault(r["task_id"], r)
    return rows


def statement(desc):
    text = re.split(r"\n\s*Example 1:", desc)[0]
    return re.sub(r"\s+\n", "\n", text).strip()


def examples(desc):
    desc = desc.replace("\r", "")
    out = []
    for m in re.finditer(r"Example \d+:\s*(.*?)(?=\n\s*Example \d+:|\n\s*Constraints:|\Z)", desc, re.S):
        block = m.group(1)
        i = re.search(r"Input:\s*(.+?)\s*\n\s*Output:", block, re.S)
        o = re.search(r"Output:\s*(.+?)\s*(?:\n\s*Explanation:|\n\s*\n|\Z)", block, re.S)
        e = re.search(r"Explanation:\s*(.+)", block, re.S)
        if i and o:
            out.append({"input": " ".join(i.group(1).split()), "output": " ".join(o.group(1).split()).split(" (")[0],
                        "why": " ".join(e.group(1).split())[:400] if e else ""})
    return out


def _norm(s):
    s = re.sub(r"\s+", "", s).replace("null", "None").replace("true", "True").replace("false", "False")
    return re.sub(r"(?:list_node|tree_node)\((\[.*?\])\)", r"\1", s)


def call_for(row, ex):
    """(call string, expected value text) for the example: the dataset's own test line when one matches."""
    tests = re.findall(r"assert candidate\((.*)\) == (.*)", row["test"])
    want = _norm(ex["input"])
    for args, exp in tests:
        if _norm(args) == want:
            return f"{row['entry_point']}({args})", exp.strip()
    args = ex["input"].replace("null", "None").replace("true", "True").replace("false", "False")
    for name, kind in re.findall(r"(\w+): Optional\[(ListNode|TreeNode)\]", row["starter_code"]):
        helper = "list_node" if kind == "ListNode" else "tree_node"
        args = re.sub(rf"\b{name}\s*=\s*(\[[^\]]*\])", rf"{name} = {helper}(\1)", args)
    return f"{row['entry_point']}({args})", None


# ====================================================================== running the solution

def _dec(v, heap, seen=None):
    """The tracer's encoded value -> a plain Python value (lists, dicts, linked lists as {'ll': [...]})."""
    if isinstance(v, dict) and "$t" in v:
        t = v["$t"]
        if t in ("list", "tuple", "deque"):
            return [_dec(x, heap, seen) for x in v["v"]]
        if t == "set":
            return {"set": [_dec(x, heap, seen) for x in v["v"]]}
        if t == "map":
            return {"map": [[_dec(k, heap, seen), _dec(x, heap, seen)] for k, x in zip(v["k"], v["v"])]}
        if t == "ref":
            node = heap.get(v["id"]) or {}
            cls = node.get("cls")
            if cls == "ListNode":
                vals, cur, guard = [], v, 0
                while isinstance(cur, dict) and cur.get("$t") == "ref" and guard < 40:
                    n = heap.get(cur["id"]) or {}
                    vals.append(n.get("val"))
                    cur = n.get("next")
                    guard += 1
                return {"ll": vals, "loop": guard >= 40}
            if cls == "TreeNode":
                order, q, guard = [], [v], 0
                while q and guard < 63:
                    cur = q.pop(0)
                    guard += 1
                    if isinstance(cur, dict) and cur.get("$t") == "ref":
                        n = heap.get(cur["id"]) or {}
                        order.append(n.get("val"))
                        q += [n.get("left"), n.get("right")]
                    else:
                        order.append(None)
                while order and order[-1] is None:
                    order.pop()
                return {"tree": order}
            return {"obj": cls or "object"}
        return None
    return v


def show(v, n=48):
    """A value as short readable text: [2, 7, 11], {2: 0}, 1 → 2 → 3."""
    if isinstance(v, dict):
        if "ll" in v:
            s = " → ".join(str(x) for x in v["ll"]) or "empty"
        elif "tree" in v:
            s = "tree " + str(v["tree"]).replace("None", "null")
        elif "map" in v:
            s = "{" + ", ".join(f"{show(k, 12)}: {show(x, 12)}" for k, x in v["map"]) + "}"
        elif "set" in v:
            s = "{" + ", ".join(show(x, 12) for x in v["set"]) + "}"
        else:
            s = v.get("obj", "?")
    elif isinstance(v, list):
        s = "[" + ", ".join(show(x, 14) for x in v) + "]"
    elif isinstance(v, str):
        s = f'"{v}"'
    elif isinstance(v, float) and v in (math.inf, -math.inf):
        s = "∞" if v > 0 else "−∞"
    else:
        s = str(v)
    return s if len(s) <= n else s[:n - 1] + "…"


RUNNER = r"""
import json, sys
src, call = json.loads(sys.stdin.read())
g = {"__name__": "__lc__"}
exec(src, g)
head = call[:call.index("(", call.index(").") + 2)]
inner = call[len(head) + 1:-1]
a, k = eval("(lambda *a, **k: (a, k))(" + inner + ")", g)
res = eval(head, g)(*a, **k)
def plain(v, d=0):
    n = type(v).__name__
    if n == "ListNode":
        out = []
        while v is not None and len(out) < 200:
            out.append(v.val); v = v.next
        return out
    if n == "TreeNode":
        out, q = [], [v]
        while q and len(out) < 300:
            x = q.pop(0)
            if x is None:
                out.append(None)
            else:
                out.append(x.val); q += [x.left, x.right]
        while out and out[-1] is None:
            out.pop()
        return out
    if isinstance(v, (list, tuple)):
        return [plain(x, d + 1) for x in v]
    if isinstance(v, (set, frozenset)):
        return sorted(plain(x) for x in v)
    if isinstance(v, dict):
        return {str(x): plain(y) for x, y in v.items()}
    if isinstance(v, (int, float, str, bool)) or v is None:
        return v
    return str(v)
if res is None and (a or k):
    first = a[0] if a else next(iter(k.values()))
    if isinstance(first, list) or type(first).__name__ in ("ListNode", "TreeNode"):
        res = first          # solved in place: the answer is the changed input
print(json.dumps(plain(res)))
"""


def direct_result(row, call):
    """The solution's real answer on the example (run plainly, no tracing), or None."""
    import subprocess
    try:
        p = subprocess.run([sys.executable, "-c", RUNNER], input=json.dumps(
            [row["prompt"] + "\n" + row["completion"], call]), capture_output=True, text=True, timeout=30)
        return json.loads(p.stdout.strip().splitlines()[-1]) if p.returncode == 0 and p.stdout.strip() else None
    except Exception:
        return None


def same(a, b):
    """Answers equal, allowing 0.25 = 0.25000 and groups/lists whose order doesn't matter."""
    def canon(v):
        if isinstance(v, float):
            return round(v, 5)
        if isinstance(v, list):
            return [canon(x) for x in v]
        return v
    if canon(a) == canon(b):
        return True
    try:
        if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
            key = lambda v: json.dumps(sorted(v, key=str) if isinstance(v, list) else v, sort_keys=True)
            return sorted(map(key, a)) == sorted(map(key, b))
    except Exception:
        pass
    return False


def parse_output(text):
    t = text.replace("null", "None").replace("true", "True").replace("false", "False")
    try:
        import ast
        return ast.literal_eval(t)
    except Exception:
        return text.strip('"')


def run_example(row, call):
    """Run the dataset's solution on one example -> (events, result) or (None, error text)."""
    from py_trace import trace_python
    code = row["prompt"] + "\n" + row["completion"]
    first = len(row["prompt"].split("\n")) + 1               # the solution's first line
    try:
        tr = trace_python(code, call, timeout=30, max_steps=6000)
    except Exception as ex:
        return None, f"{type(ex).__name__}: {str(ex)[:120]}"
    if tr.get("error"):
        return None, str(tr["error"])[:160]
    events, last = [], {}
    for s in tr["steps"]:
        if s["line"] < first:
            continue
        heap = s.get("heap") or {}
        vars_ = {k: _dec(v, heap) for k, v in (s.get("vars") or {}).items() if k != "self"}
        key = (s.get("fn"), s.get("depth"))
        before = last.get(key, {})
        changed = [k for k, v in vars_.items() if before.get(k, "<none>") != v]
        last[key] = vars_
        if s["event"] == "return":
            events.append({"fn": s.get("fn"), "depth": s.get("depth"), "vars": vars_, "changed": [],
                           "ret": _dec(s.get("ret"), heap)})
        elif changed and s["event"] == "line":
            events.append({"fn": s.get("fn"), "depth": s.get("depth"), "vars": vars_, "changed": changed})
    heap = (tr["steps"][-1].get("heap") if tr["steps"] else {}) or {}
    return events, _dec(tr.get("result"), heap)


def _kind(v):
    if isinstance(v, dict):
        return "ll" if "ll" in v else "tree" if "tree" in v else None
    if isinstance(v, list):
        return "grid" if v and all(isinstance(x, list) for x in v) else "array"
    if isinstance(v, str) and 1 < len(v) <= 40:
        return "string"
    return None


def pick_structure(events, params):
    """Which variable to draw: the main input (array, string, grid, list, tree), else the biggest list."""
    for name in params:
        for e in events:
            if name in e["vars"] and _kind(e["vars"][name]):
                return name
    best, size = None, 0
    for e in events:
        for k, v in e["vars"].items():
            if _kind(v) in ("array", "grid") and len(v) > size and len(v) <= 40:
                best, size = k, len(v)
    return best


def frames_from(events, params, most=10):
    """At most `most` frames, evenly spread, always the first and the last."""
    if not events:
        return [], None
    struct = pick_structure(events, params)
    keep = [e for e in events if e.get("changed") or "ret" in e]
    if len(keep) > most:
        step = (len(keep) - 1) / (most - 1)
        keep = [keep[round(i * step)] for i in range(most)]
    frames = []
    for e in keep:
        sv = e["vars"].get(struct) if struct else None
        size = len(sv) if isinstance(sv, (list, str)) else 0
        ptrs = {k: v for k, v in e["vars"].items() if POINTERS.match(k) and isinstance(v, int)
                and not isinstance(v, bool) and 0 <= v < max(size, 1) and size}
        shown = {k: show(v) for k, v in e["vars"].items() if k != struct and k not in params or k in e["changed"]}
        shown = {k: v for k, v in shown.items() if k != struct}
        frames.append({"struct": sv, "kind": _kind(sv) if sv is not None else None, "pointers": ptrs,
                       "vars": dict(list(shown.items())[:7]), "changed": [c for c in e["changed"] if c != struct],
                       "ret": show(e["ret"]) if "ret" in e and e.get("depth", 1) <= 1 else None,
                       "depth": e.get("depth", 1)})
    return frames, struct


# ====================================================================== cost in numbers

def cost_numbers(cost):
    m = re.search(r"O\(([^)]*)\)", cost)
    if not m:
        return []
    expr = m.group(1)
    py = (expr.replace("²", "**2").replace("³", "**3").replace("ⁿ", "**n").replace("×", "*").replace("·", "*")
          .replace("√n", "sqrt(n)").replace("log₂", "lg").replace("log", "lg").replace("!", ""))
    py = re.sub(r"\b(m|k|N|V|E|L|amount|total|max|min|h|q|cells|rows|cols|coins|words)\b", "n", py)
    py = re.sub(r"(\d|\))\s*(n|lg|sqrt)", r"\1*\2", py)
    py = re.sub(r"\bn\s+(lg|n)", r"n*\1", py)
    py = py.replace("lg n", "lg(n)").replace("lgn", "lg(n)")
    if "n!" in expr or "!" in expr:
        return [f"{expr}: for n = 10 that is {math.factorial(10):,} steps; it grows too fast for big n"]
    out = []
    for n in (10, 1000, 100000):
        try:
            val = eval(py, {"__builtins__": {}}, {"n": n, "lg": lambda x: max(1, math.log2(x)), "sqrt": math.sqrt})
        except Exception:
            return []
        if val > 1e15:
            out.append(f"n = {n:,}: too many steps to ever finish")
            break
        out.append(f"n = {n:,}: about {int(round(val)):,} steps")
    return [f"O({expr}) in numbers:"] + out if out else []


# ====================================================================== one lesson

def lesson(row, category, number, slug):
    note = NOTES.get(slug) or NOTES.get(row["task_id"])
    exs = examples(row["problem_description"])
    title = f"{row['question_id']}. " + row["task_id"].replace("-", " ").title()
    params = re.findall(r"(\w+)\s*:", re.sub(r"self\s*,?", "", row["starter_code"].split("def ", 1)[-1].split(")")[0]))
    scenes, sheet = [], [f"# {title}", f"*{row['difficulty']} · {category} · {', '.join(row['tags'])}*", ""]
    sid = f"LC{number:03d}"

    def add(sc):
        sc.setdefault("units", [])
        sc.setdefault("note", "")
        sc.setdefault("concept", "")
        sc.setdefault("source", {"pages": []})
        scenes.append(sc)

    stmt = statement(row["problem_description"])
    add({"id": f"{sid}-1", "title": title, "idea_kind": "question", "visual_type": "prompt_card",
         "visuals": [{"type": "prompt_card", "label": f"{row['difficulty']} · {category}", "text": _cut(stmt, 420)}],
         "narration": f"{title}. {_cut(stmt, 500)}"})
    sheet += ["## Problem", stmt, ""]

    if note:
        eq, idea, why, cost = note
        add({"id": f"{sid}-2", "title": "The math", "idea_kind": "working", "visual_type": "subnet_steps",
             "visuals": [{"type": "subnet_steps", "lines": [f"Condition: {eq}", f"Key idea: {idea}"]}],
             "narration": f"Here is the math. The condition: {_say(eq)}. The key idea: {idea}"})
        sheet += ["## The math", f"**Condition:** {eq}", "", f"**Key idea:** {idea}", ""]
    else:
        eq = idea = why = cost = ""

    # the richest example that still fits on screen (Example 1 is often the trivial one)
    limit = 220 if slug in lc_math.WALKERS else 110
    fits = [e for e in exs if len(e["input"]) <= limit] or exs[:1]
    ex = None
    if fits:
        top = max(len(e["input"]) for e in fits)
        near = [e for e in fits if len(e["input"]) >= 0.9 * top]
        good = [e for e in near if _norm(e["output"]) not in ("-1", "False", "false", "[]", '""', "0")]
        ex = (good or near)[-1]
    if ex:
        add({"id": f"{sid}-3", "title": "Example", "idea_kind": "question", "visual_type": "prompt_card",
             "visuals": [{"type": "prompt_card", "label": "Example", "text": f"Input: {ex['input']}"}],
             "narration": f"Let's work an example. The input is {_say(ex['input'])}."})
        add({"id": f"{sid}-4", "title": "Your turn: pause and predict", "idea_kind": "checkpoint",
             "visual_type": "prompt_card", "hold": 5.0,
             "visuals": [{"type": "prompt_card", "label": "Your turn",
                          "text": f"Using the idea above, work out the output for: {ex['input']}"}],
             "narration": "Your turn. Using the idea above, work out the output. Pause the video and try it."})
        sheet += ["## Example", f"Input: `{ex['input']}`", ""]

        call, expected = call_for(row, ex)
        events, result = run_example(row, call)
        walked = lc_math.walk(slug, ex["input"]) or (AI and ai_walk(row, ex, note))
        frames, struct, lines = [], "", []
        if walked:
            frames = walked
        elif events:
            frames, struct = frames_from(events, params)
            for f in frames:
                bits = [f"{c} = {f['vars'][c]}" for c in f["changed"] if c in f["vars"]][:4]
                if f["ret"] is not None:
                    bits.append(f"answer = {f['ret']}")
                f["math"] = ", ".join(bits)
            frames = [f for f in frames if f["math"]]
        lines = [f["math"] for f in frames]
        if frames:
            add({"id": f"{sid}-5", "title": "Worked out with the real numbers", "idea_kind": "working",
                 "visual_type": "lc_state",
                 "visuals": [{"type": "lc_state", "name": struct, "frames": frames,
                              "total": 0 if walked else len(events)}],
                 "narration": "Here it is worked out with the real numbers. " +
                              " ".join(f"Step {k}: {_say(l)}." for k, l in enumerate(lines, 1))})
            sheet += ["## Worked out", *[f"{k}. {l}" for k, l in enumerate(lines, 1)], ""]
        real = direct_result(row, call)
        if real is not None:
            want = parse_output(ex["output"])
            ok = same(real, want)
            check = [f"Output: {show(real, 80)}", f"Expected: {ex['output']}" +
                     ("   ✓ matches" if ok else "   (the order of the groups doesn't matter)" if
                      isinstance(real, list) and isinstance(want, list) and len(real) == len(want) else "")]
        else:
            check = [f"Expected output: {ex['output']}"]
        if ex["why"]:
            check.append(f"Because: {_cut(ex['why'], 160)}")
        if why:
            check.append(f"Why the idea always works: {why}")
        add({"id": f"{sid}-6", "title": "Check the answer", "idea_kind": "answer", "visual_type": "subnet_steps",
             "visuals": [{"type": "subnet_steps", "lines": check}],
             "narration": " ".join(_say(c) + "." for c in check)})
        sheet += ["## Check", *[f"- {c}" for c in check], ""]

    if cost:
        nums = cost_numbers(cost)
        add({"id": f"{sid}-7", "title": "How fast is it?", "idea_kind": "working", "visual_type": "subnet_steps",
             "visuals": [{"type": "subnet_steps", "lines": [f"Cost: {cost}"] + nums}],
             "narration": f"How fast is it? {_say(cost)}. " + " ".join(_say(x) + "." for x in nums)})
        sheet += ["## How fast", f"{cost}", *[f"- {x}" for x in nums], ""]

    take = TAKEAWAY.get(category, "")
    if take:
        add({"id": f"{sid}-8", "title": "Takeaway", "idea_kind": "answer", "visual_type": "prompt_card",
             "visuals": [{"type": "prompt_card", "label": category, "text": take, "tone": "answer"}],
             "narration": f"The takeaway for {category}: {take}"})
        sheet += ["## Takeaway", take, ""]
    ir = {"title": title, "subject": category, "source_pdf": f"{row['task_id']}.lesson.json",
          "scenes": scenes, "all_units": [], "page_stats": {}}
    return ir, "\n".join(sheet)


AI = None          # set by --ai: an ollama Client + model, used for problems without a hand-written walker
AI_CACHE = {}


def ai_walk(row, ex, note):
    """The worked example as plain arithmetic lines from the local AI, kept only if it reaches the right answer."""
    key = f"{row['task_id']}|{ex['input']}"
    if key in AI_CACHE:
        return [lc_math.F(l) for l in AI_CACHE[key]] or None
    idea = f"The math: {note[0]}. Key idea: {note[1]}" if note else ""
    prompt = (f"Problem: {_cut(statement(row['problem_description']), 900)}\n{idea}\n"
              f"Example input: {ex['input']}\nCorrect output: {ex['output']}\n\n"
              "Solve this example by hand like a math worksheet. Write 3 to 10 numbered steps. Each step is ONE "
              "short line of arithmetic or comparison with the real numbers (like 'need = 9 - 2 = 7, 7 not seen, "
              "remember 2'). No code, no variable dumps, no fancy notation. The last step must say "
              f"'answer = {ex['output']}'.")
    for _ in range(2):
        try:
            r = AI["client"].chat(model=AI["model"], messages=[{"role": "user", "content": prompt}],
                                  think=False, options={"temperature": 0.2, "num_predict": 600})
            text = r["message"]["content"]
        except Exception:
            return None
        lines = [re.sub(r"^\s*(step\s*)?\d+[.):]\s*", "", l, flags=re.I).strip(" *")
                 for l in text.splitlines() if re.match(r"^\s*(step\s*)?\d+[.):]", l, re.I)]
        lines = [l for l in lines if l and "def " not in l and "return " not in l][:10]
        if lines and _norm(ex["output"]) in _norm(lines[-1]):
            AI_CACHE[key] = lines
            return [lc_math.F(l) for l in lines]
    AI_CACHE[key] = []
    return None


def _py(v):
    if isinstance(v, dict) and "ll" in v:
        return v["ll"]
    if isinstance(v, dict) and "tree" in v:
        return v["tree"]
    return v


def _cut(s, n):
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    return s if len(s) <= n else s[:n - 1].rsplit(" ", 1)[0] + "…"


def _say(s):
    """Math symbols as words for the voice."""
    s = str(s)
    for a, b in (("≠", " is not "), ("≤", " at most "), ("≥", " at least "), ("−", " minus "), ("×", " times "),
                 ("÷", " divided by "), ("→", " then "), ("⊕", " XOR "), ("Σ", "sum of "), ("²", " squared"),
                 ("√", "square root of "), ("∞", "infinity"), ("⇔", " exactly when "), ("O(", "big O of ("), ("✓", ", check"), ("←", "")):
        s = s.replace(a, b)
    return re.sub(r"\s+", " ", s).strip()


# ====================================================================== the drawing for the worked steps

def register():
    import visuals
    if "lc_state" in visuals.BUILDERS:
        return
    from canvas import INK, MUTED, fit_text
    from drawlib import _Track

    def draw_struct(cv, f, x0, y0, w, h, step):
        v, kind, ptrs = f.get("struct"), f.get("kind"), f.get("pointers") or {}
        if kind in ("array", "string"):
            items = list(v)[:20]
            n = max(1, len(items))
            cw = min(112, w / n)
            for i, val in enumerate(items):
                hit = i in ptrs.values()
                cv.rect(x0 + i * cw, y0, cw - 4, 80, step, "#ffec99" if hit else "#ffffff", INK, 1.5, rounded=False)
                txt = str(val) if not isinstance(val, float) else f"{val:g}"
                cv.text(x0 + i * cw + (cw - 4) / 2, y0 + 40, txt[:6], step, 32 if len(txt) < 4 else 22, INK,
                        "center", "middle", math=False)
                cv.text(x0 + i * cw + (cw - 4) / 2, y0 + 86, str(i), step, 16, MUTED, "center", "top", math=False)
            for pi, (name, idx) in enumerate(list(ptrs.items())[:4]):
                px = x0 + idx * cw + (cw - 4) / 2
                col = ["#e03131", "#1971c2", "#2f9e44", "#9c36b5"][pi]
                cv.arrow(px, y0 + 160 + pi * 8, px, y0 + 112, step, color=col)
                cv.text(px, y0 + 164 + pi * 8, name, step, 22, col, "center", "top", math=False)
            return 150
        if kind == "grid":
            rows = v[:10]
            nr, nc = len(rows), max(len(r) for r in rows) if rows else 1
            cs = min(74, w / max(nc, 1), (h - 10) / max(nr, 1))
            for r, row in enumerate(rows):
                for c, val in enumerate(row[:14]):
                    s = str(val)
                    fill = {"1": "#b2f2bb", "0": "#d0ebff", "X": "#ced4da", "O": "#fff3bf", "#": "#495057",
                            "2": "#ffa8a8", "A": "#ffd8a8", "B": "#d0bfff", "C": "#99e9f2", "D": "#fcc2d7",
                            "E": "#c0eb75"}.get(s, "#ffffff")
                    cv.rect(x0 + c * cs, y0 + r * cs, cs - 2, cs - 2, step, fill, "#868e96", 1, rounded=False)
                    cv.text(x0 + c * cs + (cs - 2) / 2, y0 + r * cs + (cs - 2) / 2, s[:3], step, max(11, cs * 0.4),
                            INK, "center", "middle", math=False)
            return nr * cs + 10
        if kind == "ll":
            vals = v.get("ll", [])[:10]
            bw = min(90, w / max(1, len(vals)) - 30)
            for i, val in enumerate(vals):
                x = x0 + i * (bw + 30)
                cv.rect(x, y0, bw, 50, step, "#e7f5ff", "#1971c2", 1.5)
                cv.text(x + bw / 2, y0 + 25, str(val), step, 20, INK, "center", "middle", math=False)
                if i < len(vals) - 1:
                    cv.arrow(x + bw + 2, y0 + 25, x + bw + 28, y0 + 25, step)
            if not vals:
                cv.text(x0, y0 + 20, "empty list", step, 20, MUTED, math=False)
            return 70
        if kind == "tree":
            order = v.get("tree", [])[:31]
            levels = max(1, int(math.log2(len(order))) + 1) if order else 1
            lh = min(70, (h - 10) / levels)
            pos = {}
            for i, val in enumerate(order):
                if val is None:
                    continue
                lvl = int(math.log2(i + 1))
                k = i + 1 - 2 ** lvl
                x = x0 + w * (k + 0.5) / (2 ** lvl)
                y = y0 + 22 + lvl * lh
                pos[i] = (x, y)
                parent = (i - 1) // 2
                if i and parent in pos:
                    cv.line([pos[parent], (x, y)], step, MUTED, 1.5)
            for i, (x, y) in pos.items():
                cv.ellipse(x - 22, y - 22, 44, 44, step, "#e7f5ff", "#1971c2", 1.5)
                cv.text(x, y, str(order[i]), step, 17, INK, "center", "middle", math=False)
            return levels * lh + 20
        return 0

    def build_lc_state(cv, v, box, step):
        frames = [f for f in v.get("frames") or [] if isinstance(f, dict)][:14]
        if not frames:
            return step
        x0, y0, x1, y1 = box
        W, H = x1 - x0, y1 - y0
        sw = W * 0.6
        for k, f in enumerate(frames):
            until = None if k == len(frames) - 1 else step + 1
            t = _Track(cv)
            label = f"step {k + 1} of {len(frames)}" + (f"  (out of {v.get('total')} small steps)"
                                                         if v.get("total", 0) > len(frames) else "")
            cv.text(x0, y0, label, step, 16, MUTED, "left", "top", math=False)
            if f.get("struct") is not None and f.get("kind"):
                cv.text(x0, y0 + 26, v.get("name") or "", step, 18, "#1971c2", "left", "top", math=False)
                draw_struct(cv, f, x0, y0 + 54, sw, H - 190, step)
            rx = x0 + sw + 30 if f.get("kind") else x0
            rw = x1 - rx
            yy = y0 + 26
            for name, val in list(f.get("vars", {}).items())[:7]:
                hot = name in (f.get("changed") or [])
                cv.rect(rx, yy, rw * 0.34, 40, step, "#fff4e6" if hot else "#f1f3f5", "#e8590c" if hot else "#adb5bd",
                        2 if hot else 1)
                cv.text(rx + 10, yy + 20, name[:16], step, 18, INK, "left", "middle", math=False)
                txt, sz = fit_text(val, rw * 0.62, 38, 19, 11)
                e = cv.text(rx + rw * 0.36, yy + 20, txt, step, sz, "#e8590c" if hot else INK, "left", "middle",
                            math=False)
                if e:
                    e["fontFamily"] = 3
                yy += 46
            if f.get("math"):
                mt, ms = fit_text(f["math"], W, 90, 30, 16)
                cv.rect(x0 - 10, y1 - 110, W + 20, 104, step, "#f8f9fa", "#495057", 1.5)
                cv.text(x0 + 6, y1 - 58, mt, step, ms, INK, "left", "middle", math=False)
            if f.get("ret") is not None:
                cv.rect(rx, yy + 6, rw, 50, step, "#d3f9d8", "#2f9e44", 2)
                cv.text(rx + 14, yy + 31, f"answer = {f['ret']}", step, 22, "#2b8a3e", "left", "middle", math=False)
            t.tag(until=until, fade=True)
            step += 1
        return step

    visuals.BUILDERS["lc_state"] = build_lc_state


def register_all():
    """Every drawing a LeetCode lesson uses (prompt cards, numbered lines, the step drawing)."""
    import pagetutor
    import ccna
    pagetutor._register_card()
    ccna.register()
    register()


# ====================================================================== command line

def main(argv=None):
    ap = argparse.ArgumentParser(description="LeetCode problems -> StudyMate math lessons")
    ap.add_argument("--parquet", action="append", required=True, help="LeetCode_train.parquet (repeat for test)")
    ap.add_argument("--list", default="neetcode150", choices=["neetcode150", "all"])
    ap.add_argument("--all", action="store_true", help="every problem in the files (2,800+)")
    ap.add_argument("--only", help="comma-separated slugs, e.g. two-sum,climbing-stairs")
    ap.add_argument("--category", help="only this NeetCode category, e.g. 'Binary Search'")
    ap.add_argument("--out", default=str(Path.home() / "StudyMate" / "leetcode"))
    ap.add_argument("--ai", metavar="MODEL", help="use this Ollama model (e.g. qwen3:8b) to write the worked steps "
                    "for problems without a hand-written walkthrough; kept only if it reaches the right answer")
    ap.add_argument("--ollama-host", help="Ollama address if not this PC (e.g. your Kaggle tunnel)")
    args = ap.parse_args(argv)
    global AI, AI_CACHE
    cache = Path(args.out) / ".ai_steps.json"
    if args.ai:
        from ollama import Client
        AI = {"client": Client(host=args.ollama_host) if args.ollama_host else Client(), "model": args.ai}
        if cache.exists():
            AI_CACHE = json.loads(cache.read_text(encoding="utf-8"))
    rows = load(args.parquet)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    if args.all or args.list == "all":
        cat_of = {s: c for c, s in NEETCODE150}
        todo = [(n, cat_of.get(s, ", ".join(rows[s]["tags"][:1]) or "LeetCode"), s) for n, s in
                enumerate(sorted(rows, key=lambda s: rows[s]["question_id"]), 1)]
    else:                                  # numbered by NeetCode position, so names never change
        todo = [(n, c, SUBSTITUTE.get(s, s)) for n, (c, s) in enumerate(NEETCODE150, 1)]
    if args.only:
        want = {SUBSTITUTE.get(s.strip(), s.strip()) for s in args.only.split(",")}
        todo = [t for t in todo if t[2] in want]
    if args.category:
        todo = [t for t in todo if t[1].lower() == args.category.lower()]
    made, missing, no_trace = 0, [], []
    for n, cat, slug in todo:
        if slug not in rows:
            missing.append(slug)
            continue
        ir, md = lesson(rows[slug], cat, n, slug)
        name = f"{n:03d}_{slug}"
        (out / f"{name}.lesson.json").write_text(json.dumps(ir, ensure_ascii=False), encoding="utf-8")
        (out / f"{name}.md").write_text(md, encoding="utf-8")
        if not any(s["visual_type"] == "lc_state" for s in ir["scenes"]):
            no_trace.append(slug)
        made += 1
        print(f"[leetcode] {name}: {len(ir['scenes'])} scenes"
              + ("" if slug not in no_trace else " (no worked steps: the example couldn't be run)"), flush=True)
    if AI:
        cache.write_text(json.dumps(AI_CACHE, ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"[leetcode] {made} lessons in {out}" + (f"; not in the dataset: {', '.join(missing)}" if missing else ""))
    print(f"[leetcode] make the videos:  python engine/run.py \"{out}\" --ai off")


if __name__ == "__main__":
    main()
