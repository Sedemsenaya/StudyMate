"""
StudyMate - LaTeX drawings, part 2 (drawn as strokes like part 1; every number computed by the engine).

Physics / eng   series_parallel [network: {"series": [...]} / {"parallel": [...]} of {"R": 100}, voltage]
                  (R_eq, current and voltage of every resistor)
                cantilever [length, loads: [{P, at}], udl]  (fixed-end reaction and moment, shear, bending moment)
                truss [nodes {A: [x, y]}, members [[A, B]], pin, roller, loads [{at, fx, fy}]]  (member forces:
                  tension / compression, method of joints solved as one linear system)
                bode [G "10/(s+1)", w_range]  (magnitude dB, phase, gain crossover, phase margin)
Chemistry       mo_diagram [molecule "O2", charge]  (electrons filled, bond order, para/diamagnetic)
                mole_calc [equation, given: {formula: grams}, find]  (equation balanced if needed, molar
                  masses, mole ratio, grams of product; limiting reagent with two givens)
CS / eng        logic_circuit [expression "(A AND B) OR NOT C"]  (gates drawn, truth table computed)
Statistics      chi_square [observed [[...]], rows, cols]  (expected counts, chi-square, df, p)
                t_test [a, b | mean1, sd1, n1, mean2, sd2, n2, alpha]  (Welch t, df, p, decision)
                anova [groups {name: [values]}]  (SS, df, MS, F, p table, group means)
Maths           linear_programming [objective [c1, c2], maximize, constraints [[a1, a2, b]]]  (feasible region,
                  corner points, optimum)
                surface_3d [expr "x^2 - y^2", x_range, y_range]   polar_plot [expr "1 + cos(t)"]
Accounting      inventory_methods [beginning [units, cost], purchases [[units, cost]], sold]  (FIFO, LIFO,
                  weighted average: COGS and ending inventory)
                trial_balance [accounts [[name, debit, credit]]]  (totals, balanced?)
                budget_variance [items [[name, budget, actual, "revenue"|"expense"]]]  (variance, %, F/U)
Business        bcg_matrix [products [[name, relative share, growth %, revenue]]]  (quadrant of each)
                decision_ev [tree {decision / chance nodes with p and payoff}]  (expected values rolled back,
                  best choice)
                porter_five [forces {rivalry: "high", ...}]  (industry attractiveness)
Finance         time_value [kind fv|pv|annuity_fv|annuity_pv, amount, rate, n]  (formula with numbers + timeline)
"""
import math
import re

from latex_engine import esc
from latexlib import GALLERY, balance_check, money, num, pairs, register, stage_counts  # noqa: F401


# ======================================================================== physics / engineering

def _rnet(node, k=[0]):
    """Normalise a network: R values, names R1, R2 ... -> {"kind", "R", "name"} or series/parallel lists."""
    if isinstance(node, (int, float, str)):
        node = {"R": node}
    if "series" in node or "parallel" in node:
        kind = "series" if "series" in node else "parallel"
        return {"kind": kind, "items": [_rnet(x, k) for x in node[kind][:5]]}
    k[0] += 1
    return {"kind": "R", "R": num(node.get("R", node.get("value")), 100), "name": node.get("name") or f"R{k[0]}"}


def _req(n):
    if n["kind"] == "R":
        return n["R"]
    vals = [_req(x) for x in n["items"]]
    return sum(vals) if n["kind"] == "series" else (1 / sum(1 / v for v in vals) if all(vals) else 0)


def _solve_net(n, V, I, out):
    """Voltage V across and current I through node n -> every resistor's V and I."""
    n["V"], n["I"] = V, I
    if n["kind"] == "R":
        out.append(n)
    elif n["kind"] == "series":
        for x in n["items"]:
            r = _req(x)
            _solve_net(x, I * r, I, out)
    else:
        for x in n["items"]:
            r = _req(x)
            _solve_net(x, V, V / r if r else 0, out)


def _layout(n, x, y, cmds):
    """Draw n from (x, y) to the right; returns (width, depth below y)."""
    if n["kind"] == "R":
        cmds.append(rf"\draw ({x},{y}) to[R, l={{${esc(n['name'])}$}}, a={{\SI{{{n['R']:g}}}{{\ohm}}}}] ({x + 2.6},{y});")
        return 2.6, 0.9
    if n["kind"] == "series":
        cx, depth = x, 0.9
        for i, it in enumerate(n["items"]):
            w, d = _layout(it, cx, y, cmds)
            cx += w
            depth = max(depth, d)
            if i < len(n["items"]) - 1:
                cmds.append(rf"\draw ({cx},{y}) -- ({cx + 0.6},{y});")
                cx += 0.6
        return cx - x, depth
    # parallel: branches stacked downwards between two vertical rails
    sizes, ys, cy = [], [], y
    probe = []
    for it in n["items"]:
        w, d = _layout(it, 0, 0, probe)
        sizes.append((w, d))
    W = max(w for w, _ in sizes) + 1.2
    for (w, d), it in zip(sizes, n["items"]):
        ys.append(cy)
        _layout(it, x + 0.6 + (W - 1.2 - w) / 2, cy, cmds)
        cmds.append(rf"\draw ({x},{cy}) -- ({x + 0.6 + (W - 1.2 - w) / 2},{cy});")
        cmds.append(rf"\draw ({x + 0.6 + (W - 1.2 - w) / 2 + w},{cy}) -- ({x + W},{cy});")
        cy -= d + 1.3
    cmds.append(rf"\draw ({x},{y}) to[short, *-] ({x},{ys[-1]});")
    cmds.append(rf"\draw ({x + W},{y}) to[short, *-] ({x + W},{ys[-1]});")
    return W, y - ys[-1] + sizes[-1][1]


def spec_series_parallel(v):
    net = v.get("network") or {"series": [{"R": 100}, {"parallel": [{"R": 200}, {"R": 300}]}]}
    net = _rnet(net, [0])
    V = num(v.get("voltage"), 12)
    R = _req(net)
    I = V / R if R else 0
    rs = []
    _solve_net(net, V, I, rs)
    cmds = []
    W, D = _layout(net, 0, 0, cmds)
    yb = -D - 1.2
    cmds.append(rf"\draw ({W},0) -- ({W + 0.8},0) -- ({W + 0.8},{yb}) to[short, i={{\SI{{{I:.3g}}}{{\ampere}}}}] (-0.8,{yb})"
                rf" to[battery1, l={{\SI{{{V:g}}}{{\volt}}}}] (-0.8,0) -- (0,0);")
    circ = r"\begin{circuitikz}[european resistors, font=\Large, scale=1.15, transform shape]" + " ".join(cmds) + r"\end{circuitikz}"
    tab = (r"\Large\begin{tabular}{lrrr}\hline \textbf{} & $R$ (\si{\ohm}) & $V$ (\si{\volt}) & $I$ (\si{\ampere}) \\ \hline "
           + " ".join(rf"{esc(r['name'])} & {r['R']:g} & {r['V']:.3g} & {r['I']:.3g} \\" for r in rs)
           + rf"\hline total & {R:.4g} & {V:g} & {I:.3g} \\ \hline\end{{tabular}}")
    return {"stages": [circ, circ + r"\hspace{1.2cm}\raisebox{1cm}{" + tab + "}"], "pkgs": ["siunitx", "circuitikz"],
            "caption": f"R_eq = {R:.4g} Ω (series add, parallel: 1/R = Σ 1/Rᵢ); I = {V:g} / {R:.4g} = {I:.4g} A",
            "fallback": {"type": "table", "columns": ["", "R", "V", "I"],
                         "rows": [[r["name"], f"{r['R']:g}", f"{r['V']:.3g}", f"{r['I']:.3g}"] for r in rs]}}


def spec_cantilever(v):
    Lb = num(v.get("length"), 4)
    loads = [(num(l.get("P")), num(l.get("at"))) for l in v.get("loads") or [] if isinstance(l, dict)][:4]
    w = num(v.get("udl") or v.get("w"), 0)
    if not loads and not w:
        loads = [(10, Lb)]
    unit = v.get("unit") or "kN"
    R = sum(P for P, _ in loads) + w * Lb
    M0 = sum(P * a for P, a in loads) + w * Lb * Lb / 2
    xs = sorted(set([i * Lb / 300 for i in range(301)] + [a for _, a in loads]))
    V = [R - sum(P for P, a in loads if a <= x) - w * x for x in xs]
    M = [-M0 + R * x - sum(P * (x - a) for P, a in loads if a <= x) - w * x * x / 2 for x in xs]
    s = 12 / Lb
    beam = [rf"\fill[gray!30] (0,0) rectangle ({Lb * s},0.35); \draw[very thick] (0,0) rectangle ({Lb * s},0.35);",
            r"\fill[pattern=north east lines] (-0.5,-1) rectangle (0,1.4); \draw[very thick] (0,-1) -- (0,1.4);"]
    for P, a in loads:
        beam.append(rf"\draw[-{{Latex[length=3mm]}}, line width=2pt, red] ({a * s},1.8) -- ({a * s},0.4) "
                    rf"node[pos=0, above, font=\LARGE] {{{P:g} {unit}}};")
    if w:
        beam.append(rf"\foreach \x in {{0,{s * Lb / 10:.3f},...,{s * Lb + 0.01:.3f}}} \draw[->, thick, red] (\x,1.1) -- (\x,0.4);"
                    rf"\draw[thick, red] (0,1.1) -- ({Lb * s},1.1) node[right, font=\LARGE] {{{w:g} {unit}/m}};")
    reac = [rf"\draw[-{{Latex[length=3mm]}}, line width=2pt, blue] (-1.2,-1.8) -- (-1.2,-0.2) node[pos=0, below, font=\LARGE] {{$R={R:.3g}$}};",
            rf"\draw[-{{Latex[length=3mm]}}, line width=2pt, blue] (-0.9,2.2) arc (90:270:0.7) node[left, font=\LARGE] {{$M={M0:.3g}$}};"]
    pv = " ".join(f"({x:.3f},{y:.4f})" for x, y in zip(xs[::3], V[::3]))
    pm = " ".join(f"({x:.3f},{y:.4f})" for x, y in zip(xs[::3], M[::3]))
    plot = lambda name, pts, col: (rf"\begin{{axis}}[width=14.5cm, height=4.6cm, xmin=0, xmax={Lb:g}, axis lines=middle, "
                                   rf"ylabel={{{name}}}, xlabel=$x$, grid=major, grid style={{gray!20}}, tick label style={{font=\Large}}]"
                                   rf"\addplot[very thick, {col}, fill={col}!20] coordinates {{(0,0) {pts} ({Lb:g},0)}} \closedcycle;\end{{axis}}")
    pic = lambda extra: r"\begin{tikzpicture}" + " ".join(beam + extra) + r"\end{tikzpicture}"
    s3 = r"\begin{tikzpicture}" + " ".join(beam + reac) + r"\begin{scope}[yshift=-7.6cm, xshift=-1.5cm]" + plot("$V$", pv, "blue") + \
        r"\end{scope}\begin{scope}[yshift=-12.8cm, xshift=-1.5cm]" + plot("$M$", pm, "red") + r"\end{scope}\end{tikzpicture}"
    return {"stages": [pic([]), pic(reac), s3], "pkgs": ["pgfplots"], "libs": ["arrows.meta", "patterns"],
            "caption": f"fixed end: R = {R:.4g} {unit}, M = {M0:.4g} {unit}·m (largest moment, at the wall); "
                       f"the free end has V = 0 and M = 0",
            "fallback": {"type": "table", "columns": ["", "value"], "rows": [["R", f"{R:.4g}"], ["M at wall", f"{M0:.4g}"]]}}


