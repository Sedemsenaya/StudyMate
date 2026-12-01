"""
StudyMate v5 - one trace format for every language.

A trace is what really happened when the code ran:

    {"lang": "python", "code": "...", "call": "two_sum([2, 7, 11, 15], 9)",
     "steps": [{"line": 4, "event": "line", "fn": "two_sum", "depth": 1,
                "vars": {"i": 0, "seen": {"$t": "map", "k": [], "v": []}},
                "heap": {"n1": {"cls": "ListNode", "val": 1, "next": {"$t": "ref", "id": "n2"}}},
                "frames": [{"fn": "max_depth", "vars": {...}}, ...]},     # outer calls, innermost last
               ...],
     "result": ..., "stdout": "...", "error": null}

A step is the state *before* its line runs (like a debugger stopped on that line).
Values:  int / float / bool / str / null as JSON,
         {"$t": "list"|"tuple"|"set"|"deque"|"stack"|"heap", "v": [...]}
         {"$t": "map", "k": [...], "v": [...]}
         {"$t": "ref", "id": "n3"}            (an object; its fields are in step["heap"])
"stack" lists are bottom..top.  Python lists stay "list" (the view decides from the name).
"""
import json

MAX_STEPS = 4000


def t(value):
    """The type tag of a trace value ('int', 'str', 'list', 'map', 'ref', ...)."""
    if isinstance(value, dict) and "$t" in value:
        return value["$t"]
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, int):
        return "int"
    if isinstance(value, float):
        return "float"
    if isinstance(value, str):
        return "str"
    if value is None:
        return "null"
    return "other"


def items(value):
    """Elements of a list-like trace value."""
    if isinstance(value, dict):
        return value.get("v", [])
    return []


def show(value, heap=None, depth=0):
    """Short human text for a value: [2, 7], {2: 0}, node(3), None."""
    tag = t(value)
    if tag == "null":
        return "None"
    if tag == "bool":
        return "True" if value else "False"
    if tag == "str":
        return repr(value) if len(value) != 1 or depth == 0 else value
    if tag in ("int", "float"):
        return str(value)
    if tag == "ref":
        node = (heap or {}).get(value["id"], {})
        return f"node({node.get('val', '?')})"
    if tag == "map":
        if depth > 1:
            return "{…}"
        return "{" + ", ".join(f"{show(k, heap, 2)}: {show(v, heap, depth + 1)}"
                               for k, v in zip(value["k"], value["v"])) + "}"
    if tag in ("list", "deque", "stack", "heap", "set", "tuple"):
        if depth > 2:
            return "[…]"
        inner = ", ".join(show(x, heap, depth + 1) for x in value["v"])
        return {"set": "{%s}", "tuple": "(%s)"}.get(tag, "[%s]") % inner
    return str(value)


def to_json(trace, path):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(trace, f, indent=1, ensure_ascii=False)


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)
