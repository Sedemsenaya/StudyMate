"""
Worked examples as plain math, one line per step, computed from the problem's own example input.
Each walker returns frames: {"math": "need = 9 − 2 = 7", "struct", "kind", "pointers", "vars", "changed"}.
Problems without a walker fall back to the traced run of the dataset's solution (leetcode.py).
"""
import ast
import math
import re


def parse_input(text):
    """'nums = [2,7,11,15], target = 9' -> {'nums': [2, 7, 11, 15], 'target': 9}"""
    text = text.replace("null", "None").replace("true", "True").replace("false", "False")
    parts = re.split(r",\s*(?=[A-Za-z_]\w*\s*=)", text)
    out = {}
    for p in parts:
        if "=" not in p:
            return None
        k, v = p.split("=", 1)
        try:
            out[k.strip()] = ast.literal_eval(v.strip())
        except Exception:
            return None
    return out


def F(math, struct=None, kind=None, pointers=None, vars=None, changed=None, **extra):
    f = {"math": math, "struct": struct, "kind": kind, "pointers": pointers or {},
         "vars": {k: str(v) for k, v in (vars or {}).items()}, "changed": changed or [], "ret": None}
    f.update(extra)
    return f


INF = "∞"


def _n(x):
    return ("+∞" if x > 0 else "−∞") if isinstance(x, float) and math.isinf(x) else str(x)


class _T:
    """A binary tree from LeetCode level order, with heap indices for drawing."""
    def __init__(self, level):
        from lc_draw import tree_nodes
        self.nodes = tree_nodes(level)
        self.val = {i: v for i, v in self.nodes}

    def left(self, i):
        return 2 * i + 1 if 2 * i + 1 in self.val else None

    def right(self, i):
        return 2 * i + 2 if 2 * i + 2 in self.val else None


def _d(d):
    return "{" + ", ".join(f"{k}: {v}" for k, v in d.items()) + "}"


# ---------------------------------------------------------------------------------------------- walkers

def two_sum(a):
    nums, t = a["nums"], a["target"]
    seen, out = {}, []
    for i, x in enumerate(nums):
        need = t - x
        if need in seen:
            out.append(F(f"need = {t} − {x} = {need}.  {need} was seen at index {seen[need]}  →  "
                         f"{need} + {x} = {t} ✓", nums, "array", {"i": i, "j": seen[need]},
                         {"seen": _d(seen), "answer": [seen[need], i]}, ["answer"]))
            return out
        out.append(F(f"need = {t} − {x} = {need}.  {need} not seen yet, so remember {x} at index {i}",
                     nums, "array", {"i": i}, {"seen": _d({**seen, x: i})}, ["seen"]))
        seen[x] = i
    return out


def valid_parentheses(a):
    s = a["s"]
    pair = {")": "(", "]": "[", "}": "{"}
    st, out = [], []
    for i, c in enumerate(s):
        if c in pair:
            top = st[-1] if st else None
            if top != pair[c]:
                out.append(F(f"'{c}' needs '{pair[c]}' on top, but the top is {top!r}  →  not valid",
                             list(s), "string", {"i": i}, {"stack": " ".join(st) or "empty"}))
                return out
            st.pop()
            out.append(F(f"'{c}' matches the top '{pair[c]}': pop it", list(s), "string", {"i": i},
                         {"stack": " ".join(st) or "empty"}, ["stack"]))
        else:
            st.append(c)
            out.append(F(f"'{c}' opens: push it", list(s), "string", {"i": i},
                         {"stack": " ".join(st)}, ["stack"]))
    out.append(F("stack is empty, every bracket was closed  →  valid ✓" if not st else
                 f"{len(st)} left open  →  not valid", list(s), "string", {}, {"stack": " ".join(st) or "empty"}))
    return out


def binary_search(a):
    nums, t = a["nums"], a["target"]
    l, r, out = 0, len(nums) - 1, []
    while l <= r:
        m = (l + r) // 2
        if nums[m] == t:
            out.append(F(f"mid = ({l} + {r}) ÷ 2 = {m}.  nums[{m}] = {nums[m]} = target  →  answer {m} ✓",
                         nums, "array", {"l": l, "r": r, "mid": m}, {"answer": m}, ["answer"]))
            return out
        if nums[m] < t:
            out.append(F(f"mid = ({l} + {r}) ÷ 2 = {m}.  {nums[m]} < {t}, so the answer is right of mid: "
                         f"l = {m + 1}", nums, "array", {"l": l, "r": r, "mid": m}, {"range left": r - m}))
            l = m + 1
        else:
            out.append(F(f"mid = ({l} + {r}) ÷ 2 = {m}.  {nums[m]} > {t}, so the answer is left of mid: "
                         f"r = {m - 1}", nums, "array", {"l": l, "r": r, "mid": m}, {"range left": m - l}))
            r = m - 1
    out.append(F(f"l = {l} > r = {r}: nothing left  →  -1", nums, "array", {}, {"answer": -1}))
    return out