def truss_solve(nodes, members, pin, roller, loads):
    """Method of joints as one linear system: member forces (+ tension) and reactions."""
    import numpy as np
    names = list(nodes)
    idx = {n: i for i, n in enumerate(names)}
    unk = len(members) + 3
    A = np.zeros((2 * len(names), unk))
    b = np.zeros(2 * len(names))
    for k, (p, q) in enumerate(members):
        (x1, y1), (x2, y2) = nodes[p], nodes[q]
        L = math.hypot(x2 - x1, y2 - y1) or 1
        cx, cy = (x2 - x1) / L, (y2 - y1) / L
        A[2 * idx[p], k] += cx
        A[2 * idx[p] + 1, k] += cy
        A[2 * idx[q], k] -= cx
        A[2 * idx[q] + 1, k] -= cy
    m = len(members)
    A[2 * idx[pin], m] = 1          # pin: Rx, Ry
    A[2 * idx[pin] + 1, m + 1] = 1
    A[2 * idx[roller] + 1, m + 2] = 1   # roller: Ry
    for ld in loads:
        b[2 * idx[ld["at"]]] -= num(ld.get("fx"), 0)
        b[2 * idx[ld["at"]] + 1] -= num(ld.get("fy"), 0)
    sol, res, rank, _ = np.linalg.lstsq(A, b, rcond=None)
    ok = rank == unk and np.allclose(A @ sol, b, atol=1e-6)
    return sol, ok


def spec_truss(v):
    nodes = {str(k): (num(p[0]), num(p[1])) for k, p in (v.get("nodes") or {}).items()} or \
        {"A": (0, 0), "B": (4, 0), "C": (8, 0), "D": (2, 3), "E": (6, 3)}
    members = [tuple(map(str, m[:2])) for m in v.get("members") or []] or \
        [("A", "B"), ("B", "C"), ("A", "D"), ("D", "B"), ("B", "E"), ("E", "C"), ("D", "E")]
    pin = str(v.get("pin") or list(nodes)[0])
    roller = str(v.get("roller") or (list(nodes)[-1] if v.get("nodes") else "C"))
    if pin not in nodes or roller not in nodes:
        return None
    loads = [l for l in v.get("loads") or [] if isinstance(l, dict) and str(l.get("at")) in nodes] or [{"at": "B", "fy": -20}]
    for l in loads:
        l["at"] = str(l["at"])
    sol, ok = truss_solve(nodes, members, pin, roller, loads)
    if not ok:
        return None
    m = len(members)
    unit = v.get("unit") or "kN"
    xs, ys = [p[0] for p in nodes.values()], [p[1] for p in nodes.values()]
    s = min(14 / ((max(xs) - min(xs)) or 1), 7 / ((max(ys) - min(ys)) or 1))
    P = {n: ((x - min(xs)) * s, (y - min(ys)) * s) for n, (x, y) in nodes.items()}
    base = [rf"\draw[line width=2.5pt, gray] ({P[a][0]:.2f},{P[a][1]:.2f}) -- ({P[b][0]:.2f},{P[b][1]:.2f});" for a, b in members]
    joints = [rf"\fill[white] ({x:.2f},{y:.2f}) circle (0.18); \draw[thick] ({x:.2f},{y:.2f}) circle (0.18);"
              rf"\node[font=\Large\bfseries, above left] at ({x:.2f},{y:.2f}) {{{esc(n)}}};" for n, (x, y) in P.items()]
    px, py = P[pin]
    rx, ry = P[roller]
    sup = [rf"\draw[very thick] ({px:.2f},{py - 0.18:.2f}) -- ({px - 0.45:.2f},{py - 0.85:.2f}) -- ({px + 0.45:.2f},{py - 0.85:.2f}) -- cycle;",
           rf"\draw[very thick] ({rx:.2f},{ry - 0.18:.2f}) -- ({rx - 0.45:.2f},{ry - 0.7:.2f}) -- ({rx + 0.45:.2f},{ry - 0.7:.2f}) -- cycle;"
           rf"\draw ({rx - 0.25:.2f},{ry - 0.82:.2f}) circle (0.1) ({rx + 0.25:.2f},{ry - 0.82:.2f}) circle (0.1);"]
    lds = []
    for l in loads:
        x, y = P[l["at"]]
        fx, fy = num(l.get("fx"), 0), num(l.get("fy"), 0)
        mag = math.hypot(fx, fy) or 1
        lds.append(rf"\draw[-{{Latex[length=3mm]}}, line width=2pt, red] ({x - fx / mag * 1.8:.2f},{y - fy / mag * 1.8:.2f}) -- "
                   rf"({x - fx / mag * 0.25:.2f},{y - fy / mag * 0.25:.2f}) node[pos=0, {'above' if fy < 0 else 'below'}, font=\Large] {{{mag:g} {unit}}};")
    forces = []
    for k, (a, b) in enumerate(members):
        f = sol[k]
        col = "blue!70!black" if f > 1e-6 else "red!70!black" if f < -1e-6 else "gray"
        tag = "T" if f > 1e-6 else "C" if f < -1e-6 else "0"
        mx, my = (P[a][0] + P[b][0]) / 2, (P[a][1] + P[b][1]) / 2
        forces.append(rf"\draw[line width=3pt, {col}] ({P[a][0]:.2f},{P[a][1]:.2f}) -- ({P[b][0]:.2f},{P[b][1]:.2f});")
        forces.append(rf"\node[fill=white, font=\large, text={col}, inner sep=1pt] at ({mx:.2f},{my:.2f}) {{{abs(f):.3g} {tag}}};")
    cl = lambda x: 0.0 if abs(x) < 1e-9 else x
    reac = (rf"\node[blue, font=\Large, below=0.9cm] at ({px:.2f},{py:.2f}) {{$R_x={cl(sol[m]):.3g},\ R_y={cl(sol[m + 1]):.3g}$}};"
            rf"\node[blue, font=\Large, below=0.9cm] at ({rx:.2f},{ry:.2f}) {{$R_y={cl(sol[m + 2]):.3g}$}};")
    pic = lambda parts: r"\begin{tikzpicture}" + " ".join(parts) + r"\end{tikzpicture}"
    stages = [pic(base + sup + joints + lds), pic(base + sup + joints + lds + [reac]),
              pic(base + forces + sup + joints + lds + [reac])]
    worst = max(range(m), key=lambda k: abs(sol[k]))
    return {"stages": stages, "libs": ["arrows.meta"],
            "caption": f"blue = tension (T), red = compression (C); largest: {members[worst][0]}{members[worst][1]} "
                       f"{abs(sol[worst]):.3g} {unit} {'T' if sol[worst] > 0 else 'C'} (method of joints)",
            "fallback": {"type": "table", "columns": ["member", "force", ""],
                         "rows": [[a + b, f"{abs(sol[k]):.3g}", "T" if sol[k] > 0 else "C"] for k, (a, b) in enumerate(members)]}}


