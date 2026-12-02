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

def param_kinds(row):
    """{param: tree | ll | grid | array | string | value} from the starter code's type hints."""
    sig = row["starter_code"].split("def ", 1)[-1].split("->")[0]
    out = {}
    for name, typ in re.findall(r"(\w+)\s*:\s*([^,)]+(?:\[[^\]]*\])?[^,)]*)", sig):
        if name == "self":
            continue
        out[name] = ("tree" if "TreeNode" in typ else "ll" if "ListNode" in typ else
                     "grid" if "List[List" in typ else "array" if "List[" in typ else
                     "string" if typ.strip() == "str" else "value")
    return out


def static_frame(row, input_text):
    """A drawing of the example's input (tree, linked list, grid, array, string), or {}."""
    from lc_draw import tree_nodes
    a = lc_math.parse_input(input_text)
    if not a:
        return {}
    kinds = param_kinds(row)
    lls = [{"name": k, "vals": v} for k, v in a.items() if kinds.get(k) == "ll" and isinstance(v, list)]
    if lls:
        if "pos" in a and len(lls) == 1:
            lls[0]["cycle"] = a["pos"] if a["pos"] >= 0 else None
            lls[0]["name"] = ""
        return {"kind": "lls", "struct": lls[:3]}
    for k, v in a.items():
        if kinds.get(k) == "tree" and isinstance(v, list):
            return {"kind": "tree", "struct": tree_nodes(v)}
    for k, v in a.items():
        if isinstance(v, list) and v and all(isinstance(x, list) for x in v):
            if len(v) <= 12 and max(len(x) for x in v) <= 16 and all(not isinstance(y, list) for x in v for y in x):
                if all(isinstance(y, str) for x in v for y in x):
                    return {"kind": "grid", "struct": v}
                return {"kind": "table", "struct": v}
        elif isinstance(v, list) and 0 < len(v) <= 24 and all(isinstance(x, (int, float, str)) for x in v):
            return {"kind": "array", "struct": v}
        elif isinstance(v, str) and 1 < len(v) <= 24:
            return {"kind": "string", "struct": list(v)}
    return {}


def asserts(row):
    """The dataset's tests as examples: [{"input", "output"}] (list_node / tree_node wrappers removed)."""
    out = []
    for args, exp in re.findall(r"assert candidate\((.*)\) == (.*)", row["test"]):
        out.append((args, exp))
    for args, exp in re.findall(r"assert is_same_(?:list|tree)\(candidate\((.*)\), (?:list_node|tree_node)\((.*)\)\)",
                                row["test"]):
        out.append((args, exp))
    res = []
    for args, exp in out:
        clean = re.sub(r"(?:list_node|tree_node)\((\[.*?\])\)", r"\1", args)
        if "candidate" in clean or "(" in clean.replace("(", "", 0) and re.search(r"\w\(", clean):
            continue
        res.append({"input": clean.replace("None", "null").replace("True", "true").replace("False", "false"),
                    "output": exp.strip().replace("None", "null").replace("True", "true").replace("False", "false"),
                    "why": ""})
    return res


def practice_example(row, ex, exs):
    """A different, not-too-small example for 'your turn': the problem's other examples, then its test cases."""
    n = len(ex["input"])
    pool = [e for e in exs if e["input"] != ex["input"] and len(e["input"]) <= 110] + \
        [e for e in asserts(row) if 4 <= len(e["input"]) <= 90]
    pool = [e for e in pool if _norm(e["input"]) != _norm(ex["input"])]
    if not pool:
        return None
    m = len(ex["output"])
    pool.sort(key=lambda e: (len(e["input"]) < 0.6 * n or len(e["output"]) > 3 * m + 40, len(e["output"]) < 0.3 * m,
                             _norm(e["output"]) == _norm(ex["output"]),
                             abs(len(e["input"]) - n)))
    return pool[0]


def short_out(text, n=90):
    """A long answer as a readable summary: a list of 92 boards -> '92 answers, the first: ...'."""
    text = str(text)
    if len(text) <= n:
        return text
    v = parse_output(text)
    if isinstance(v, list) and v:
        return f"{len(v)} answers, the first: {show(v[0], 60)}"
    return _cut(text, n)