def climbing_stairs(a):
    n = a["n"]
    w = {1: 1, 2: 2}
    out = [F("ways(1) = 1   (one 1-step)", vars={"ways(1)": 1}),
           F("ways(2) = 2   (1+1 or 2)", vars={"ways(1)": 1, "ways(2)": 2})]
    top = max(n, 6)
    for k in range(3, top + 1):
        w[k] = w[k - 1] + w[k - 2]
        tag = "  ← our answer" if k == n else ""
        out.append(F(f"ways({k}) = ways({k - 1}) + ways({k - 2}) = {w[k - 1]} + {w[k - 2]} = {w[k]}{tag}",
                     vars={f"ways({j})": w[j] for j in range(max(1, k - 3), k + 1)}, changed=[f"ways({k})"]))
    if n <= 2:
        out.insert(2, F(f"our n = {n}, so the answer is ways({n}) = {w[n]}; the rows below show the pattern",
                        vars={f"ways({n})": w[n]}))
    return out


def number_of_islands(a):
    g = [list(map(str, r)) for r in a["grid"]]
    R, C = len(g), len(g[0])
    names, out, count = "ABCDEFGHIJ", [], 0
    for r in range(R):
        for c in range(C):
            if g[r][c] != "1":
                continue
            count += 1
            lab, stack, size = names[(count - 1) % 10], [(r, c)], 0
            g[r][c] = lab
            while stack:
                y, x = stack.pop()
                size += 1
                for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    ny, nx = y + dy, x + dx
                    if 0 <= ny < R and 0 <= nx < C and g[ny][nx] == "1":
                        g[ny][nx] = lab
                        stack.append((ny, nx))
            out.append(F(f"cell ({r}, {c}) is new land  →  islands = {count - 1} + 1 = {count}. "
                         f"Flood fill marks its {size} cells as {lab}",
                         [row[:] for row in g], "grid", {}, {"islands": count, f"size of {lab}": size},
                         ["islands"]))
    out.append(F(f"no unmarked land left  →  answer = {count} ✓", [row[:] for row in g], "grid", {},
                 {"islands": count}))
    return out


def contains_duplicate(a):
    nums, seen, out = a["nums"], [], []
    for i, x in enumerate(nums):
        if x in seen:
            out.append(F(f"{x} is already in the set  →  duplicate ✓", nums, "array", {"i": i},
                         {"set": "{" + ", ".join(map(str, seen)) + "}"}))
            return out
        seen.append(x)
        out.append(F(f"{x} is new: add it", nums, "array", {"i": i}, {"set": "{" + ", ".join(map(str, seen)) + "}"},
                     ["set"]))
    out.append(F("no number was seen twice  →  false", nums, "array"))
    return out


def best_time(a):
    p, lo, best, out = a["prices"], None, 0, []
    for i, x in enumerate(p):
        if lo is None or x < lo:
            lo = x
            out.append(F(f"day {i}: price {x} is the new lowest buy price", p, "array", {"i": i},
                         {"lowest": lo, "best": best}, ["lowest"]))
        else:
            gain = x - lo
            if gain > best:
                best = gain
            out.append(F(f"day {i}: sell at {x}: {x} − {lo} = {gain}" + ("  ← best so far" if gain == best and gain else ""),
                         p, "array", {"i": i}, {"lowest": lo, "best": best}, ["best"] if gain == best else []))
    out.append(F(f"answer = {best}", p, "array", {}, {"best": best}))
    return out


def house_robber(a):
    m, out = a["nums"], []
    prev2, prev1 = 0, 0
    for i, x in enumerate(m):
        take = prev2 + x
        cur = max(prev1, take)
        out.append(F(f"house {i} (${x}): max(skip = {prev1}, rob = {prev2} + {x} = {take}) = {cur}", m, "array",
                     {"i": i}, {"best": cur}, ["best"]))
        prev2, prev1 = prev1, cur
    out.append(F(f"answer = {prev1}", m, "array", {}, {"best": prev1}))
    return out


def maximum_subarray(a):
    m, out = a["nums"], []
    cur, best = None, None
    for i, x in enumerate(m):
        if cur is None or cur < 0:
            txt = f"{x}: the running sum {cur} is negative, so start fresh: {x}" if cur is not None else f"start: {x}"
            cur = x
        else:
            txt = f"{x}: {cur} + {x} = {cur + x}"
            cur = cur + x
        best = cur if best is None else max(best, cur)
        out.append(F(txt + (f"   best = {best}"), m, "array", {"i": i}, {"sum": cur, "best": best}, ["sum"]))
    out.append(F(f"answer = {best}", m, "array", {}, {"best": best}))
    return out