def spec_bode(v):
    import numpy as np
    import sympy as sp
    s_ = sp.Symbol("s")
    G = sp.sympify(str(v.get("G") or "10/(s+1)").replace("^", "**"))
    f = sp.lambdify(s_, G, "numpy")
    lo, hi = (v.get("w_range") or [0.01, 100])[:2]
    w = np.logspace(math.log10(num(lo, 0.01)), math.log10(num(hi, 100)), 300)
    with np.errstate(all="ignore"):
        H = np.asarray(f(1j * w), dtype=complex) * np.ones_like(w)
    mag = 20 * np.log10(np.abs(H))
    ph = np.degrees(np.unwrap(np.angle(H)))
    cross = None
    for i in range(1, len(w)):
        if mag[i - 1] >= 0 > mag[i]:
            t = mag[i - 1] / (mag[i - 1] - mag[i])
            cross = (w[i - 1] * (w[i] / w[i - 1]) ** t, ph[i - 1] + t * (ph[i] - ph[i - 1]))
            break
    cm = " ".join(f"({a:.5g},{b:.4f})" for a, b in zip(w, mag) if np.isfinite(b))
    cp = " ".join(f"({a:.5g},{b:.4f})" for a, b in zip(w, ph) if np.isfinite(b))
    ax = lambda yl, extra: (rf"\begin{{semilogxaxis}}[width=15cm, height=6cm, grid=both, grid style={{gray!20}}, ylabel={{{yl}}}, "
                            rf"xlabel=$\omega$ (rad/s), tick label style={{font=\large}}, label style={{font=\Large}}{extra}]")
    mk = ""
    if cross:
        mk = rf"\addplot[only marks, mark=*, red, mark size=3pt] coordinates {{({cross[0]:.5g},0)}};" \
             rf"\node[red, font=\large, anchor=south west] at (axis cs:{cross[0]:.5g},0) {{$\omega_c={cross[0]:.3g}$}};"
    top = r"\begin{tikzpicture}" + ax(r"$|G|$ (dB)", "") + rf"\addplot[very thick, blue] coordinates {{{cm}}};" + mk + \
        r"\end{semilogxaxis}"
    bottom = r"\begin{scope}[yshift=-7cm]" + ax(r"phase ($^\circ$)", "") + rf"\addplot[very thick, red!70!black] coordinates {{{cp}}};" + \
        r"\end{semilogxaxis}\end{scope}"
    s1 = top + r"\end{tikzpicture}"
    s2 = top + bottom + r"\end{tikzpicture}"
    cap = f"G(s) = {G}; low-frequency gain {mag[0]:.3g} dB"
    if cross:
        cap += f"; gain crossover ω = {cross[0]:.3g} rad/s, phase margin {180 + cross[1]:.3g}°"
    return {"stages": [s1, s2], "pkgs": ["pgfplots"], "caption": cap,
            "fallback": {"type": "list", "items": [cap]}}


# ======================================================================== chemistry

def mo_fill(Z_total, swap):
    """Period-2 diatomic valence MOs filled with electrons (Aufbau, Hund)."""
    order = (["s2s", "s*2s", "p2p", "s2p", "p*2p", "s*2p"] if swap else ["s2s", "s*2s", "s2p", "p2p", "p*2p", "s*2p"])
    cap = {"s2s": 2, "s*2s": 2, "s2p": 2, "p2p": 4, "p*2p": 4, "s*2p": 2}
    fill, e = {}, Z_total
    for o in order:
        k = min(cap[o], e)
        fill[o] = k
        e -= k
    return order, fill


VAL = {"Li": 1, "Be": 2, "B": 3, "C": 4, "N": 5, "O": 6, "F": 7, "Ne": 8}


def spec_mo(v):
    mol = str(v.get("molecule") or "O2").strip()
    m = re.match(r"([A-Z][a-z]?)2\s*([+-]?\d*[+-]?)?$", mol.replace("^", ""))
    if not m or m.group(1) not in VAL:
        return None
    el = m.group(1)
    q = num(v.get("charge"), 0)
    chg = m.group(2) or ""
    if chg:
        sign = -1 if "-" in chg else 1
        digits = re.sub(r"\D", "", chg)
        q = sign * (int(digits) if digits else 1)
    e = 2 * VAL[el] - int(q)
    swap = el in ("Li", "Be", "B", "C", "N")
    order, fill = mo_fill(e, swap)
    bonding = sum(fill[o] for o in order if "*" not in o)
    anti = sum(fill[o] for o in order if "*" in o)
    bo = (bonding - anti) / 2
    unpaired = 0
    for o in order:
        k = fill[o]
        unpaired += (k if k <= 2 else 4 - k) if o.startswith("p") else (1 if k == 1 else 0)
    labels = {"s2s": r"\sigma_{2s}", "s*2s": r"\sigma^*_{2s}", "s2p": r"\sigma_{2p}", "p2p": r"\pi_{2p}",
              "p*2p": r"\pi^*_{2p}", "s*2p": r"\sigma^*_{2p}"}
    ylev = {o: i * 1.3 for i, o in enumerate(order)}
    parts, earrows = [], []
    for o in order:
        y = ylev[o]
        boxes = 2 if o.startswith("p") else 1
        k = fill[o]
        for bi in range(boxes):
            x = 4.2 + bi * 1.6 - (boxes - 1) * 0.8
            parts.append(rf"\draw[very thick] ({x - 0.6},{y}) -- ({x + 0.6},{y});")
            if boxes == 2:                                    # Hund: one in each before pairing
                n_in = (1 if k > bi else 0) + (1 if k > boxes + bi else 0)
            else:
                n_in = k
            if n_in >= 1:
                earrows.append(rf"\draw[-{{Latex[length=2mm]}}, very thick, blue] ({x - 0.15},{y - 0.35}) -- ({x - 0.15},{y + 0.35});")
            if n_in == 2:
                earrows.append(rf"\draw[-{{Latex[length=2mm]}}, very thick, red] ({x + 0.15},{y + 0.35}) -- ({x + 0.15},{y - 0.35});")
        parts.append(rf"\node[font=\Large, anchor=west] at (6.2,{y}) {{${labels[o]}$}};")
    parts.append(rf"\node[font=\Large\bfseries] at (4.2,{len(order) * 1.3 + 0.3}) {{{esc(mol)}: {e} valence electrons}};")
    parts.append(r"\draw[->, thick, gray] (0.8,-0.5) -- (0.8,7.2) node[midway, rotate=90, above, font=\large] {energy};")
    s1 = r"\begin{tikzpicture}" + " ".join(parts) + r"\end{tikzpicture}"
    s2 = r"\begin{tikzpicture}" + " ".join(parts + earrows) + r"\end{tikzpicture}"
    mag = "paramagnetic" if unpaired else "diamagnetic"
    return {"stages": [s1, s2], "libs": ["arrows.meta"],
            "caption": f"bond order = ({bonding} − {anti}) / 2 = {bo:g}; {unpaired} unpaired electron(s): {mag}"
                       + ("; σ2p above π2p for B2, C2, N2" if swap else ""),
            "fallback": {"type": "list", "items": [f"bond order {bo:g}", mag]}}


ATOMIC_MASS = {"H": 1.008, "He": 4.003, "Li": 6.94, "Be": 9.012, "B": 10.81, "C": 12.011, "N": 14.007, "O": 15.999,
               "F": 18.998, "Ne": 20.18, "Na": 22.99, "Mg": 24.305, "Al": 26.982, "Si": 28.085, "P": 30.974,
               "S": 32.06, "Cl": 35.45, "Ar": 39.948, "K": 39.098, "Ca": 40.078, "Fe": 55.845, "Cu": 63.546,
               "Zn": 65.38, "Ag": 107.868, "Br": 79.904, "I": 126.904, "Mn": 54.938, "Cr": 51.996, "Ni": 58.693,
               "Pb": 207.2, "Ba": 137.327, "Sn": 118.71, "Co": 58.933, "Au": 196.967, "Hg": 200.59}


def molar_mass(f):
    from latexlib import _formula_atoms
    return sum(ATOMIC_MASS.get(a, 0) * n for a, n in _formula_atoms(f).items())


