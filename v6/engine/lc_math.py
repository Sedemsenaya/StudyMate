"""
Worked examples as plain math, one line per step, computed from the problem's own example input.
Each walker returns frames: {"math": "need = 9 − 2 = 7", "struct", "kind", "pointers", "vars", "changed"}.
Problems without a walker fall back to the traced run of the dataset's solution (leetcode.py).
"""
import ast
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


def F(math, struct=None, kind=None, pointers=None, vars=None, changed=None):
    return {"math": math, "struct": struct, "kind": kind, "pointers": pointers or {},
            "vars": {k: str(v) for k, v in (vars or {}).items()}, "changed": changed or [], "ret": None}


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


def reverse_linked_list(a):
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


def max_depth(a):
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


WALKERS = {
    "reverse-linked-list": reverse_linked_list, "maximum-depth-of-binary-tree": max_depth,
    "coin-change": coin_change,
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