def single_number(a):
    m, acc, out = a["nums"], 0, []
    for i, x in enumerate(m):
        out.append(F(f"{acc} XOR {x} = {acc ^ x}   (in bits: {acc:04b} XOR {x:04b} = {acc ^ x:04b})", m, "array",
                     {"i": i}, {"xor": acc ^ x}, ["xor"]))
        acc ^= x
    out.append(F(f"pairs cancelled  →  answer = {acc}", m, "array", {}, {"xor": acc}))
    return out


def missing_number(a):
    m = a["nums"]
    n = len(m)
    full, have = n * (n + 1) // 2, sum(m)
    return [F(f"n = {n}, so 0 + 1 + … + {n} = {n} × {n + 1} ÷ 2 = {full}", m, "array"),
            F(f"sum of nums = {' + '.join(map(str, m))} = {have}", m, "array"),
            F(f"missing = {full} − {have} = {full - have} ✓", m, "array", {}, {"answer": full - have}, ["answer"])]


def _old_reverse(a):
    vals = a["head"]
    done, rest, out = [], list(vals), []
    out.append(F("prev = empty, curr = " + (" → ".join(map(str, rest)) or "empty"), {"ll": rest}, "ll", {},
                 {"reversed (prev)": "empty", "still to do": " → ".join(map(str, rest))}))
    while rest:
        x = rest.pop(0)
        done.insert(0, x)
        out.append(F(f"take {x}: point it back at the reversed part  →  prev = " + " → ".join(map(str, done)),
                     {"ll": done + rest}, "ll", {}, {"reversed (prev)": " → ".join(map(str, done)),
                                                     "still to do": " → ".join(map(str, rest)) or "empty"},
                     ["reversed (prev)"]))
    out.append(F("curr is empty, so prev is the new head: " + " → ".join(map(str, done)) + " ✓", {"ll": done}, "ll"))
    return out


def _old_max_depth(a):
    t = a["root"]
    out = []
    depth = {}

    def d(i):
        if i >= len(t) or t[i] is None:
            return 0
        l, r = d(2 * i + 1), d(2 * i + 2)
        depth[i] = 1 + max(l, r)
        out.append(F(f"node {t[i]}: 1 + max({l}, {r}) = {depth[i]}", {"tree": t}, "tree", {},
                     {f"depth({t[i]})": depth[i]}, [f"depth({t[i]})"]))
        return depth[i]
    # only for trees given as a full heap layout (no skipped children); else let the trace handle it
    if any(t[i] is None and any(x is not None for x in t[2 * i + 1:2 * i + 3]) for i in range(len(t))):
        return None
    ans = d(0)
    out.append(F(f"the root's depth is the answer: {ans} ✓", {"tree": t}, "tree", {}, {"answer": ans}))
    return out


def coin_change(a):
    coins, amt = sorted(a["coins"]), a["amount"]
    INF = float("inf")
    f = [0] + [INF] * amt
    out = [F("f(a) = fewest coins for amount a.   f(0) = 0", vars={"f(0)": 0})]
    for x in range(1, amt + 1):
        opts = [(c, f[x - c] + 1) for c in coins if c <= x and f[x - c] < INF]
        if opts:
            c, v = min(opts, key=lambda o: o[1])
            f[x] = v
            parts = ", ".join(f"1+f({x - cc})" for cc, _ in opts)
            nums_ = ", ".join(str(vv) for _, vv in opts)
            out.append(F(f"f({x}) = min({parts}) = min({nums_}) = {v}   (last coin {c})",
                         vars={f"f({j})": f[j] for j in range(max(0, x - 4), x + 1)}, changed=[f"f({x})"]))
        else:
            out.append(F(f"f({x}): no coin fits  →  impossible"))
    if len(out) > 12:
        out = out[:4] + [F("… the same rule for every amount …")] + out[-6:]
    if f[amt] < INF:
        coins_used, x = [], amt
        while x:
            c = min((c for c in coins if c <= x and f[x - c] == f[x] - 1), default=None)
            if c is None:
                break
            coins_used.append(c)
            x -= c
        out.append(F(f"answer = {f[amt]}:  {amt} = {' + '.join(map(str, coins_used))} ✓", vars={"answer": f[amt]}))
    else:
        out.append(F(f"f({amt}) is impossible  →  -1", vars={"answer": -1}))
    return out


# ---------------------------------------------------------------------------------------------- trees