def balance(eq):
    """'Fe + O2 -> Fe2O3' -> coefficients making every atom equal (sympy nullspace)."""
    import sympy as sp
    from latexlib import _formula_atoms
    left, right = re.split(r"->|→|=", eq)[0], re.split(r"->|→|=", eq)[-1]
    L = [re.sub(r"^\d+\s*", "", t.strip()) for t in left.split("+")]
    R = [re.sub(r"^\d+\s*", "", t.strip()) for t in right.split("+")]
    atoms = sorted({a for f in L + R for a in _formula_atoms(f)})
    M = sp.Matrix([[_formula_atoms(f).get(a, 0) for f in L] + [-_formula_atoms(f).get(a, 0) for f in R] for a in atoms])
    ns = M.nullspace()
    if not ns:
        return None
    vec = ns[0]
    lcm = sp.ilcm(*[x.q for x in vec])
    vec = [abs(int(x * lcm)) for x in vec]
    g = math.gcd(*vec)
    vec = [x // g for x in vec]
    return L, R, vec[:len(L)], vec[len(L):]


def spec_stoich(v):
    eq = str(v.get("equation") or "C3H8 + O2 -> CO2 + H2O")
    bal = balance(eq)
    if not bal:
        return None
    L, R, cl, cr = bal
    species = dict(zip(L + R, cl + cr))
    given = {str(k): num(x) for k, x in (v.get("given") or {L[0]: 44}).items() if str(k) in species}
    if not given:
        return None
    find = str(v.get("find") or R[0])
    if find not in species:
        find = R[0]
    beq = " + ".join((f"{c} " if c > 1 else "") + f for c, f in zip(cl, L)) + " -> " + \
        " + ".join((f"{c} " if c > 1 else "") + f for c, f in zip(cr, R))
    lines = [rf"&\ce{{{beq}}}"]
    moles = {}
    for f, g in given.items():
        Mm = molar_mass(f)
        moles[f] = g / Mm
        lines.append(rf"n(\ce{{{f}}}) &= \frac{{{g:g}\ \text{{g}}}}{{{Mm:.2f}\ \text{{g/mol}}}} = {moles[f]:.4g}\ \text{{mol}}")
    lim = min(moles, key=lambda f: moles[f] / species[f])
    if len(moles) > 1:
        lines.append(rf"\text{{limiting: }}&\ce{{{lim}}}\ (\text{{smallest }} n/\text{{coefficient}})")
    nf = moles[lim] * species[find] / species[lim]
    Mf = molar_mass(find)
    lines.append(rf"n(\ce{{{find}}}) &= {moles[lim]:.4g} \times \frac{{{species[find]}}}{{{species[lim]}}} = {nf:.4g}\ \text{{mol}}")
    lines.append(rf"m(\ce{{{find}}}) &= {nf:.4g} \times {Mf:.2f} = \boxed{{{nf * Mf:.4g}\ \text{{g}}}}")
    stages = [r"\LARGE$\begin{aligned}" + r"\\[10pt]".join(lines[:k]) + r"\end{aligned}$" for k in range(1, len(lines) + 1)]
    return {"stages": stages, "pkgs": ["mhchem"],
            "caption": "grams → moles (÷ molar mass) → mole ratio from the balanced equation → grams (× molar mass)",
            "fallback": {"type": "equation", "lines": [beq, f"m({find}) = {nf * Mf:.4g} g"]}}


# ======================================================================== logic circuits

def _parse_bool(s):
    s = s.replace("·", " AND ").replace("&&", " AND ").replace("&", " AND ").replace("||", " OR ").replace("|", " OR ")
    s = s.replace("+", " OR ").replace("^", " XOR ").replace("!", " NOT ").replace("~", " NOT ").replace("¬", " NOT ")
    s = re.sub(r"(\w)'", r"NOT \1", s)
    toks = re.findall(r"\(|\)|[A-Za-z_]\w*", s)
    pos = [0]

    def peek():
        return toks[pos[0]].upper() if pos[0] < len(toks) else None

    def take():
        pos[0] += 1
        return toks[pos[0] - 1]

    def expr():
        node = term()
        while peek() in ("OR", "NOR", "XOR", "XNOR"):
            op = take().upper()
            node = (op, node, term())
        return node

    def term():
        node = factor()
        while peek() in ("AND", "NAND") or (peek() and peek() not in ("OR", "NOR", "XOR", "XNOR", ")")):
            if peek() in ("AND", "NAND"):
                op = take().upper()
            else:
                op = "AND"                      # AB = A AND B
            node = (op, node, factor())
        return node

    def factor():
        t = peek()
        if t == "NOT":
            take()
            return ("NOT", factor())
        if t == "(":
            take()
            n = expr()
            take()
            return n
        return ("VAR", take())
    tree = expr()
    return tree


def _eval(n, env):
    op = n[0]
    if op == "VAR":
        return env[n[1]]
    if op == "NOT":
        return not _eval(n[1], env)
    a, b = _eval(n[1], env), _eval(n[2], env)
    return {"AND": a and b, "OR": a or b, "XOR": a != b, "NAND": not (a and b), "NOR": not (a or b), "XNOR": a == b}[op]


def _vars(n, out):
    if n[0] == "VAR":
        if n[1] not in out:
            out.append(n[1])
    else:
        for c in n[1:]:
            _vars(c, out)
    return out


def _depth(n):
    return 0 if n[0] == "VAR" else 1 + max(_depth(c) for c in n[1:])


def spec_logic(v):
    expr = str(v.get("expression") or "(A AND B) OR NOT C")
    tree = _parse_bool(expr)
    vs = _vars(tree, [])[:4]
    D = _depth(tree)
    cmds, cnt, leaf_y = [], [0], [0.0]
    port = {"AND": "and", "OR": "or", "XOR": "xor", "NAND": "nand", "NOR": "nor", "XNOR": "xnor", "NOT": "not"}

    def place(n, col):
        """Returns the anchor feeding the parent and the y of this subtree."""
        if n[0] == "VAR":
            y = leaf_y[0]
            leaf_y[0] -= 1.6
            cmds.append(rf"\node[font=\LARGE, left] (in{cnt[0]}) at (0,{y}) {{${esc(n[1])}$}};")
            cnt[0] += 1
            return f"(0,{y})", y
        kids = [place(c, col - 1) for c in n[1:]]
        y = sum(k[1] for k in kids) / len(kids)
        name = f"g{cnt[0]}"
        cnt[0] += 1
        x = col * 3.4
        cmds.append(rf"\node[american {port[n[0]]} port, scale=1.3] ({name}) at ({x},{y}) {{}};")
        ins = ["in"] if n[0] == "NOT" else ["in 1", "in 2"]
        for (anchor, _), pin in zip(kids, ins):
            cmds.append(rf"\draw {anchor} -| ($({name}.{pin})+(-0.4,0)$) -- ({name}.{pin});")
        return f"({name}.out)", y
    out, y = place(tree, D)
    cmds.append(rf"\draw {out} -- ++(1.2,0) node[right, font=\LARGE] {{$Y$}};")
    circ = r"\begin{circuitikz}" + " ".join(cmds) + r"\end{circuitikz}"
    rows = []
    for bits in range(2 ** len(vs)):
        env = {x: bool(bits >> (len(vs) - 1 - i) & 1) for i, x in enumerate(vs)}
        y_ = _eval(tree, env)
        rows.append(" & ".join(str(int(env[x])) for x in vs) + rf" & \textbf{{{int(y_)}}} \\")
    tab = (r"\Large\begin{tabular}{" + "c" * len(vs) + "|c}" + " & ".join(f"${x}$" for x in vs) + r" & $Y$ \\ \hline "
           + " ".join(rows) + r"\end{tabular}")
    ones = sum(1 for r in rows if r.endswith(r"\textbf{1} \\"))
    return {"stages": [circ, circ + r"\hspace{1.5cm}\raisebox{-1cm}{" + tab + "}"], "pkgs": ["circuitikz"], "libs": ["calc"],
            "caption": f"Y = {expr}: output 1 in {ones} of {len(rows)} input rows",
            "fallback": {"type": "truth_table", "expression": expr}}


# ======================================================================== statistics

def _chi2_sf(x, k):
    try:
        from scipy import stats
        return float(stats.chi2.sf(x, k))
    except Exception:                         # series for the regularized gamma
        a, xx = k / 2, x / 2
        if xx <= 0:
            return 1.0
        s, t, n = 0.0, 1.0 / a, 0
        while abs(t) > 1e-12 and n < 500:
            s += t
            n += 1
            t *= xx / (a + n)
        return max(0.0, 1 - math.exp(-xx + a * math.log(xx) - math.lgamma(a)) * s)


def _t_sf(t, df):
    try:
        from scipy import stats
        return float(stats.t.sf(t, df))
    except Exception:
        return 0.5 * math.erfc(t / math.sqrt(2))


def _f_sf(f, d1, d2):
    try:
        from scipy import stats
        return float(stats.f.sf(f, d1, d2))
    except Exception:
        return float("nan")


def spec_chi(v):
    O = [[num(x) for x in r] for r in v.get("observed") or [[30, 10], [20, 40]]]
    R, C = len(O), len(O[0])
    rt = [sum(r) for r in O]
    ct = [sum(O[i][j] for i in range(R)) for j in range(C)]
    N = sum(rt)
    E = [[rt[i] * ct[j] / N for j in range(C)] for i in range(R)]
    chi = sum((O[i][j] - E[i][j]) ** 2 / E[i][j] for i in range(R) for j in range(C) if E[i][j])
    df = (R - 1) * (C - 1)
    p = _chi2_sf(chi, df)
    alpha = num(v.get("alpha"), 0.05)
    rn = [esc(x) for x in (v.get("rows") or [f"row {i + 1}" for i in range(R)])][:R]
    cn = [esc(x) for x in (v.get("cols") or [f"col {j + 1}" for j in range(C)])][:C]
    head = r"\Large\begin{tabular}{l" + "c" * C + "|c}" + " & " + " & ".join(cn) + r" & total \\ \hline "
    body = lambda show_e: " ".join(
        rn[i] + " & " + " & ".join(f"{O[i][j]:g}" + (rf" {{\color{{blue}}({E[i][j]:.1f})}}" if show_e else "") for j in range(C))
        + rf" & {rt[i]:g} \\" for i in range(R)) + r"\hline total & " + " & ".join(f"{c:g}" for c in ct) + rf" & {N:g} \\"
    s1 = head + body(False) + r"\end{tabular}"
    s2 = head + body(True) + r"\end{tabular}"
    eqs = (r"\\[0.8cm]\LARGE$\chi^2=\sum\frac{(O-E)^2}{E}=" + f"{chi:.3f}" + r",\quad df=" + f"{df}" + r",\quad p=" + f"{p:.4f}$")
    return {"stages": [s1, s2, s2 + eqs], "pkgs": ["xcolor"],
            "caption": f"expected (blue) = row total × column total / N; p {'<' if p < alpha else '≥'} {alpha:g}: "
                       f"{'reject' if p < alpha else 'do not reject'} independence",
            "fallback": {"type": "list", "items": [f"chi² = {chi:.3f}, df = {df}, p = {p:.4f}"]}}


def spec_t_test(v):
    if v.get("a") and v.get("b"):
        a, b = [num(x) for x in v["a"]], [num(x) for x in v["b"]]
        m1, m2, n1, n2 = sum(a) / len(a), sum(b) / len(b), len(a), len(b)
        s1 = math.sqrt(sum((x - m1) ** 2 for x in a) / (n1 - 1))
        s2 = math.sqrt(sum((x - m2) ** 2 for x in b) / (n2 - 1))
    else:
        m1, s1, n1 = num(v.get("mean1"), 78), num(v.get("sd1"), 10), int(num(v.get("n1"), 30))
        m2, s2, n2 = num(v.get("mean2"), 72), num(v.get("sd2"), 12), int(num(v.get("n2"), 28))
    se = math.sqrt(s1 ** 2 / n1 + s2 ** 2 / n2)
    t = (m1 - m2) / se
    df = se ** 4 / ((s1 ** 2 / n1) ** 2 / (n1 - 1) + (s2 ** 2 / n2) ** 2 / (n2 - 1))
    p = 2 * _t_sf(abs(t), df)
    alpha = num(v.get("alpha"), 0.05)
    lines = [rf"SE &= \sqrt{{\tfrac{{{s1:.3g}^2}}{{{n1}}} + \tfrac{{{s2:.3g}^2}}{{{n2}}}}} = {se:.4g}",
             rf"t &= \frac{{\bar x_1-\bar x_2}}{{SE}} = \frac{{{m1:.4g}-{m2:.4g}}}{{{se:.4g}}} = {t:.3f}",
             rf"df &\approx {df:.1f},\quad p = {p:.4f}"]
    stages = [r"\LARGE$\begin{aligned}" + r"\\[8pt]".join(lines[:k]) + r"\end{aligned}$" for k in range(1, 4)]
    xs = [i / 20 for i in range(-90, 91)]
    pdf = lambda x: math.exp(math.lgamma((df + 1) / 2) - math.lgamma(df / 2)) / math.sqrt(df * math.pi) * (1 + x * x / df) ** (-(df + 1) / 2)
    curve = " ".join(f"({x:.2f},{pdf(x):.5f})" for x in xs)
    T = min(4.4, abs(t))
    tail = lambda sgn: " ".join(f"({x:.2f},{pdf(x):.5f})" for x in xs if (x >= T if sgn > 0 else x <= -T))
    plot = (r"\begin{tikzpicture}\begin{axis}[width=14cm, height=6cm, ymin=0, axis lines=left, tick label style={font=\large}, "
            r"xlabel=$t$]" + rf"\addplot[very thick, blue] coordinates {{{curve}}};"
            + (rf"\addplot[fill=red!40, draw=none] coordinates {{({T:.2f},0) {tail(1)} (4.5,0)}} \closedcycle;"
               rf"\addplot[fill=red!40, draw=none] coordinates {{(-4.5,0) {tail(-1)} ({-T:.2f},0)}} \closedcycle;" if T < 4.4 else "")
            + rf"\draw[red, very thick] (axis cs:{max(-4.4, min(4.4, t)):.3f},0) -- (axis cs:{max(-4.4, min(4.4, t)):.3f},{pdf(0) * 0.8:.4f}) "
              rf"node[above, font=\Large] {{$t={t:.2f}$}};\end{{axis}}\end{{tikzpicture}}")
    stages.append(stages[-1] + r"\\[0.6cm]" + plot)
    return {"stages": stages, "pkgs": ["pgfplots"],
            "caption": f"two-sided p = {p:.4f} (shaded) {'<' if p < alpha else '≥'} α = {alpha:g}: "
                       f"{'the means differ' if p < alpha else 'no significant difference'} (Welch t-test)",
            "fallback": {"type": "list", "items": [f"t = {t:.3f}, df = {df:.1f}, p = {p:.4f}"]}}


def spec_anova(v):
    G = {str(k): [num(x) for x in xs] for k, xs in (v.get("groups") or {"A": [4, 5, 6, 5], "B": [7, 8, 6, 9],
                                                                         "C": [5, 6, 5, 4]}).items() if xs}
    allv = [x for xs in G.values() for x in xs]
    N, k = len(allv), len(G)
    gm = sum(allv) / N
    means = {g: sum(xs) / len(xs) for g, xs in G.items()}
    ssb = sum(len(xs) * (means[g] - gm) ** 2 for g, xs in G.items())
    ssw = sum((x - means[g]) ** 2 for g, xs in G.items() for x in xs)
    dfb, dfw = k - 1, N - k
    msb, msw = ssb / dfb, ssw / dfw if dfw else float("nan")
    F = msb / msw if msw else float("inf")
    p = _f_sf(F, dfb, dfw)
    tab = (r"\Large\begin{tabular}{lrrrrr}\hline Source & SS & df & MS & $F$ & $p$ \\ \hline "
           rf"Between & {ssb:.3f} & {dfb} & {msb:.3f} & {F:.3f} & {p:.4f} \\ Within & {ssw:.3f} & {dfw} & {msw:.3f} & & \\ "
           rf"\hline Total & {ssb + ssw:.3f} & {N - 1} & & & \\ \hline\end{{tabular}}")
    names = list(G)
    pts = " ".join(f"({i + 1},{x:g})" for i, g in enumerate(names) for x in G[g])
    mpts = " ".join(f"({i + 1},{means[g]:.3f})" for i, g in enumerate(names))
    plot = (rf"\begin{{tikzpicture}}\begin{{axis}}[width=9cm, height=7cm, xtick={{{','.join(str(i + 1) for i in range(k))}}}, "
            rf"xticklabels={{{','.join(esc(g) for g in names)}}}, xmin=0.5, xmax={k + 0.5}, tick label style={{font=\Large}}]"
            rf"\addplot[only marks, mark=o, mark size=3pt, gray] coordinates {{{pts}}};"
            rf"\addplot[only marks, mark=-, mark size=12pt, very thick, red] coordinates {{{mpts}}};"
            rf"\draw[dashed, blue, thick] (axis cs:0.5,{gm:.3f}) -- (axis cs:{k + 0.5},{gm:.3f});\end{{axis}}\end{{tikzpicture}}")
    return {"stages": [plot, plot + r"\hspace{1cm}\raisebox{2.5cm}{" + tab + "}"], "pkgs": ["pgfplots"],
            "caption": f"group means (red) vs grand mean {gm:.3g} (blue); F = MS between / MS within = {F:.3f}, p = {p:.4f}",
            "fallback": {"type": "table", "columns": ["Source", "SS", "df", "MS", "F"],
                         "rows": [["Between", f"{ssb:.3f}", dfb, f"{msb:.3f}", f"{F:.3f}"], ["Within", f"{ssw:.3f}", dfw, f"{msw:.3f}", ""]]}}


# ======================================================================== maths

def lp_solve(c, cons, maximize=True):
    """2-variable LP: corner points of {a1 x + a2 y <= b, x, y >= 0} and the best one."""
    lines = [(a1, a2, b) for a1, a2, b in cons] + [(-1, 0, 0), (0, -1, 0)]
    pts = []
    for i in range(len(lines)):
        for j in range(i + 1, len(lines)):
            a1, a2, b1 = lines[i]
            c1, c2, b2 = lines[j]
            det = a1 * c2 - a2 * c1
            if abs(det) < 1e-12:
                continue
            x, y = (b1 * c2 - a2 * b2) / det, (a1 * b2 - b1 * c1) / det
            if all(p * x + q * y <= r + 1e-9 for p, q, r in lines):
                if not any(abs(x - u) < 1e-9 and abs(y - w) < 1e-9 for u, w in pts):
                    pts.append((x, y))
    if not pts:
        return None
    cx, cy = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
    pts.sort(key=lambda p: math.atan2(p[1] - cy, p[0] - cx))
    z = [c[0] * x + c[1] * y for x, y in pts]
    best = max(range(len(pts)), key=lambda i: z[i]) if maximize else min(range(len(pts)), key=lambda i: z[i])
    return pts, z, best


def spec_lp(v):
    c = [num(x) for x in v.get("objective") or [3, 5]][:2]
    cons = [[num(x) for x in r[:3]] for r in v.get("constraints") or [[1, 0, 4], [0, 2, 12], [3, 2, 18]]][:5]
    mx = v.get("maximize", True) not in (False, "false", "min")
    sol = lp_solve(c, cons, mx)
    if not sol:
        return None
    pts, z, best = sol
    X = max(p[0] for p in pts) * 1.4 + 1
    Y = max(p[1] for p in pts) * 1.4 + 1
    cols = ["red", "blue", "green!60!black", "orange", "violet"]
    ax = (rf"\begin{{axis}}[width=12cm, height=10cm, xmin=0, xmax={X:.3g}, ymin=0, ymax={Y:.3g}, axis lines=left, grid=major, "
          rf"grid style={{gray!15}}, xlabel=$x$, ylabel=$y$, tick label style={{font=\large}}, label style={{font=\Large}}]")
    cl = []
    for k, (a1, a2, b) in enumerate(cons):
        if abs(a2) > 1e-12:
            p0, p1 = (0, b / a2), (X, (b - a1 * X) / a2)
        else:
            p0, p1 = (b / a1, 0), (b / a1, Y)
        terms = [(f"{'' if abs(c_) == 1 else f'{abs(c_):g}'}{nm}", c_) for c_, nm in ((a1, "x"), (a2, "y")) if c_]
        lab = "".join((("- " if c_ < 0 else "+ ") if i else ("-" if c_ < 0 else "")) + t + " " for i, (t, c_) in enumerate(terms)) + f"≤ {b:g}"
        cl.append(rf"\addplot[very thick, {cols[k % 5]}] coordinates {{({p0[0]:.4g},{p0[1]:.4g}) ({p1[0]:.4g},{p1[1]:.4g})}};"
                  rf"\addlegendentry{{{esc(lab)}}}")
    region = (r"\addplot[fill=blue!15, draw=none, forget plot] coordinates {" +
              " ".join(f"({x:.4g},{y:.4g})" for x, y in pts) + r"} \closedcycle;")
    corners = " ".join(rf"\node[circle, fill=black, inner sep=2pt, label={{[font=\large]above right:$({x:.3g},{y:.3g})$, z={zz:.4g}}}] "
                       rf"at (axis cs:{x:.4g},{y:.4g}) {{}};" for (x, y), zz in zip(pts, z))
    bx, by = pts[best]
    opt = rf"\node[circle, draw=red, very thick, minimum size=0.7cm] at (axis cs:{bx:.4g},{by:.4g}) {{}};"
    ax = ax[:-1] + r", legend style={font=\large, at={(1.02,1)}, anchor=north west}]"
    stages = [r"\begin{tikzpicture}" + ax + " ".join(cl) + r"\end{axis}\end{tikzpicture}",
              r"\begin{tikzpicture}" + ax + region + " ".join(cl) + r"\end{axis}\end{tikzpicture}",
              r"\begin{tikzpicture}" + ax + region + " ".join(cl) + corners + opt + r"\end{axis}\end{tikzpicture}"]
    return {"stages": stages, "pkgs": ["pgfplots"],
            "caption": f"{'maximum' if mx else 'minimum'} of z = {c[0]:g}x + {c[1]:g}y is {z[best]:.4g} at "
                       f"({bx:.3g}, {by:.3g}): the best corner of the feasible region",
            "fallback": {"type": "table", "columns": ["corner", "z"], "rows": [[f"({x:.3g}, {y:.3g})", f"{zz:.4g}"] for (x, y), zz in zip(pts, z)]}}


def spec_surface(v):
    import numpy as np
    import sympy as sp
    x, y = sp.symbols("x y")
    e = sp.sympify(str(v.get("expr") or "x^2 - y^2").replace("^", "**"))
    f = sp.lambdify((x, y), e, "numpy")
    a, b = (v.get("x_range") or [-2, 2])[:2]
    c, d = (v.get("y_range") or [a, b])[:2]
    n = 15
    X = np.linspace(num(a), num(b), n)
    Y = np.linspace(num(c), num(d), n)
    rows = []
    for yy in Y:
        with np.errstate(all="ignore"):
            zs = np.asarray(f(X, yy), dtype=float) * np.ones_like(X)
        rows.append(" ".join(f"({xx:.3f},{yy:.3f},{zz:.4f})" for xx, zz in zip(X, zs)))
    body = (rf"\begin{{tikzpicture}}\begin{{axis}}[width=14cm, height=11cm, view={{{num(v.get('azimuth'), 35)}}}{{30}}, "
            rf"colormap/viridis, xlabel=$x$, ylabel=$y$, zlabel=$z$, tick label style={{font=\large}}, label style={{font=\Large}}]"
            rf"\addplot3[surf, mesh/rows={n}, faceted color=black!40] coordinates {{{' '.join(rows)}}};\end{{axis}}\end{{tikzpicture}}")
    return {"stages": [body], "pkgs": ["pgfplots"], "caption": f"z = {e}",
            "fallback": {"type": "list", "items": [f"z = {e}"]}}


def spec_polar(v):
    import numpy as np
    import sympy as sp
    t = sp.Symbol("t")
    e = sp.sympify(str(v.get("expr") or "1 + cos(t)").replace("^", "**").replace("theta", "t").replace("θ", "t"))
    f = sp.lambdify(t, e, "numpy")
    turns = num(v.get("turns"), 1)
    th = np.linspace(0, 2 * np.pi * turns, 361)
    with np.errstate(all="ignore"):
        r = np.asarray(f(th), dtype=float) * np.ones_like(th)
    pts = " ".join(f"({math.degrees(a):.2f},{rr:.4f})" for a, rr in zip(th, r) if np.isfinite(rr))
    body = (r"\begin{tikzpicture}\begin{polaraxis}[width=11cm, tick label style={font=\large}]"
            rf"\addplot[very thick, blue, data cs=polar] coordinates {{{pts}}};\end{{polaraxis}}\end{{tikzpicture}}")
    rmax = float(np.nanmax(np.abs(r)))
    return {"stages": [body], "pkgs": ["pgfplots"], "pre": r"\usepgfplotslibrary{polar}",
            "caption": f"r = {e} for θ from 0 to {2 * turns:g}π; largest r = {rmax:.3g}",
            "fallback": {"type": "list", "items": [f"r = {e}"]}}


# ======================================================================== accounting

def inventory(beginning, purchases, sold):
    layers = ([tuple(beginning)] if beginning else []) + [tuple(p) for p in purchases]
    units = sum(u for u, _ in layers)
    cost = sum(u * c for u, c in layers)
    sold = min(sold, units)

    def take(seq):
        left, cogs = sold, 0.0
        for u, c in seq:
            k = min(u, left)
            cogs += k * c
            left -= k
        return cogs
    fifo = take(layers)
    lifo = take(list(reversed(layers)))
    avg = cost / units if units else 0
    wavg = sold * avg
    return units, cost, sold, {"FIFO": fifo, "LIFO": lifo, "Weighted average": wavg}, avg


def spec_inventory(v):
    beg = [num(x) for x in v.get("beginning") or [100, 10]][:2]
    pur = [[num(x) for x in p[:2]] for p in v.get("purchases") or [[200, 12], [150, 14]]]
    sold = num(v.get("sold"), 300)
    units, cost, sold, cogs, avg = inventory(beg, pur, sold)
    lay = (r"\Large\begin{tabular}{lrrr}\hline & Units & Cost/unit & Total \\ \hline "
           + (rf"Beginning & {beg[0]:g} & {money(beg[1])} & {money(beg[0] * beg[1])} \\" if beg else "")
           + " ".join(rf"Purchase {i + 1} & {u:g} & {money(c)} & {money(u * c)} \\" for i, (u, c) in enumerate(pur))
           + rf"\hline Available & {units:g} & & {money(cost)} \\ Sold & {sold:g} & & \\ \hline\end{{tabular}}")
    res = (r"\Large\begin{tabular}{lrr}\hline Method & COGS & Ending inventory \\ \hline "
           + " ".join(rf"{m} & {money(round(x, 2))} & {money(round(cost - x, 2))} \\" for m, x in cogs.items())
           + r"\hline\end{tabular}")
    return {"stages": [lay, lay + r"\\[0.8cm]" + res],
            "caption": f"FIFO sells the oldest costs first, LIFO the newest; average cost {money(round(avg, 4))} per unit",
            "fallback": {"type": "table", "columns": ["Method", "COGS", "Ending"],
                         "rows": [[m, money(round(x, 2)), money(round(cost - x, 2))] for m, x in cogs.items()]}}


def spec_trial_balance(v):
    acc = [(str(r[0]), num(r[1]), num(r[2]) if len(r) > 2 else 0) for r in v.get("accounts") or
           [["Cash", 15000, 0], ["Accounts receivable", 4000, 0], ["Equipment", 20000, 0], ["Accounts payable", 0, 6000],
            ["Owner's capital", 0, 30000], ["Revenue", 0, 9000], ["Rent expense", 2000, 0], ["Salaries expense", 4000, 0]]
           if isinstance(r, (list, tuple)) and r]
    dr, cr = sum(a[1] for a in acc), sum(a[2] for a in acc)
    ok = abs(dr - cr) < 0.005
    rows = [rf"{esc(n)} & {money(d) if d else ''} & {money(c) if c else ''} \\" for n, d, c in acc]
    head = r"\Large\begin{tabular}{lrr}\hline \textbf{Account} & \textbf{Debit} & \textbf{Credit} \\ \hline "
    tot = (rf"\hline\hline \textbf{{Total}} & \textbf{{{money(dr)}}} & \textbf{{{money(cr)}}} \\ "
           rf"\multicolumn{{3}}{{c}}{{\cellcolor{{{'green' if ok else 'red'}!15}}{'balanced' if ok else 'NOT balanced: difference ' + money(abs(dr - cr))}}} \\")
    stages = [head + " ".join(rows[:k]) + r"\end{tabular}" for k in stage_counts(len(rows), 5)]
    stages.append(head + " ".join(rows) + tot + r"\end{tabular}")
    return {"stages": stages, "pkgs": ["colortbl"],
            "caption": f"debits {money(dr)} {'=' if ok else '≠'} credits {money(cr)}",
            "fallback": {"type": "table", "columns": ["Account", "Debit", "Credit"],
                         "rows": [[n, money(d) if d else "", money(c) if c else ""] for n, d, c in acc]}}


def spec_variance(v):
    items = [(str(r[0]), num(r[1]), num(r[2]), str(r[3] if len(r) > 3 else "expense").lower())
             for r in v.get("items") or [["Sales", 50000, 54000, "revenue"], ["Materials", 20000, 22500, "expense"],
                                         ["Labour", 15000, 14200, "expense"], ["Rent", 5000, 5000, "expense"]]
             if isinstance(r, (list, tuple)) and len(r) >= 3]
    rows = []
    fav = 0
    for n, b, a, kind in items:
        var = a - b
        good = (var > 0) if kind.startswith("rev") else (var < 0)
        tag = "F" if good else ("U" if var else "–")
        fav += 1 if good else 0
        col = "green!15" if good else "red!15" if var else "white"
        pct = f"{var / b * 100:+.1f}\\%" if b else ""
        rows.append(rf"{esc(n)} & {money(b)} & {money(a)} & \cellcolor{{{col}}}{money(var)} & {pct} & {tag} \\")
    head = (r"\Large\begin{tabular}{lrrrrc}\hline \textbf{Item} & \textbf{Budget} & \textbf{Actual} & \textbf{Variance} & "
            r"\textbf{\%} & \textbf{F/U} \\ \hline ")
    stages = [head + " ".join(rows[:k]) + r"\hline\end{tabular}" for k in stage_counts(len(rows), 6)]
    return {"stages": stages, "pkgs": ["colortbl"],
            "caption": "variance = actual − budget; F (favourable) = more revenue or less cost than planned, U = the opposite",
            "fallback": {"type": "table", "columns": ["Item", "Budget", "Actual", "Variance"],
                         "rows": [[n, money(b), money(a), money(a - b)] for n, b, a, _ in items]}}


# ======================================================================== business

def bcg_class(share, growth, g_cut=10.0):
    if share >= 1:
        return "Star" if growth >= g_cut else "Cash cow"
    return "Question mark" if growth >= g_cut else "Dog"


def spec_bcg(v):
    prods = [(str(r[0]), num(r[1]), num(r[2]), num(r[3] if len(r) > 3 else 10))
             for r in v.get("products") or [["Phone", 1.8, 15, 40], ["Laptop", 1.2, 4, 30], ["Watch", 0.4, 22, 10],
                                            ["Printer", 0.3, 2, 8]] if isinstance(r, (list, tuple)) and len(r) >= 3]
    g_cut = num(v.get("growth_cut"), 10)
    maxg = max(30, max(p[2] for p in prods) * 1.2)
    big = max(p[3] for p in prods) or 1
    X = lambda sh: 10 - max(0.0, min(10.0, (math.log10(max(sh, 0.1)) + 1) / 2 * 10))   # 10x .. 0.1x, high share left
    Y = lambda g: max(0.0, min(8.0, g / maxg * 8))
    grid = [r"\draw[very thick] (0,0) rectangle (10,8);",
            rf"\draw[thick, dashed] (5,0) -- (5,8); \draw[thick, dashed] (0,{Y(g_cut):.2f}) -- (10,{Y(g_cut):.2f});",
            r"\node[font=\LARGE, gray, anchor=north west] at (0.1,7.9) {Stars}; \node[font=\LARGE, gray, anchor=north east] at (9.9,7.9) {Question marks};",
            r"\node[font=\LARGE, gray, anchor=south west] at (0.1,0.1) {Cash cows}; \node[font=\LARGE, gray, anchor=south east] at (9.9,0.1) {Dogs};",
            r"\node[font=\Large, below] at (5,-0.3) {relative market share (high $\leftarrow$ $\rightarrow$ low)};",
            r"\node[font=\Large, rotate=90, above] at (-0.4,4) {market growth (\%)};"]
    cols = ["blue", "red", "green!60!black", "orange", "violet", "teal"]
    bubbles = []
    for i, (n, sh, g, rev) in enumerate(prods[:6]):
        r_ = 0.25 + 0.75 * math.sqrt(rev / big)
        bubbles.append(rf"\fill[{cols[i]}!35] ({X(sh):.2f},{Y(g):.2f}) circle ({r_:.2f}); \draw[{cols[i]}, thick] ({X(sh):.2f},{Y(g):.2f}) circle ({r_:.2f});"
                       rf"\node[font=\Large] at ({X(sh):.2f},{Y(g):.2f}) {{{esc(n)}}};")
    pic = lambda parts: r"\begin{tikzpicture}" + " ".join(parts) + r"\end{tikzpicture}"
    cls = {n: bcg_class(sh, g, g_cut) for n, sh, g, _ in prods}
    return {"stages": [pic(grid), pic(grid + bubbles)],
            "caption": "; ".join(f"{n}: {c}" for n, c in cls.items()) + " (bubble size = revenue)",
            "fallback": {"type": "table", "columns": ["Product", "Share", "Growth", "Class"],
                         "rows": [[n, f"{sh:g}", f"{g:g}%", cls[n]] for n, sh, g, _ in prods]}}


def ev_rollback(node):
    """Decision tree: chance nodes average by p, decision nodes take the best branch."""
    kids = node.get("children") or []
    if not kids:
        node["ev"] = num(node.get("payoff"), 0)
        return node["ev"]
    vals = [ev_rollback(k) for k in kids]
    if node.get("kind", "chance") == "decision":
        node["ev"] = max(vals)
        node["best"] = vals.index(node["ev"])
    else:
        node["ev"] = sum(num(k.get("p"), 1 / len(kids)) * x for k, x in zip(kids, vals))
    return node["ev"]


def _ev_forest(n, best=False, show=True):
    kind = n.get("kind", "chance") if n.get("children") else "end"
    shape = {"decision": "rectangle, fill=blue!12", "chance": "circle, fill=orange!15", "end": "rectangle, draw=none"}[kind]
    lab = esc(n.get("label") or "")
    if n.get("p") is not None:
        lab = f"p={num(n['p']):g}" + (r"\\" + lab if lab else "")
    val = (r"\\\textbf{" + money(round(n["ev"], 2)) + "}") if show and "ev" in n else (
        r"\\" + money(num(n.get("payoff"))) if kind == "end" else "")
    style = f"{shape}, draw, align=center, font=\\large" + (", line width=2pt, draw=red" if best else "")
    s = "[{" + (lab or r"\ ") + val + "}, " + style
    for i, k in enumerate(n.get("children") or []):
        s += " " + _ev_forest(k, best=(n.get("kind") == "decision" and n.get("best") == i), show=show)
    return s + "]"


def spec_decision(v):
    import copy
    tree = copy.deepcopy(v.get("tree") or {"kind": "decision", "label": "Launch?", "children": [
        {"label": "Launch", "kind": "chance", "children": [
            {"label": "high demand", "p": 0.6, "payoff": 500000}, {"label": "low demand", "p": 0.4, "payoff": -200000}]},
        {"label": "Don't launch", "payoff": 0}]})
    ev_rollback(tree)
    pre = r"\begin{forest} for tree={grow'=0, l sep=2.2cm, s sep=0.5cm, edge={thick}, anchor=west, child anchor=west, inner sep=5pt} "
    s1 = pre + _ev_forest(tree, show=False) + r" \end{forest}"
    s2 = pre + _ev_forest(tree, show=True) + r" \end{forest}"
    best = (tree.get("children") or [{}])[tree.get("best", 0)] if tree.get("kind") == "decision" else tree
    return {"stages": [s1, s2], "pkgs": ["forest"],
            "caption": f"roll back from the right: chance = Σ p × value, decision = best branch → "
                       f"choose '{best.get('label', '')}' (EV {money(round(tree['ev'], 2))})",
            "fallback": {"type": "list", "items": [f"EV = {tree['ev']:.2f}"]}}


FORCES = [("rivalry", "Competitive rivalry"), ("new_entrants", "Threat of new entrants"), ("suppliers", "Supplier power"),
          ("buyers", "Buyer power"), ("substitutes", "Threat of substitutes")]


def spec_porter(v):
    f = {k.lower().replace(" ", "_"): str(x).lower() for k, x in (v.get("forces") or {
        "rivalry": "high", "new_entrants": "low", "suppliers": "medium", "buyers": "high", "substitutes": "medium"}).items()}
    lvl = {"low": ("green", 1), "medium": ("orange", 2), "high": ("red", 3)}
    pos = {"rivalry": (0, 0), "new_entrants": (0, 4.2), "substitutes": (0, -4.2), "suppliers": (-7.5, 0), "buyers": (7.5, 0)}
    parts = []
    for key, name in FORCES:
        x, y = pos[key]
        col, _ = lvl.get(f.get(key, "medium"), ("orange", 2))
        notes = (v.get("notes") or {}).get(key, "")
        parts.append(rf"\node[draw={col}!70!black, fill={col}!15, very thick, rounded corners, minimum width=5.2cm, minimum height=2.4cm, "
                     rf"align=center, font=\Large] ({key}) at ({x},{y}) {{\textbf{{{name}}}\\{f.get(key, 'medium')}"
                     + (rf"\\\normalsize {esc(notes)}" if notes else "") + "};")
    arrows = [rf"\draw[-{{Latex[length=4mm]}}, line width=2pt] ({k}) -- (rivalry);" for k in ("new_entrants", "substitutes", "suppliers", "buyers")]
    score = sum(lvl.get(f.get(k, "medium"), ("", 2))[1] for k, _ in FORCES)
    verdict = "attractive (forces mostly weak)" if score <= 8 else "unattractive (forces mostly strong)" if score >= 12 else "moderately attractive"
    pic = lambda xs: r"\begin{tikzpicture}" + " ".join(xs) + r"\end{tikzpicture}"
    return {"stages": [pic(parts[:1]), pic(parts + arrows)], "libs": ["arrows.meta"],
            "caption": f"force strength {score} of 15 (low 1, medium 2, high 3): industry is {verdict}",
            "fallback": {"type": "table", "columns": ["Force", "Level"], "rows": [[n, f.get(k, "medium")] for k, n in FORCES]}}


# ======================================================================== finance

def spec_tvm(v):
    kind = str(v.get("kind") or "fv").lower()
    A = num(v.get("amount") or v.get("pv") or v.get("pmt"), 1000)
    r = num(v.get("rate"), 5)
    r = r / 100 if r > 1 else r
    n = int(num(v.get("n") or v.get("years"), 10))
    if kind == "pv":
        res = A / (1 + r) ** n
        lines = [r"PV &= \frac{FV}{(1+r)^n}", rf"&= \frac{{{A:,.2f}}}{{(1+{r:g})^{{{n}}}}}", rf"&= \boxed{{{res:,.2f}}}"]
        flows, lab = [0] * n + [A], "present value of a future amount"
    elif kind in ("annuity_fv", "fv_annuity"):
        res = A * ((1 + r) ** n - 1) / r
        lines = [r"FV &= PMT\cdot\frac{(1+r)^n-1}{r}", rf"&= {A:,.2f}\cdot\frac{{(1+{r:g})^{{{n}}}-1}}{{{r:g}}}", rf"&= \boxed{{{res:,.2f}}}"]
        flows, lab = [0] + [A] * n, "future value of an annuity"
    elif kind in ("annuity_pv", "pv_annuity"):
        res = A * (1 - (1 + r) ** -n) / r
        lines = [r"PV &= PMT\cdot\frac{1-(1+r)^{-n}}{r}", rf"&= {A:,.2f}\cdot\frac{{1-(1+{r:g})^{{-{n}}}}}{{{r:g}}}", rf"&= \boxed{{{res:,.2f}}}"]
        flows, lab = [0] + [A] * n, "present value of an annuity"
    else:
        res = A * (1 + r) ** n
        lines = [r"FV &= PV\,(1+r)^n", rf"&= {A:,.2f}\,(1+{r:g})^{{{n}}}", rf"&= \boxed{{{res:,.2f}}}"]
        flows, lab = [A] + [0] * n, "future value of a lump sum"
    m = min(n, 10)
    dx = 14 / max(m, 1)
    tl = [rf"\draw[thick, ->] (-0.3,0) -- ({m * dx + 0.8},0) node[right] {{year}};"]
    for t in range(m + 1):
        tt = t if t < m or m == n else n
        tl.append(rf"\draw ({t * dx},0.1) -- ({t * dx},-0.1) node[below, font=\large] {{{tt if t < m else n}}};")
        c = flows[tt] if tt < len(flows) else 0
        if c:
            tl.append(rf"\draw[-{{Latex[length=3mm]}}, line width=2pt, green!50!black] ({t * dx},0) -- ({t * dx},1.6) "
                      rf"node[above, font=\large] {{{money(c)}}};")
    target = 0 if kind.startswith("pv") or kind == "annuity_pv" else m
    tl.append(rf"\node[draw, fill=yellow!20, rounded corners, font=\Large] at ({target * dx},-1.4) {{{'PV' if 'pv' in kind else 'FV'} = {res:,.2f}}};")
    timeline = r"\begin{tikzpicture}" + " ".join(tl) + r"\end{tikzpicture}"
    stages = [r"\LARGE$\begin{aligned}" + r"\\[8pt]".join(lines[:k]) + r"\end{aligned}$" for k in range(1, 4)]
    stages.append(stages[-1] + r"\\[0.8cm]" + timeline)
    return {"stages": stages, "libs": ["arrows.meta"],
            "caption": f"{lab}: {res:,.2f} at {r * 100:g}% for {n} periods",
            "fallback": {"type": "equation", "lines": [f"{'PV' if 'pv' in kind else 'FV'} = {res:,.2f}"]}}


# ======================================================================== registration + rules

register("series_parallel", spec_series_parallel, {"voltage": 12, "network": {"series": [{"R": 100}, {"parallel": [{"R": 200}, {"R": 300}]}]}},
         ("resistor_network", "mixed_circuit"))
register("cantilever", spec_cantilever, {"length": 4, "loads": [{"P": 10, "at": 4}], "udl": 2}, ("cantilever_beam",))
register("truss", spec_truss, {"nodes": {"A": [0, 0], "B": [4, 0], "C": [8, 0], "D": [2, 3], "E": [6, 3]},
                               "members": [["A", "B"], ["B", "C"], ["A", "D"], ["D", "B"], ["B", "E"], ["E", "C"], ["D", "E"]],
                               "pin": "A", "roller": "C", "loads": [{"at": "B", "fy": -20}]}, ("method_of_joints",))
register("bode", spec_bode, {"G": "100/((s+1)*(s+10))"}, ("bode_plot", "frequency_response"))
register("mo_diagram", spec_mo, {"molecule": "O2"}, ("molecular_orbital", "mo_theory"))
register("mole_calc", spec_stoich, {"equation": "C3H8 + O2 -> CO2 + H2O", "given": {"C3H8": 44}, "find": "CO2"},
         ("mole_map", "mass_to_mass"))
register("logic_circuit", spec_logic, {"expression": "(A AND B) OR NOT C"}, ("gate_diagram", "boolean_circuit"))
register("chi_square", spec_chi, {"observed": [[30, 10], [20, 40]], "rows": ["Treatment", "Control"], "cols": ["Improved", "Not improved"]},
         ("chi_squared", "contingency_table"))
register("t_test", spec_t_test, {"mean1": 78, "sd1": 10, "n1": 30, "mean2": 72, "sd2": 12, "n2": 28}, ("two_sample_t", "welch"))
register("anova", spec_anova, {"groups": {"A": [4, 5, 6, 5], "B": [7, 8, 6, 9], "C": [5, 6, 5, 4]}}, ("one_way_anova",))
register("linear_programming", spec_lp, {"objective": [3, 5], "maximize": True, "constraints": [[1, 0, 4], [0, 2, 12], [3, 2, 18]]},
         ("lp", "feasible_region"))
register("surface_3d", spec_surface, {"expr": "x^2 - y^2", "x_range": [-2, 2]}, ("surface_plot", "3d_plot"))
register("polar_plot", spec_polar, {"expr": "1 + cos(t)"}, ("polar", "polar_curve"))
register("inventory_methods", spec_inventory, {"beginning": [100, 10], "purchases": [[200, 12], [150, 14]], "sold": 300},
         ("fifo_lifo", "inventory_costing"))
register("trial_balance", spec_trial_balance, {}, ())
register("budget_variance", spec_variance, {}, ("variance_analysis",))
register("bcg_matrix", spec_bcg, {}, ("growth_share_matrix",))
register("decision_ev", spec_decision, {}, ("decision_tree_ev", "expected_value_tree"))
register("porter_five", spec_porter, {}, ("five_forces", "porters_five_forces"))
register("time_value", spec_tvm, {"kind": "annuity_fv", "amount": 1000, "rate": 6, "n": 10}, ("tvm", "future_value", "annuity"))

RULES_LATEX2 = [
    (r"series[- ]parallel|combination circuit|equivalent resistance|resistors? in (series and parallel|parallel and series)", "series_parallel"),
    (r"cantilever", "cantilever"),
    (r"\btruss(es)?\b|method of joints|method of sections", "truss"),
    (r"\bbode\b|frequency response|gain margin|phase margin", "bode"),
    (r"molecular orbital|\bmo diagram|bond order|paramagnetic|diamagnetic", "mo_diagram"),
    (r"stoichiometr|grams? of .{1,40} (produced|formed|needed|required)|mole ratio|limiting (reagent|reactant)|theoretical yield", "mole_calc"),
    (r"logic (gate|circuit)s?|boolean (expression|function|algebra)|\band gate|\bor gate|\bnand\b|\bxor gate", "logic_circuit"),
    (r"chi[- ]?squared?|contingency table|test of independence|goodness of fit", "chi_square"),
    (r"\bt[- ]test|two[- ]sample t|welch|compare (the )?two means", "t_test"),
    (r"\banova\b|analysis of variance|f[- ]statistic", "anova"),
    (r"linear programming|feasible region|objective function|maximi[sz]e .{0,30}subject to", "linear_programming"),
    (r"surface plot|3d (surface|plot|graph)|saddle (point|surface)|function of two variables", "surface_3d"),
    (r"polar (graph|plot|curve|coordinates|equation)|cardioid|rose curve|lima[cç]on", "polar_plot"),
    (r"\bfifo\b|\blifo\b|weighted[- ]average (cost|method)|inventory (costing|valuation) method", "inventory_methods"),
    (r"trial balance", "trial_balance"),
    (r"budget (vs\.?|versus) actual|variance analysis|favou?rable (and|or) unfavou?rable|budget variance", "budget_variance"),
    (r"\bbcg\b|boston consulting|growth[- ]share matrix|cash cows?|question marks? and dogs", "bcg_matrix"),
    (r"decision tree analysis|expected monetary value|\bemv\b|expected value of .{0,30}decision|decision analysis", "decision_ev"),
    (r"porter'?s five forces|five forces|threat of (new entrants|substitutes)|bargaining power", "porter_five"),
    (r"time value of money|future value|present value of (an? )?(annuity|lump sum|amount)|compound(ed)? (annually|monthly)|annuit(y|ies)", "time_value"),
]
RULES_LATEX2 = [(re.compile(p, re.I), t) for p, t in RULES_LATEX2]


def rules_visual_latex2(text, low):
    for rx, typ in RULES_LATEX2:
        if rx.search(low):
            v = dict(GALLERY.get(typ, {"type": typ}))
            if typ == "mo_diagram":
                m = re.search(r"\b(li|be|b|c|n|o|f|ne)2\s*(\^?\d?[+-])?", low)
                if not m:
                    continue                         # S2, Cl2, NO+ ...: not a period-2 diatomic it can fill
                return {"type": typ, "molecule": m.group(1).capitalize() + "2" + (m.group(2) or "").replace("^", "")}
            if typ == "logic_circuit":
                m = re.search(r"(?:y|f|x|output)\s*=\s*([^\n.;]{3,60})", text, re.I)
                if m and re.search(r"[A-Za-z]", m.group(1)):
                    return {"type": typ, "expression": m.group(1).strip()}
            if typ == "time_value":
                k = ("annuity_pv" if re.search(r"present value of (an? )?annuit", low) else "annuity_fv" if "annuit" in low
                     else "pv" if "present value" in low else "fv")
                v = dict(v, kind=k)
            v["example"] = True
            return v
    return None


MENU2 = """  more LaTeX drawings (engine computes): series_parallel [voltage, network {series|parallel: [{R}...]}]
  cantilever [length, loads, udl]   truss [nodes, members, pin, roller, loads]   bode [G]   mo_diagram [molecule]
  mole_calc [equation, given {formula: grams}, find]   logic_circuit [expression]   chi_square [observed, rows, cols]
  t_test [mean1, sd1, n1, mean2, sd2, n2 | a, b]   anova [groups]   linear_programming [objective, constraints, maximize]
  surface_3d [expr in x, y]   polar_plot [expr in t]   inventory_methods [beginning, purchases, sold]
  trial_balance [accounts [[name, debit, credit]]]   budget_variance [items [[name, budget, actual, kind]]]
  bcg_matrix [products [[name, share, growth, revenue]]]   decision_ev [tree]   porter_five [forces]
  time_value [kind fv|pv|annuity_fv|annuity_pv, amount, rate, n]"""
