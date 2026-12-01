"""
StudyMate v5 - run Python code and record every line it executes (sys.settrace).

    trace = trace_python(code, call="two_sum([2, 7, 11, 15], 9)")

The code runs in its own Python process (-I, time limit, no input). Nothing is
instrumented: the tracer watches the real interpreter, so any Python works.
Helpers available to the call: build_list([1,2,3]) -> ListNode chain,
build_tree([3,9,20,None,None,15,7]) -> TreeNode (LeetCode level order).
"""
import json
import subprocess
import sys

RUNNER = r'''
import sys, json, io, contextlib, collections, types
code, call, max_steps = json.loads(sys.stdin.read())
FILE = "<studymate>"
steps, ids = [], {}
SIMPLE = (int, float, str, bool, type(None))
SKIP = object()

def oid(o):
    if id(o) not in ids:
        ids[id(o)] = "n%d" % (len(ids) + 1)
    return ids[id(o)]

def enc(v, heap, depth=0):
    if isinstance(v, SIMPLE):
        return v if not isinstance(v, str) else v[:60]
    if depth > 4:
        return "…"
    if isinstance(v, collections.deque):
        return {"$t": "deque", "v": [enc(x, heap, depth + 1) for x in list(v)[:40]]}
    if isinstance(v, tuple):
        return {"$t": "tuple", "v": [enc(x, heap, depth + 1) for x in v[:40]]}
    if isinstance(v, list):
        return {"$t": "list", "v": [enc(x, heap, depth + 1) for x in v[:60]]}
    if isinstance(v, (set, frozenset)):
        try:
            vals = sorted(v, key=lambda x: (str(type(x)), x))
        except Exception:
            vals = list(v)
        return {"$t": "set", "v": [enc(x, heap, depth + 1) for x in vals[:40]]}
    if isinstance(v, dict):
        ks = list(v.keys())[:30]
        return {"$t": "map", "k": [enc(k, heap, depth + 1) for k in ks], "v": [enc(v[k], heap, depth + 1) for k in ks]}
    if hasattr(v, "__dict__") and not isinstance(v, (type, types.ModuleType, types.FunctionType)):
        i = oid(v)
        if i not in heap:
            heap[i] = {}
            node = {"cls": type(v).__name__}
            for k, x in list(vars(v).items())[:8]:
                node[k] = enc(x, heap, depth + 1)
            heap[i] = node
        return {"$t": "ref", "id": i}
    return SKIP

def fix(x):
    if x is SKIP:
        return None
    if isinstance(x, dict):
        return {k: fix(v) for k, v in x.items()}
    if isinstance(x, list):
        return [fix(v) for v in x]
    return x

def local_vars(frame, heap):
    out = {}
    for k, v in frame.f_locals.items():
        if k.startswith("__") or isinstance(v, (types.ModuleType, types.FunctionType, type, types.BuiltinFunctionType)):
            continue
        e = enc(v, heap)
        if e is not SKIP:
            out[k] = fix(e)
    return out

def tracer(frame, event, arg):
    if frame.f_code.co_filename != FILE or frame.f_code.co_name in ("<module>", "__init__", "build_list", "build_tree"):
        return tracer
    if event in ("line", "return", "call") and len(steps) < max_steps:
        heap = {}
        frames, f = [], frame.f_back
        while f is not None and f.f_code.co_filename == FILE and f.f_code.co_name != "<module>":
            frames.append({"fn": f.f_code.co_name, "line": f.f_lineno, "vars": local_vars(f, heap)})
            f = f.f_back
        st = {"line": frame.f_lineno, "event": event, "fn": frame.f_code.co_name,
              "depth": len(frames) + 1, "vars": local_vars(frame, heap), "frames": frames[::-1]}
        if event == "return":
            st["ret"] = fix(enc(arg, heap))
        st["heap"] = heap
        steps.append(st)
    return tracer

HELPERS = """
class ListNode:
    def __init__(self, val, next=None):
        self.val = val
        self.next = next
class TreeNode:
    def __init__(self, val, left=None, right=None):
        self.val = val
        self.left = left
        self.right = right
def build_list(vals):
    head = None
    for v in reversed(vals):
        head = ListNode(v, head)
    return head
def build_tree(vals):
    if not vals or vals[0] is None:
        return None
    nodes = [None if v is None else TreeNode(v) for v in vals]
    kids = nodes[1:][::-1]
    for n in nodes:
        if n is not None:
            if kids: n.left = kids.pop()
            if kids: n.right = kids.pop()
    return nodes[0]
"""
g = {"__name__": "__studymate__"}
buf = io.StringIO()
result, error = None, None
try:
    exec(compile(HELPERS, "<helpers>", "exec"), g)
    exec(compile(code, FILE, "exec"), g)
    with contextlib.redirect_stdout(buf):
        sys.settrace(tracer)
        if call:
            r = eval(compile(call, "<call>", "eval"), g)
        else:
            r = None
            if "__studymate_main__" in g:
                r = g["__studymate_main__"]()
        sys.settrace(None)
    result = fix(enc(r, {}))
except Exception as ex:
    sys.settrace(None)
    error = "%s: %s" % (type(ex).__name__, ex)
print("@@TRACE@@" + json.dumps({"steps": steps, "stdout": buf.getvalue()[-2000:], "result": result, "error": error}))
'''


def trace_python(code, call, timeout=10, max_steps=4000):
    code = code.replace("\t", "    ")
    r = subprocess.run([sys.executable, "-I", "-c", RUNNER], input=json.dumps([code, call, max_steps]),
                       capture_output=True, text=True, timeout=timeout, encoding="utf-8")
    line = next((l for l in r.stdout.splitlines() if l.startswith("@@TRACE@@")), None)
    if line is None:
        raise RuntimeError("python tracer failed: " + r.stderr[-800:])
    data = json.loads(line[len("@@TRACE@@"):])
    data.update(lang="python", code=code, call=call)
    return data


if __name__ == "__main__":
    demo = """def two_sum(nums, target):
    seen = {}
    for i in range(len(nums)):
        need = target - nums[i]
        if need in seen:
            return [seen[need], i]
        seen[nums[i]] = i
    return []
"""
    tr = trace_python(demo, "two_sum([2, 7, 11, 15], 9)")
    for s in tr["steps"]:
        print(s["line"], s["event"], s["vars"])
    print("result", tr["result"])