def validate_bst(a):
    t = _T(a["root"])
    out, labels, good, bad = [], {}, [], []
    out.append(F("Rule: every node needs  low < node < high.  The root starts with no limits: −∞ < root < +∞",
                 t.nodes, "tree"))

    def go(i, lo, hi, how):
        if i is None:
            return True
        v = t.val[i]
        ok = (lo < v) and (v < hi)
        labels[i] = f"{_n(lo)} < {v} < {_n(hi)}"
        (good if ok else bad).append(i)
        out.append(F(f"{how}{_n(lo)} < {v} < {_n(hi)}   " + ("✓ valid" if ok else "✗ Invalid!"),
                     t.nodes, "tree", labels=dict(labels), good=list(good), bad=list(bad), hl=[i]))
        if not ok:
            return False
        return go(t.left(i), lo, v, f"left of {v}: new upper limit {v}.  ") and \
            go(t.right(i), v, hi, f"right of {v}: new lower limit {v}.  ")

    ok = go(0, -math.inf, math.inf, "root: ") if t.nodes else True
    out.append(F("every node is inside its range  →  answer = true ✓" if ok else
                 "one node breaks its range  →  answer = false", t.nodes, "tree", labels=dict(labels),
                 good=list(good), bad=list(bad)))
    return out


def max_depth(a):
    t = _T(a["root"])
    out, labels, done = [], {}, []

    def d(i):
        if i is None:
            return 0
        l, r = d(t.left(i)), d(t.right(i))
        labels[i] = f"depth {1 + max(l, r)}"
        done.append(i)
        out.append(F(f"node {t.val[i]}: 1 + max({l}, {r}) = {1 + max(l, r)}", t.nodes, "tree",
                     labels=dict(labels), good=list(done), hl=[i]))
        return 1 + max(l, r)
    ans = d(0) if t.nodes else 0
    out.append(F(f"the root's depth is the answer: {ans} ✓", t.nodes, "tree", labels=dict(labels), good=list(done)))
    return out[:15]


def invert_tree(a):
    level = a["root"]
    t = _T(level)
    val = dict(t.val)
    out = [F("Mirror = swap the two children of every node", [[i, v] for i, v in val.items()], "tree")]

    def sub(i):                         # all heap indices under i (including i)
        res, q = [], [i]
        while q:
            x = q.pop()
            if x in val:
                res.append(x)
                q += [2 * x + 1, 2 * x + 2]
        return res

    def swap(i):
        if i not in val:
            return
        li, ri = 2 * i + 1, 2 * i + 2
        lv = {k: val[k] for k in sub(li)} if li in val else {}
        rv = {k: val[k] for k in sub(ri)} if ri in val else {}
        for k in list(lv) + list(rv):
            val.pop(k, None)

        def move(tree, frm, to):
            res = {}
            for k, v in tree.items():           # re-base the subtree from index frm to index to
                path, x = [], k
                while x != frm:
                    path.append(x)
                    x = (x - 1) // 2
                y = to
                for p in reversed(path):
                    y = 2 * y + (1 if p % 2 == 1 else 2)
                res[y] = v
            return res
        val.update(move(lv, li, ri))
        val.update(move(rv, ri, li))
        a_ = lv.get(li, "empty")
        b_ = rv.get(ri, "empty")
        out.append(F(f"node {val[i]}: swap its children {a_} and {b_}", [[k, v] for k, v in sorted(val.items())],
                     "tree", hl=[i]))
        swap(2 * i + 1)
        swap(2 * i + 2)
    swap(0)
    out.append(F("every node swapped  →  the mirror image ✓", [[k, v] for k, v in sorted(val.items())], "tree"))
    return out[:15]


# ---------------------------------------------------------------------------------------------- linked lists

def linked_list_cycle(a):
    vals, pos = a["head"], a.get("pos", -1)
    n = len(vals)
    if n == 0:
        return [F("empty list  →  no cycle", [], "lls")]
    nxt = lambda i: (i + 1 if i + 1 < n else (pos if pos >= 0 else None))
    row = lambda s, f_: [{"name": "", "vals": vals, "ptrs": {k: v for k, v in (("S", s), ("F", f_)) if v is not None},
                          "cycle": pos if pos >= 0 else None}]
    s = f = 0
    out = [F("Slow S moves 1 node, fast F moves 2 nodes. Start: S = F = node 0" +
             (f"  (the tail links back to node {pos})" if pos >= 0 else ""), row(s, f), "lls")]
    for step in range(1, 2 * n + 2):
        s = nxt(s)
        f = nxt(f) if f is not None else None
        f = nxt(f) if f is not None else None
        if f is None or s is None:
            out.append(F(f"move {step}: F ran off the end  →  no cycle, answer = false", row(s, None), "lls"))
            return out
        gap = (f - s) % n
        if s == f:
            out.append(F(f"move {step}: S = node {s}, F = node {f}: they meet  →  cycle, answer = true ✓",
                         row(s, f), "lls", vars={"S": s, "F": f}))
            return out
        out.append(F(f"move {step}: S → node {s} (value {vals[s]}), F → node {f} (value {vals[f]})",
                     row(s, f), "lls", vars={"S": s, "F": f}))
    return out