def split_cost(cost):
    t = re.search(r"(O\([^)]*\))\s*time", cost or "")
    sp = re.search(r"(O\([^)]*\))\s*(?:extra\s+)?space", cost or "")
    first = re.search(r"O\([^)]*\)", cost or "")
    return (t.group(1) if t else first.group(0) if first else ""), (sp.group(1) if sp else "")


def solve(row, slug, ex, note):
    """Work one example: frames (math steps), the real answer, and whether it matches the expected output."""
    call, expected = call_for(row, ex)
    frames = lc_math.walk(slug, ex["input"])
    how = "walker" if frames else ""
    if not frames and AI:
        frames = ai_walk(row, ex, note)
        how = "ai" if frames else ""
    events = None
    if not frames:
        events, _ = run_example(row, call)
        if events:
            params = list(param_kinds(row))
            frames, _ = frames_from(events, params)
            for f in frames:
                bits = [f"{c} = {f['vars'][c]}" for c in f["changed"] if c in f["vars"]][:4]
                if f["ret"] is not None:
                    bits.append(f"answer = {f['ret']}")
                f["math"] = ", ".join(bits)
            frames = [f for f in frames if f["math"]]
            how = "trace"
    pic = static_frame(row, ex["input"])
    for f in frames or []:                      # AI and traced steps: show the example's picture behind them
        if not f.get("kind") and pic and how != "trace":
            f.update({k: v for k, v in pic.items()})
    real = direct_result(row, call)
    want = parse_output(ex["output"])
    return {"input": ex["input"], "output": short_out(ex["output"]), "why": ex.get("why", ""), "frames": frames or [],
            "how": how, "frame": pic or (frames[0] if frames and frames[0].get("kind") and how == "walker" else {}),
            "answer": show(real, 80) if real is not None else "", "ok": real is not None and same(real, want),
            "has_answer": real is not None}


def lesson_data(row, category, number, slug):
    note = NOTES.get(slug) or NOTES.get(row["task_id"]) or (AI and ai_note(row)) or None
    exs = examples(row["problem_description"])
    eq, idea, why, cost = note if note else ("", "", "", "")
    limit = 220 if slug in lc_math.WALKERS else 110
    fits = [e for e in exs if len(e["input"]) <= limit] or exs[:1]
    ex = None
    if fits:
        top = max(len(e["input"]) for e in fits)
        near = [e for e in fits if len(e["input"]) >= 0.9 * top]
        good = [e for e in near if _norm(e["output"]) not in ("-1", "[]", '""', "0")] or near
        ex = max(enumerate(good), key=lambda t: (len(t[1]["output"]), t[0]))[1]   # the richest answer
    stmt = statement(row["problem_description"])
    t, sp = split_cost(cost)
    d = {"number": number, "slug": slug, "title": f"{row['question_id']}. " + row["task_id"].replace("-", " ").title(),
         "difficulty": row["difficulty"], "category": category, "tags": row["tags"], "statement": stmt,
         "short": _cut(stmt, 300), "eq": eq, "idea": idea, "why": why, "cost": cost, "time": t, "space": sp,
         "cost_numbers": cost_numbers(t or cost), "take": TAKEAWAY.get(category, ""), "ex": None, "practice": None}
    if ex:
        d["ex"] = solve(row, slug, ex, note)
        pr = practice_example(row, ex, exs)
        if pr:
            d["practice"] = solve(row, slug, pr, note)
    return d


