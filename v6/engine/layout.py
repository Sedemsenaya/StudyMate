"""
StudyMate - layered graph layout for box-and-arrow diagrams (no pictures: positions only).

    rows = layered(ids, edges)        # [[id, id], [id, id, id], ...] top row first, left to right

1. Graphviz `dot`, if it is installed (Windows: `winget install graphviz`, then reopen the terminal).
   dot is the standard tool for this: it puts every node on a row and orders each row so arrows
   cross as little as possible. Only its ranks and left-to-right order are used; the boxes are
   still drawn by the engine, hand-drawn and animated.
2. Without dot: the same idea in plain Python (longest-path rows + barycenter ordering, the
   Sugiyama method dot is built on). Good for the 3-12 node diagrams a lesson scene holds.
"""
import re
import shutil
import subprocess

_CACHE = {}


def _dot_rows(ids, edges, timeout=5):
    dot = shutil.which("dot")
    if not dot:
        return None
    key = {i: f"n{k}" for k, i in enumerate(ids)}
    back = {v: k for k, v in key.items()}
    src = ["digraph G {", "rankdir=TB; nodesep=0.4; ranksep=0.5;",
           "node [shape=box, width=1.6, height=0.6, fixedsize=true];"]
    src += [f"{key[i]};" for i in ids]
    src += [f"{key[a]} -> {key[b]};" for a, b in edges if a in key and b in key and a != b]
    src.append("}")
    try:
        out = subprocess.run([dot, "-Tplain"], input="\n".join(src), capture_output=True, text=True,
                             timeout=timeout).stdout
    except Exception:
        return None
    pos = {}
    for line in out.splitlines():
        m = re.match(r"node (n\d+) ([\d.]+) ([\d.]+)", line)
        if m and m.group(1) in back:
            pos[back[m.group(1)]] = (float(m.group(2)), float(m.group(3)))
    if len(pos) != len(ids):
        return None
    ys = sorted({round(y, 1) for _, y in pos.values()}, reverse=True)       # dot: y grows upwards
    rows = [[i for i in ids if round(pos[i][1], 1) == y] for y in ys]
    return [sorted(r, key=lambda i: pos[i][0]) for r in rows if r]


def _py_rows(ids, edges):
    out = {i: [] for i in ids}
    inc = {i: [] for i in ids}
    for a, b in edges:
        if a in out and b in out and a != b:
            out[a].append(b)
            inc[b].append(a)
    # longest path from the roots; edges that close a cycle are ignored (DFS back-edges)
    order, state, dag = [], {}, {i: [] for i in ids}

    def visit(u):
        state[u] = 1
        for v in out[u]:
            if state.get(v) == 1:
                continue                        # back edge
            dag[u].append(v)
            if v not in state:
                visit(v)
        state[u] = 2
        order.append(u)
    for i in ids:
        if i not in state:
            visit(i)
    level = {}
    for u in reversed(order):                  # topological order
        level.setdefault(u, 0)
        for v in dag[u]:
            level[v] = max(level.get(v, 0), level[u] + 1)
    rows = [[] for _ in range(max(level.values(), default=0) + 1)]
    for i in ids:
        rows[level[i]].append(i)
    rows = [r for r in rows if r]
    nb = {i: set(out[i]) | set(inc[i]) for i in ids}
    for sweep in range(6):                      # barycenter: sit under/over your neighbours
        rng = range(1, len(rows)) if sweep % 2 == 0 else range(len(rows) - 2, -1, -1)
        for r in rng:
            ref = rows[r - 1] if sweep % 2 == 0 else rows[r + 1]
            where = {x: k for k, x in enumerate(ref)}
            def bary(x, r=r):
                ps = [where[y] for y in nb[x] if y in where]
                return sum(ps) / len(ps) if ps else rows[r].index(x)
            rows[r] = sorted(rows[r], key=bary)
    return rows


def layered(ids, edges):
    """Rows of node ids, top to bottom, each ordered left to right to avoid crossing arrows."""
    ids = list(dict.fromkeys(ids))
    edges = [(a, b) for a, b in edges]
    key = (tuple(ids), tuple(edges))
    if key not in _CACHE:
        _CACHE[key] = _dot_rows(ids, edges) or _py_rows(ids, edges)
    return _CACHE[key]


def crossings(rows, edges):
    """Number of crossing arrows between neighbouring rows (for tests)."""
    pos = {x: (r, k) for r, row in enumerate(rows) for k, x in enumerate(row)}
    es = [(pos[a], pos[b]) for a, b in edges if a in pos and b in pos and abs(pos[a][0] - pos[b][0]) == 1]
    n = 0
    for i in range(len(es)):
        for j in range(i + 1, len(es)):
            (a1, b1), (a2, b2) = sorted(es[i], key=lambda p: p[0]), sorted(es[j], key=lambda p: p[0])
            if a1[0] == a2[0] and (a1[1] - a2[1]) * (b1[1] - b2[1]) < 0:
                n += 1
    return n