def reverse_linked_list(a):
    vals = a["head"]
    done, rest, out = [], list(vals), []
    rows = lambda: [{"name": "prev", "vals": list(done)}, {"name": "curr", "vals": list(rest),
                                                          "ptrs": {"curr": 0} if rest else {}}]
    out.append(F("prev = empty, curr = the whole list", rows(), "lls"))
    while rest:
        x = rest.pop(0)
        done.insert(0, x)
        out.append(F(f"take {x}: point {x} back at prev  →  prev = " + " → ".join(map(str, done)), rows(), "lls"))
    out.append(F("curr is empty, so prev is the new head: " + " → ".join(map(str, done)) + " ✓", rows(), "lls"))
    return out


def merge_two_lists(a):
    l1, l2 = list(a["list1"]), list(a["list2"])
    i = j = 0
    res, out = [], []
    rows = lambda: [{"name": "list1", "vals": l1, "ptrs": {"i": i} if i < len(l1) else {}},
                    {"name": "list2", "vals": l2, "ptrs": {"j": j} if j < len(l2) else {}},
                    {"name": "merged", "vals": list(res)}]
    out.append(F("Always take the smaller of the two front numbers", rows(), "lls"))
    while i < len(l1) and j < len(l2):
        if l1[i] <= l2[j]:
            res.append(l1[i])
            msg = f"{l1[i]} ≤ {l2[j]}  →  take {l1[i]} from list1"
            i += 1
        else:
            res.append(l2[j])
            msg = f"{l2[j]} < {l1[i]}  →  take {l2[j]} from list2"
            j += 1
        out.append(F(msg, rows(), "lls"))
    if i < len(l1) or j < len(l2):
        rest = l1[i:] or l2[j:]
        res += rest
        i, j = len(l1), len(l2)
        out.append(F(f"one list is empty: add the rest {rest}", rows(), "lls"))
    out.append(F("merged = " + " → ".join(map(str, res)) + " ✓", rows(), "lls"))
    return out[:15]


def remove_nth(a):
    vals, n = a["head"], a["n"]
    L = len(vals)
    k = L - n
    out = [F(f"length L = {L}. Node {n} from the end = node L − n = {L} − {n} = {k} from the start (counting from 0)",
             [{"name": "", "vals": vals, "ptrs": {"remove": k}}], "lls")]
    out.append(F(f"one pass: move 'fast' {n} nodes ahead, then move both until fast hits the end. The gap stays {n}.",
                 [{"name": "", "vals": vals, "ptrs": {"slow": 0, "fast": n}}], "lls"))
    if k > 0:
        out.append(F(f"slow stops at node {k - 1}, just before the one to remove: point it past node {k}",
                     [{"name": "", "vals": vals, "ptrs": {"slow": k - 1, "fast": L - 1}}], "lls"))
    res = vals[:k] + vals[k + 1:]
    out.append(F("answer = " + (" → ".join(map(str, res)) or "empty") + " ✓", [{"name": "", "vals": res}], "lls"))
    return out


# ---------------------------------------------------------------------------------------------- boards and tables

def n_queens(a):
    n = a["n"]
    out, queens, sols = [], [], []
    out.append(F(f"One queen per row. Two queens attack when: same column c, same r − c, or same r + c",
                 n, "board", queens=[]))
    budget = [14]

    def place(r):
        if r == n:
            sols.append(list(queens))
            if len(sols) == 1:
                out.append(F(f"all {n} rows filled  →  solution 1: columns {[c for _, c in queens]} ✓", n, "board",
                             queens=[list(q) for q in queens], good=[]))
            return
        for c in range(n):
            hit = next(((qr, qc) for qr, qc in queens if qc == c or qr - qc == r - c or qr + qc == r + c), None)
            if hit and budget[0] > 0 and not sols:
                qr, qc = hit
                why = (f"same column {c}" if qc == c else
                       f"same r − c: {qr} − {qc} = {r} − {c} = {r - c}" if qr - qc == r - c else
                       f"same r + c: {qr} + {qc} = {r} + {c} = {r + c}")
                out.append(F(f"row {r}, col {c}: attacked by queen ({qr}, {qc}), {why}  ✗", n, "board",
                             queens=[list(q) for q in queens], bad=[[r, c]], hl=[[qr, qc]]))
                budget[0] -= 1
                continue
            if hit:
                continue
            queens.append((r, c))
            if budget[0] > 0 and not sols:
                out.append(F(f"row {r}, col {c}: safe, place a queen", n, "board", queens=[list(q) for q in queens],
                             hl=[[r, c]]))
                budget[0] -= 1
            place(r + 1)
            queens.pop()
            if budget[0] > 0 and not sols and r + 1 < n:
                out.append(F(f"row {r + 1} had no safe column  →  take back the queen at ({r}, {c})", n, "board",
                             queens=[list(q) for q in queens], bad=[[r, c]]))
                budget[0] -= 1

    place(0)
    if len(sols) > 1:
        out.append(F(f"searching on finds {len(sols)} solutions in all  →  answer has {len(sols)} boards ✓", n,
                     "board", queens=[list(q) for q in sols[1]]))
    return out[:16]