def lesson_ir(d, sheet_png=None):
    sid = f"LC{d['number']:03d}"
    scenes = []

    def add(title, kind, vt, visuals, narration, hold=0.0):
        sc = {"id": f"{sid}-{len(scenes) + 1:02d}", "title": title, "idea_kind": kind, "visual_type": vt,
              "visuals": visuals, "narration": narration, "units": [], "note": "", "concept": "",
              "source": {"pages": []}}
        if hold:
            sc["hold"] = hold
        scenes.append(sc)

    lines = lambda ls: [{"type": "subnet_steps", "lines": [l for l in ls if l]}]
    add(d["title"], "question", "prompt_card",
        [{"type": "prompt_card", "label": f"{d['difficulty']} · {d['category']}", "text": _cut(d["statement"], 420)}],
        f"{d['title']}. {_cut(d['statement'], 500)}")
    if d["eq"]:
        add("The rule", "working", "subnet_steps", lines([f"The math: {d['eq']}", f"Key idea: {d['idea']}"]),
            f"The rule. {_say(d['eq'])}. {d['idea']}")
    ex = d["ex"]
    if ex:
        add("The example", "question", "lc_example",
            [{"type": "lc_example", "text": f"Input: {ex['input']}", "frame": ex["frame"]}],
            f"Here is the example. The input is {_say(ex['input'])}.")
        add("Your turn: predict", "checkpoint", "prompt_card",
            [{"type": "prompt_card", "label": "Your turn",
              "text": f"Using the rule, work out the answer for: {ex['input']}"}],
            "Your turn. Using the rule, work out the answer. Pause the video and try it.", hold=5.0)
        if ex["frames"]:
            add("Step by step, with the real numbers", "working", "lc_state",
                [{"type": "lc_state", "frames": ex["frames"]}],
                "Now step by step, with the real numbers. " +
                " ".join(f"Step {k}: {_say(f['math'])}." for k, f in enumerate(ex["frames"], 1)))
        chk = [f"Output: {ex['answer']}" if ex["has_answer"] else "",
               f"Expected: {ex['output']}" + ("   ✓ matches" if ex["ok"] else ""),
               f"Because: {_cut(ex['why'], 160)}" if ex["why"] else ""]
        add("Check the answer", "answer", "subnet_steps", lines(chk), " ".join(_say(c) + "." for c in chk if c))
    if d["why"]:
        add("Why it works", "working", "subnet_steps", lines([d["why"]]), f"Why does this always work? {d['why']}")
    if d["time"]:
        ls = [f"Time: {d['time']}", f"Space: {d['space']}" if d["space"] else ""] + d["cost_numbers"]
        add("How fast is it?", "working", "subnet_steps", lines(ls), " ".join(_say(x) + "." for x in ls if x))
    if d["take"]:
        add("Takeaway", "answer", "prompt_card",
            [{"type": "prompt_card", "label": "Takeaway", "text": f"{d['eq']}\n\n{d['take']}", "tone": "answer"}],
            f"The takeaway. {_say(d['eq'])}. {d['take']}")
    pr = d["practice"]
    if pr:
        add("Your turn: a new one", "checkpoint", "lc_example",
            [{"type": "lc_example", "text": f"Your turn: {pr['input']}", "frame": pr["frame"],
              "note": "Pause the video and work it out with the rule."}],
            "Your turn, with a new example. Pause the video and work it out with the rule.", hold=8.0)
        if pr["frames"] and pr["how"] in ("walker", "ai"):
            add("Your turn: the answer", "answer", "lc_state", [{"type": "lc_state", "frames": pr["frames"]}],
                "Here is how it works out. " + " ".join(f"Step {k}: {_say(f['math'])}." for k, f in
                                                       enumerate(pr["frames"], 1)))
        else:
            add("Your turn: the answer", "answer", "prompt_card",
                [{"type": "prompt_card", "label": "Answer", "text": f"{pr['input']}\n\nAnswer: {pr['output']}",
                  "tone": "answer"}], f"The answer is {_say(pr['output'])}.")
    if sheet_png:
        import base64
        from PIL import Image
        im = Image.open(sheet_png)
        add("The whole lesson on one page", "figure", "figure",
            [{"type": "figure", "png": base64.b64encode(Path(sheet_png).read_bytes()).decode(), "w": im.width,
              "h": im.height, "caption": "math sheet"}],
            "Here is the whole lesson on one page. Pause to read it, or find it as a picture in your LeetCode folder.",
            hold=4.0)
    return {"title": d["title"], "subject": d["category"], "source_pdf": f"{d['slug']}.lesson.json",
            "scenes": scenes, "all_units": [], "page_stats": {}}


def lesson_md(d):
    ex, pr = d["ex"] or {}, d["practice"] or {}
    out = [f"# {d['title']}", f"*{d['difficulty']} · {d['category']} · {', '.join(d['tags'])}*", "",
           "## 1. The problem", d["statement"], ""]
    if d["eq"]:
        out += ["## 2. The rule", f"**{d['eq']}**", "", d["idea"], ""]
    if ex:
        out += ["## 3. Example", f"`{ex['input']}`", ""]
        if ex["frames"]:
            out += ["## 4. Step by step"] + [f"{k}. {f['math']}" for k, f in enumerate(ex["frames"], 1)] + [""]
        out += ["## 5. Check", f"Output: `{ex['answer']}`  Expected: `{ex['output']}`" + (" ✓" if ex["ok"] else ""), ""]
    if d["why"]:
        out += ["## 6. Why it works", d["why"], ""]
    if d["time"]:
        out += ["## 7. Complexity", f"- Time: {d['time']}", f"- Space: {d['space'] or '—'}"] + \
               [f"- {x}" for x in d["cost_numbers"] if not x.endswith("in numbers:")] + [""]
    if d["take"]:
        out += ["## Takeaway", f"**{d['eq']}**", "", d["take"], ""]
    if pr:
        out += ["## Your turn", f"`{pr['input']}`", "", f"<details><summary>Answer</summary>{pr['output']}</details>", ""]
    return "\n".join(out)


AI = None          # set by --ai: an ollama Client + model, used for problems without a hand-written walker
AI_CACHE = {}


AI_STATS = {"asked": 0, "kept": 0, "rejected": 0, "error": ""}


def _ai_chat(prompt):
    try:
        r = AI["client"].chat(model=AI["model"], messages=[{"role": "user", "content": prompt}],
                              think=False, options={"temperature": 0.2, "num_predict": 700})
    except TypeError:                                     # older ollama package: no think=
        r = AI["client"].chat(model=AI["model"], messages=[{"role": "user", "content": prompt + " /no_think"}],
                              options={"temperature": 0.2, "num_predict": 700})
    msg = r["message"] if isinstance(r, dict) else r.message
    text = msg["content"] if isinstance(msg, dict) else msg.content
    return re.sub(r"<think>.*?</think>", "", text or "", flags=re.S)


def _clean_line(l):
    l = re.sub(r"[*_`#>]+", "", l).strip()
    l = re.sub(r"^(step\s*)?\d+\s*[.):-]\s*", "", l, flags=re.I).strip()
    return l.replace("\\(", "").replace("\\)", "").replace("\\times", "×").replace("\\le", "≤").replace("\\ge", "≥")


def ai_walk(row, ex, note):
    """The worked example as plain arithmetic lines from the AI, kept only if it reaches the right answer."""
    key = f"{row['task_id']}|{ex['input']}"
    if AI_CACHE.get(key):
        return [lc_math.F(l) for l in AI_CACHE[key]]
    idea = f"The math: {note[0]}. Key idea: {note[1]}" if note else ""
    prompt = (f"Problem: {_cut(statement(row['problem_description']), 900)}\n{idea}\n"
              f"Example input: {ex['input']}\nCorrect output: {ex['output']}\n\n"
              "Solve this example by hand like a math worksheet. Write 3 to 10 numbered steps, one per line "
              "('1. ...'). Each step is ONE short line of arithmetic or comparison with the real numbers, for example "
              "'need = 9 - 2 = 7, 7 not seen yet, remember 2' or 'left of 5: -inf < 1 < 5, valid'. No code, no "
              f"markdown, no LaTeX. The last step must say 'answer = {ex['output']}'.")
    for _ in range(2):
        AI_STATS["asked"] += 1
        try:
            text = _ai_chat(prompt)
        except Exception as e:
            AI_STATS["error"] = f"{type(e).__name__}: {str(e)[:160]}"
            return None
        raw = [l for l in text.splitlines() if re.match(r"^\W*(step\s*)?\d+\s*[.):-]", l.strip(), re.I)]
        lines = [_clean_line(l) for l in raw]
        lines = [l for l in lines if l and "def " not in l and "return " not in l][:10]
        if lines and _norm(ex["output"]).lower() in _norm(lines[-1]).lower():
            AI_CACHE[key] = lines
            AI_STATS["kept"] += 1
            return [lc_math.F(l) for l in lines]
        AI_STATS["rejected"] += 1
    return None                      # not cached: the next run tries again