def unique_paths(a):
    m, n = a["m"], a["n"]
    t = [[None] * n for _ in range(m)]
    out = []
    head = {"rows": list(range(m)), "cols": list(range(n))}
    for c in range(n):
        t[0][c] = 1
    for r in range(m):
        t[r][0] = 1
    out.append(F("top row and left column: only 1 way (all right, or all down)", [row[:] for row in t], "table",
                 header=head))
    shown = 0
    for r in range(1, m):
        for c in range(1, n):
            t[r][c] = t[r - 1][c] + t[r][c - 1]
            if shown < 6 or (r, c) == (m - 1, n - 1):
                out.append(F(f"paths({r},{c}) = from above + from the left = {t[r - 1][c]} + {t[r][c - 1]} = {t[r][c]}",
                             [row[:] for row in t], "table", header=head, hl=[[r, c]], refs=[[r - 1, c], [r, c - 1]]))
                shown += 1
    out.append(F(f"answer = paths({m - 1},{n - 1}) = {t[m - 1][n - 1]} ✓  (check: C({m + n - 2}, {m - 1}) = "
                 f"{math.comb(m + n - 2, m - 1)})", [row[:] for row in t], "table", header=head, hl=[[m - 1, n - 1]]))
    return out


def lcs(a):
    x, y = a["text1"], a["text2"]
    m, n = len(x), len(y)
    if m > 10 or n > 10:
        return None
    t = [[0] * (n + 1) for _ in range(m + 1)]
    head = {"rows": [""] + list(x), "cols": [""] + list(y)}
    out = [F("L(i, j) = longest common part of the first i letters and the first j letters. Row 0 and column 0 are 0",
             [row[:] for row in t], "table", header=head)]
    for i in range(1, m + 1):
        for j in range(1, n + 1):
            if x[i - 1] == y[j - 1]:
                t[i][j] = t[i - 1][j - 1] + 1
                out.append(F(f"'{x[i - 1]}' = '{y[j - 1]}': L({i},{j}) = L({i - 1},{j - 1}) + 1 = {t[i - 1][j - 1]} + 1 = "
                             f"{t[i][j]}", [row[:] for row in t], "table", header=head, hl=[[i, j]],
                             refs=[[i - 1, j - 1]]))
            else:
                t[i][j] = max(t[i - 1][j], t[i][j - 1])
    out.append(F(f"other cells: max(above, left) when the letters differ. answer = L({m},{n}) = {t[m][n]} ✓",
                 [row[:] for row in t], "table", header=head, hl=[[m, n]]))
    return out[:15]


def stock_cooldown(a):
    p = a["prices"]
    hold, sold, rest = -p[0], -math.inf, 0
    rows = [[0, p[0], hold, "−∞", rest]]
    head = {"cols": ["day", "price", "hold", "sold", "rest"]}
    out = [F(f"day 0: hold = −{p[0]} = {hold} (buy), sold = −∞ (nothing to sell), rest = 0", [r[:] for r in rows],
             "table", header=head, hl=[[0, 2]])]
    for d in range(1, len(p)):
        h2 = max(hold, rest - p[d])
        s2 = hold + p[d]
        r2 = max(rest, sold)
        out.append(F(f"day {d}: hold = max({hold}, {rest} − {p[d]}) = {h2};  sold = {hold} + {p[d]} = {s2};  "
                     f"rest = max({rest}, {_n(sold)}) = {r2}", [r[:] for r in rows] + [[d, p[d], h2, s2, r2]],
                     "table", header=head, hl=[[d, 2], [d, 3], [d, 4]], refs=[[d - 1, 2], [d - 1, 4]]))
        hold, sold, rest = h2, s2, r2
        rows.append([d, p[d], hold, sold, rest])
    ans = max(sold, rest)
    out.append(F(f"answer = max(sold, rest) on the last day = max({_n(sold)}, {rest}) = {ans} ✓", rows, "table",
                 header=head, hl=[[len(p) - 1, 3 if sold >= rest else 4]]))
    return out[:15]


def container_water(a):
    h = a["height"]
    l, r, best, out = 0, len(h) - 1, 0, []
    while l < r and len(out) < 12:
        area = (r - l) * min(h[l], h[r])
        best = max(best, area)
        move = "l" if h[l] < h[r] else "r"
        out.append(F(f"area = ({r} − {l}) × min({h[l]}, {h[r]}) = {r - l} × {min(h[l], h[r])} = {area}"
                     f"{'  ← best' if area == best else ''}.  Move the shorter wall ({move})", h, "array",
                     {"l": l, "r": r}, {"best": best}, ["best"] if area == best else []))
        if move == "l":
            l += 1
        else:
            r -= 1
    while l < r:
        best = max(best, (r - l) * min(h[l], h[r]))
        if h[l] < h[r]:
            l += 1
        else:
            r -= 1
    out.append(F(f"pointers met  →  answer = {best} ✓", h, "array", {}, {"best": best}))
    return out