def ai_note(row):
    """Condition / key idea / why / cost for problems outside the hand-written notes."""
    key = f"{row['task_id']}|note"
    if AI_CACHE.get(key):
        return tuple(AI_CACHE[key])
    prompt = (f"Problem: {_cut(statement(row['problem_description']), 900)}\nA correct solution's explanation: "
              f"{_cut(row.get('response') or '', 1200)}\n\nAnswer in exactly 4 lines, plain text, no markdown:\n"
              "Condition: <the math condition or recurrence with plain symbols>\nKey idea: <one sentence>\n"
              "Why: <one sentence on why it is always correct>\nCost: <O(...) time, O(...) space>")
    try:
        text = _ai_chat(prompt)
    except Exception as e:
        AI_STATS["error"] = f"{type(e).__name__}: {str(e)[:160]}"
        return None
    got = {}
    for l in text.splitlines():
        m = re.match(r"\W*(condition|key idea|why|cost)\W*:\s*(.+)", l.strip(), re.I)
        if m:
            got[m.group(1).lower()] = _clean_line(m.group(2))
    if len(got) == 4:
        AI_CACHE[key] = [got["condition"], got["key idea"], got["why"], got["cost"]]
        return tuple(AI_CACHE[key])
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
    for a, b in (("+∞", " plus infinity"), ("≠", " is not "), ("≤", " at most "), ("≥", " at least "), ("−", " minus "), ("×", " times "),
                 ("÷", " divided by "), ("→", " then "), ("⊕", " XOR "), ("Σ", "sum of "), ("²", " squared"),
                 ("√", "square root of "), ("∞", "infinity"), ("⇔", " exactly when "), ("O(", "big O of ("), ("✓", ", check"), ("✗", ", not valid"), ("←", ""),
                 (" < ", " is less than "), (" > ", " is greater than "), (" = ", " equals ")):
        s = s.replace(a, b)
    return re.sub(r"\s+", " ", s).strip()


# ====================================================================== the drawing for the worked steps

def register():
    import lc_draw
    lc_draw.register()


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
    ap.add_argument("--no-sheets", action="store_true", help="skip the one-page math sheet pictures")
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
    made, missing, plain = [], [], []
    for n, cat, slug in todo:
        if slug not in rows:
            missing.append(slug)
            continue
        d = lesson_data(rows[slug], cat, n, slug)
        name = f"{n:03d}_{slug}"
        (out / f"{name}.md").write_text(lesson_md(d), encoding="utf-8")
        how = (d["ex"] or {}).get("how", "")
        if how not in ("walker", "ai"):
            plain.append(slug)
        made.append((name, d))
        print(f"[leetcode] {name}: steps by {how or 'none'}", flush=True)
    sheets = {}
    if made and not args.no_sheets:
        import lc_sheet
        jobs = []
        for name, d in made:
            try:
                jobs.append((lc_sheet.sheet_html(d), out / f"{name}.png"))
            except Exception as e:
                print(f"[leetcode] {name}: no sheet picture ({type(e).__name__})", flush=True)
        try:
            lc_sheet.render_pngs(jobs)
            sheets = {Path(p).stem: Path(p) for _, p in jobs}
            print(f"[leetcode] {len(jobs)} math sheet picture(s) (.png)", flush=True)
        except Exception as e:
            print(f"[leetcode] math sheet pictures skipped: {type(e).__name__}: {str(e)[:200]}", flush=True)
    for name, d in made:
        ir = lesson_ir(d, sheets.get(name))
        (out / f"{name}.lesson.json").write_text(json.dumps(ir, ensure_ascii=False), encoding="utf-8")
    if AI:
        print(f"[leetcode] AI: {AI_STATS['kept']} worked examples kept, {AI_STATS['rejected']} rejected (wrong answer)"
              + (f"; error: {AI_STATS['error']}" if AI_STATS["error"] else ""), flush=True)
    if plain:
        print(f"[leetcode] {len(plain)} problem(s) show the solution's variables instead of math steps"
              + ("" if AI else " (tick the AI option to get number-by-number steps)"), flush=True)
    if AI:
        cache.write_text(json.dumps(AI_CACHE, ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"[leetcode] {len(made)} lessons in {out}" + (f"; not in the dataset: {', '.join(missing)}" if missing else ""))
    print(f"[leetcode] make the videos:  python engine/run.py \"{out}\" --ai off")


if __name__ == "__main__":
    main()