def daily_temperatures(a):
    t = a["temperatures"]
    ans, st, out = [0] * len(t), [], []
    for i, x in enumerate(t):
        popped = []
        while st and t[st[-1]] < x:
            j = st.pop()
            ans[j] = i - j
            popped.append(f"day {j} ({t[j]}°) waits {i} − {j} = {i - j}")
        st.append(i)
        msg = f"day {i}: {x}°. " + ("; ".join(popped) if popped else "nothing colder is waiting") + \
              ". Waiting: " + (", ".join(str(t[k]) for k in st))
        out.append(F(msg, t, "array", {"i": i}, {"answer": ans}, ["answer"] if popped else []))
    out.append(F(f"days still waiting never get warmer: 0.  answer = {ans} ✓", t, "array", {}, {"answer": ans}))
    if len(out) > 14:
        out = out[:12] + out[-2:]
    return out


def rotate_image(a):
    g = [row[:] for row in a["matrix"]]
    n = len(g)
    out = [F("Rotate 90° clockwise: cell (r, c) goes to (c, n − 1 − r). Do it as two flips.", [r[:] for r in g],
             "table")]
    for r in range(n):
        for c in range(r + 1, n):
            g[r][c], g[c][r] = g[c][r], g[r][c]
    out.append(F("1. transpose: swap (r, c) with (c, r) across the diagonal", [r[:] for r in g], "table",
                 hl=[[i, i] for i in range(n)]))
    for row in g:
        row.reverse()
    out.append(F(f"2. reverse each row  →  answer ✓ (e.g. corner (0, 0) moved to (0, {n - 1}))", [r[:] for r in g],
                 "table", hl=[[0, n - 1]]))
    return out


def three_sum(a):
    nums = sorted(a["nums"])
    out, res = [F(f"sort: {nums}. For each a, find b + c = −a with two pointers", nums, "array")], []
    for i, x in enumerate(nums):
        if i and x == nums[i - 1]:
            continue
        if x > 0:
            out.append(F(f"a = {x} > 0: everything after is positive too, stop", nums, "array", {"i": i}))
            break
        l, r = i + 1, len(nums) - 1
        while l < r and len(out) < 14:
            t = x + nums[l] + nums[r]
            if t == 0:
                res.append([x, nums[l], nums[r]])
                out.append(F(f"{x} + {nums[l]} + {nums[r]} = 0 ✓  →  keep [{x}, {nums[l]}, {nums[r]}]", nums, "array",
                             {"i": i, "l": l, "r": r}, {"found": res}, ["found"]))
                l += 1
                while l < r and nums[l] == nums[l - 1]:
                    l += 1
            elif t < 0:
                out.append(F(f"{x} + {nums[l]} + {nums[r]} = {t} < 0: too small, move l right", nums, "array",
                             {"i": i, "l": l, "r": r}, {"found": res}))
                l += 1
            else:
                out.append(F(f"{x} + {nums[l]} + {nums[r]} = {t} > 0: too big, move r left", nums, "array",
                             {"i": i, "l": l, "r": r}, {"found": res}))
                r -= 1
    out.append(F(f"answer = {res} ✓", nums, "array", {}, {"found": res}))
    return out


def two_sum_sorted(a):
    nums, t = a["numbers"], a["target"]
    l, r, out = 0, len(nums) - 1, []
    while l < r:
        s_ = nums[l] + nums[r]
        if s_ == t:
            out.append(F(f"{nums[l]} + {nums[r]} = {t} ✓  →  answer [{l + 1}, {r + 1}] (1-based)", nums, "array",
                         {"l": l, "r": r}))
            return out
        out.append(F(f"{nums[l]} + {nums[r]} = {s_} {'<' if s_ < t else '>'} {t}: move {'l right' if s_ < t else 'r left'}",
                     nums, "array", {"l": l, "r": r}))
        if s_ < t:
            l += 1
        else:
            r -= 1
    return out


def product_except_self(a):
    n_ = a["nums"]
    k = len(n_)
    left, right = [1] * k, [1] * k
    for i in range(1, k):
        left[i] = left[i - 1] * n_[i - 1]
    for i in range(k - 2, -1, -1):
        right[i] = right[i + 1] * n_[i + 1]
    out = [F("answer[i] = (product of everything left of i) × (product of everything right of i)", n_, "array")]
    out.append(F("left products: " + ", ".join(str(x) for x in left), n_, "array", vars={"left": left}))
    out.append(F("right products: " + ", ".join(str(x) for x in right), n_, "array", vars={"left": left, "right": right}))
    for i in range(k):
        out.append(F(f"answer[{i}] = {left[i]} × {right[i]} = {left[i] * right[i]}", n_, "array", {"i": i},
                     {"left": left[i], "right": right[i]}))
    out.append(F(f"answer = {[l * r for l, r in zip(left, right)]} ✓ (no division needed)", n_, "array"))
    return out[:14]


def merge_intervals(a):
    iv = sorted(a["intervals"])
    out = [F(f"sort by start: {iv}", vars={"merged": []})]
    res = []
    for s_, e in iv:
        if res and s_ <= res[-1][1]:
            old = list(res[-1])
            res[-1][1] = max(res[-1][1], e)
            out.append(F(f"[{s_},{e}]: {s_} ≤ {old[1]} overlaps  →  merge into [{res[-1][0]},{res[-1][1]}]",
                         vars={"merged": res}, changed=["merged"]))
        else:
            res.append([s_, e])
            out.append(F(f"[{s_},{e}]: " + (f"{s_} > {res[-2][1]}, no overlap" if len(res) > 1 else "first one") +
                         "  →  start a new interval", vars={"merged": res}, changed=["merged"]))
    out.append(F(f"answer = {res} ✓", vars={"merged": res}))
    return out


def jump_game(a):
    nums, reach, out = a["nums"], 0, []
    for i, x in enumerate(nums):
        if i > reach:
            out.append(F(f"index {i} > reach {reach}: can't get here  →  answer = false", nums, "array", {"i": i},
                         {"reach": reach}, bad=[i]))
            return out
        new = max(reach, i + x)
        out.append(F(f"index {i}: reach = max({reach}, {i} + {x}) = {new}", nums, "array", {"i": i}, {"reach": new},
                     ["reach"] if new != reach else []))
        reach = new
        if reach >= len(nums) - 1:
            out.append(F(f"reach {reach} ≥ last index {len(nums) - 1}  →  answer = true ✓", nums, "array", {"i": i},
                         {"reach": reach}))
            return out
    return out


def min_cost_stairs(a):
    c = a["cost"]
    b = [0] * (len(c) + 1)
    out = [F("best(i) = cheapest way to stand on step i.  best(0) = best(1) = 0 (start on either)", c, "array")]
    for i in range(2, len(c) + 1):
        b[i] = min(b[i - 1] + c[i - 1], b[i - 2] + c[i - 2])
        out.append(F(f"best({i}) = min(best({i - 1}) + {c[i - 1]}, best({i - 2}) + {c[i - 2]}) = "
                     f"min({b[i - 1] + c[i - 1]}, {b[i - 2] + c[i - 2]}) = {b[i]}", c, "array",
                     {"i": min(i, len(c) - 1)}, {f"best({i})": b[i]}))
    out.append(F(f"the top is step {len(c)}: answer = {b[-1]} ✓", c, "array"))
    if len(out) > 14:
        out = out[:6] + [F("… the same rule for each step …", c, "array")] + out[-6:]
    return out


WALKERS = {
    "reverse-linked-list": reverse_linked_list, "maximum-depth-of-binary-tree": max_depth,
    "coin-change": coin_change, "validate-binary-search-tree": validate_bst,
    "invert-binary-tree": invert_tree, "linked-list-cycle": linked_list_cycle,
    "merge-two-sorted-lists": merge_two_lists, "remove-nth-node-from-end-of-list": remove_nth,
    "n-queens": n_queens, "unique-paths": unique_paths, "longest-common-subsequence": lcs,
    "best-time-to-buy-and-sell-stock-with-cooldown": stock_cooldown, "container-with-most-water": container_water,
    "daily-temperatures": daily_temperatures, "rotate-image": rotate_image, "3sum": three_sum,
    "two-sum-ii-input-array-is-sorted": two_sum_sorted, "product-of-array-except-self": product_except_self,
    "merge-intervals": merge_intervals, "jump-game": jump_game, "min-cost-climbing-stairs": min_cost_stairs,
    "two-sum": two_sum, "valid-parentheses": valid_parentheses, "binary-search": binary_search,
    "climbing-stairs": climbing_stairs, "number-of-islands": number_of_islands,
    "contains-duplicate": contains_duplicate, "best-time-to-buy-and-sell-stock": best_time,
    "house-robber": house_robber, "maximum-subarray": maximum_subarray, "single-number": single_number,
    "missing-number": missing_number,
}


def walk(slug, input_text):
    fn = WALKERS.get(slug)
    if not fn:
        return None
    a = parse_input(input_text)
    if a is None:
        return None
    try:
        return fn(a)
    except Exception:
        return None
