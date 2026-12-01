"""
StudyMate - textbook drawings typeset by LaTeX (latex_engine.py), for the subjects where a
LaTeX package draws them best. The ENGINE computes every number (totals, balances, NPV, IRR,
reactions, probabilities, beam moments ...); the AI or the rules only give the inputs.
Each drawing is built up in stages (one image per stage, shown one after another with the
narration), and has a hand-drawn fallback when no TeX engine is installed.

Chemistry     chem_structure [name | chemfig]  (chemfig: 40+ molecules by name)   lewis [molecule]
              reaction [equations: ["2H2 + O2 -> 2H2O"]]  (mhchem, atom balance checked)
Accounting    t_account [accounts: [{name, debits: [[label, amt]], credits: [...]}]]  (balances computed)
              journal_entry [entries: [{date, debits, credits, memo}]]  (debits = credits checked)
              balance_sheet [assets, liabilities, equity: [[name, amt]]]  (totals, A = L + E checked)
              income_statement [revenues, cogs, expenses, tax_rate]  (gross / operating / net income)
Business      swot [strengths, weaknesses, opportunities, threats]   org_tree [root: {label, children}]
              project_gantt [tasks: [{name, duration, after: [...]}]]  (schedule + critical path computed)
              pie_chart [slices: [[label, value]]]   column_chart [categories, series: [{name, values}]]
Finance       cash_flows [flows, rate]  (PV of each, NPV, IRR, payback)   bond_price [face, coupon, ytm, years]
              depreciation [cost, salvage, life, method]   ratios [values: {current_assets, ...}]
Maths         align [lines (LaTeX)]   matrix_calc [A, op det|inverse|rref|transpose|multiply, B]  (sympy)
              shaded_plot [functions: [{expr}], x_range, shade: {from, to}]  (area computed)
              number_line [points, intervals]
Physics       schematic [voltage, components: [{kind R|C|L|lamp, value}], arrangement series|parallel]
              energy_levels [levels, transitions]  (photon energy + wavelength computed)
Biology       pedigree [people: [{id, sex, affected, parents}]]   biomolecule [name]  (glucose, amino acids...)
              sequence_align [a, b]  (Needleman-Wunsch computed)
CS / Eng      pseudocode [title, lines]   bytefield [preset tcp|udp|ipv4|ethernet | fields]
              timing [preset dff | signals]  (D flip-flop Q computed at rising edges)
              dfa_run [states, start, accept, transitions, input]  (the run computed)
              uml_class [classes, relations]   block_diagram [forward, feedback, G, H]  (closed loop computed)
              beam [length, loads: [{P, at}]]  (reactions, shear, bending moment computed)
Stats / ML    distribution [dist normal|binomial|poisson|exponential|uniform, params, shade]  (probability)
              conf_interval [mean, sd, n, level]
Any           latex [code, packages]  (raw LaTeX from the AI, compiled first; refused if unsafe)
"""
import math
import re

import os

import visuals
from canvas import MUTED
from latex_engine import esc, render, render_pdf

# "native" (default): LaTeX lays it out, then it is redrawn as Excalidraw strokes that animate line by line.
# "image": the typeset picture is pasted in (exact textbook look, appears stage by stage).
LOOK = os.environ.get("STUDYMATE_LATEX_LOOK", "native").lower()

GALLERY = {}            # type -> example input (gallery + tests)


# ======================================================================== placing the images

def _place(cv, box, step, imgs, caption=""):
    """imgs: [(b64, w, h)], one per stage, drawn at the same place; each stays until the next."""
    from drawlib import _Track
    x0, y0, x1, y1 = box
    cap = 30 if caption else 0
    bw, bh = x1 - x0 - 20, y1 - y0 - 20 - cap
    W = max(i[1] for i in imgs)
    H = max(i[2] for i in imgs)
    s = min(bw / W, bh / H, 1.6)
    cv.rect(x0 + (x1 - x0 - W * s) / 2 - 10, y0 + (bh - H * s) / 2, W * s + 20, H * s + 20, step, "transparent",
            "#dee2e6", 1)
    for k, (b64, iw, ih) in enumerate(imgs):
        w, h = iw * s, ih * s
        x, y = x0 + (x1 - x0 - w) / 2, y0 + 10 + (bh - H * s) / 2
        fid = "tex" + __import__("hashlib").sha1(b64[:6000].encode()).hexdigest()[:21]
        cv.files[fid] = {"mimeType": "image/png", "id": fid, "created": 1, "dataURL": "data:image/png;base64," + b64}
        t = _Track(cv)
        cv._base("image", x, y, w, h, step + k, "transparent", "transparent", 1,
                 fileId=fid, status="saved", scale=[1, 1], crop=None)
        t.tag(until=None if k == len(imgs) - 1 else step + k + 1, fade=True)
    n = len(imgs)
    if caption:
        cv.text((x0 + x1) / 2, y0 + 10 + (bh + H * s) / 2 + 10, caption, step + n - 1, 18, MUTED, "center", "top",
                math=False)
    return step + n


def _fallback(cv, v, box, step, fb):
    if not fb:
        return step
    kind = visuals.kind_of(fb)
    return visuals.BUILDERS[kind](cv, fb, box, step)


def register(name, spec_fn, example=None, aliases=()):
    """spec_fn(v) -> {"stages": [body...], "pkgs": [...], "libs": [...], "pre": "", "caption": "",
    "fallback": visual}."""
    def build(cv, v, box, step):
        try:
            sp = spec_fn(v)
        except Exception as ex:
            print(f"[latex] {name}: bad input ({type(ex).__name__}: {str(ex)[:80]})")
            return step
        if not sp:
            return step
        cap = sp.get("caption", "")
        ex = GALLERY.get(name, {})
        if v.get("example") and all(v.get(k) == ex.get(k) for k in ex if k not in ("type", "example")):
            cap = "Example" + (": " + cap if cap else "")
        if LOOK != "image" and v.get("look") != "image":
            pdfs = [render_pdf(b, sp.get("pkgs", ()), sp.get("libs", ()), sp.get("pre", "")) for b in sp["stages"][:10]]
            if pdfs and all(pdfs):
                try:
                    from latex_native import draw_native
                    nxt = draw_native(cv, box, step, pdfs, cap)
                    if nxt is not None:
                        return nxt
                except Exception as e:
                    print(f"[latex] {name}: drawing it as strokes failed ({type(e).__name__}: {str(e)[:80]}); "
                          "the picture is used")
        imgs = []
        for body in sp["stages"][:10]:
            r = render(body, sp.get("pkgs", ()), sp.get("libs", ()), sp.get("pre", ""))
            if not r:
                imgs = []
                break
            imgs.append(r)
        if imgs:
            return _place(cv, box, step, imgs, cap)
        return _fallback(cv, v, box, step, sp.get("fallback"))
    if name in visuals.ALIASES or name in visuals.BUILDERS:
        raise ValueError(f"latexlib: '{name}' is already a drawing type")
    visuals.BUILDERS[name] = build
    for a in aliases:                       # never take over a name the engine already uses
        if a not in visuals.ALIASES and a not in visuals.BUILDERS:
            visuals.ALIASES[a] = name
    if example is not None:
        GALLERY[name] = dict(example, type=name)
    SPECS[name] = spec_fn
    return build


SPECS = {}


# ======================================================================== helpers

def num(x, d=0.0):
    try:
        if isinstance(x, str):
            x = x.replace(",", "").replace("$", "").replace("%", "").strip()
            if x.startswith("(") and x.endswith(")"):
                x = "-" + x[1:-1]
        return float(x)
    except Exception:
        return d


def money(x, sym=""):
    x = float(x)
    s = f"{abs(x):,.2f}".rstrip("0").rstrip(".") if abs(x - round(x)) > 1e-9 else f"{abs(x):,.0f}"
    return f"({sym}{s})" if x < 0 else f"{sym}{s}"


def pairs(xs):
    """[[label, amount]] or {label: amount} or [{"name", "amount"}] -> [(label, float)]."""
    if isinstance(xs, dict):
        xs = list(xs.items())
    out = []
    for it in xs or []:
        if isinstance(it, dict):
            lab = it.get("name") or it.get("label") or it.get("account") or ""
            amt = it.get("amount", it.get("value", it.get("amt", 0)))
        elif isinstance(it, (list, tuple)) and len(it) >= 2:
            lab, amt = it[0], it[1]
        else:
            continue
        out.append((str(lab), num(amt)))
    return out


def tm(s):
    return esc(s)


def _cum(items, n):
    return items[:n]


def stage_counts(n, most=8):
    """Which prefixes to show: 1..n, at most `most` stages (the last is always n)."""
    if n <= most:
        return list(range(1, n + 1))
    step = n / most
    return sorted({max(1, round(step * (i + 1))) for i in range(most)} | {n})


# ======================================================================== chemistry

MOLECULES = {   # name -> chemfig code (structural formulas as in a textbook)
    "water": r"H-[:37.5]O-[:-37.5]H",
    "ammonia": r"H-N(-[6]H)-H",
    "methane": r"H-C(-[2]H)(-[6]H)-H",
    "ethane": r"H-C(-[2]H)(-[6]H)-C(-[2]H)(-[6]H)-H",
    "propane": r"H-C(-[2]H)(-[6]H)-C(-[2]H)(-[6]H)-C(-[2]H)(-[6]H)-H",
    "butane": r"H-C(-[2]H)(-[6]H)-C(-[2]H)(-[6]H)-C(-[2]H)(-[6]H)-C(-[2]H)(-[6]H)-H",
    "ethene": r"H-[:150]C(-[:210]H)=C(-[:30]H)-[:-30]H",
    "ethylene": r"H-[:150]C(-[:210]H)=C(-[:30]H)-[:-30]H",
    "ethyne": r"H-C~C-H", "acetylene": r"H-C~C-H",
    "methanol": r"H-C(-[2]H)(-[6]H)-O-H",
    "ethanol": r"H-C(-[2]H)(-[6]H)-C(-[2]H)(-[6]H)-O-H",
    "formaldehyde": r"H-C(=[2]O)-H", "methanal": r"H-C(=[2]O)-H",
    "acetaldehyde": r"H-C(-[2]H)(-[6]H)-C(=[1]O)-[7]H", "ethanal": r"H-C(-[2]H)(-[6]H)-C(=[1]O)-[7]H",
    "acetone": r"H_3C-C(=[2]O)-CH_3", "propanone": r"H_3C-C(=[2]O)-CH_3",
    "formic acid": r"H-C(=[2]O)-O-H", "methanoic acid": r"H-C(=[2]O)-O-H",
    "acetic acid": r"H_3C-C(=[2]O)-O-H", "ethanoic acid": r"H_3C-C(=[2]O)-O-H",
    "carbon dioxide": r"O=C=O", "urea": r"H_2N-C(=[2]O)-NH_2",
    "benzene": r"*6(-=-=-=)", "phenol": r"*6(-=-=(-OH)-=)", "toluene": r"*6(-=-=(-CH_3)-=)",
    "cyclohexane": r"*6(------)",
    "chloromethane": r"H-C(-[2]H)(-[6]H)-Cl",
    "dimethyl ether": r"H_3C-O-CH_3", "diethyl ether": r"H_3C-CH_2-O-CH_2-CH_3",
    "ethyl acetate": r"H_3C-C(=[2]O)-O-CH_2-CH_3", "ester": r"R-C(=[2]O)-O-R'",
    "amide": r"R-C(=[2]O)-N(-[6]H)-H", "carboxylic acid": r"R-C(=[2]O)-O-H",
    "aldehyde": r"R-C(=[2]O)-H", "ketone": r"R-C(=[2]O)-R'", "alcohol": r"R-O-H", "amine": r"R-N(-[6]H)-H",
    "hydrogen peroxide": r"H-O-O-H", "hydrogen cyanide": r"H-C~N",
    "ethylene glycol": r"HO-CH_2-CH_2-OH", "glycerol": r"HO-CH_2-CH(-[6]OH)-CH_2-OH",
    # biology
    "glucose": r"[:-30]*6(-(-[:-90]OH)-(-[:-30]OH)-(-[:90]OH)-O-(-[:90]CH_2OH)-(-[:-90]H)-)",
    "glycine": r"H_2N-CH_2-C(=[2]O)-OH",
    "alanine": r"H_2N-CH(-[6]CH_3)-C(=[2]O)-OH",
    "amino acid": r"H_2N-C(-[2]R)(-[6]H)-C(=[2]O)-OH",
    "serine": r"H_2N-CH(-[6]CH_2OH)-C(=[2]O)-OH",
    "cysteine": r"H_2N-CH(-[6]CH_2SH)-C(=[2]O)-OH",
    "peptide bond": r"H_2N-CH(-[6]R_1)-C(=[2]O)-N(-[6]H)-CH(-[2]R_2)-C(=[6]O)-OH",
    "dipeptide": r"H_2N-CH(-[6]R_1)-C(=[2]O)-N(-[6]H)-CH(-[2]R_2)-C(=[6]O)-OH",
    "fatty acid": r"H_3C-CH_2-CH_2-CH_2-CH_2-CH_2-C(=[2]O)-OH",
    "lactic acid": r"H_3C-CH(-[6]OH)-C(=[2]O)-OH",
    "pyruvate": r"H_3C-C(=[2]O)-C(=[6]O)-O^{-}",
}
# Lewis structures drawn in plain TikZ (no chemfig module needed): atoms (symbol, x, y, lone-pair angles),
# bonds (i, j, order). Positions in cm.
_LW = {
    "h2o": ([("O", 0, 0, (45, 135)), ("H", -1.3, -1.0, ()), ("H", 1.3, -1.0, ())], [(0, 1, 1), (0, 2, 1)]),
    "nh3": ([("N", 0, 0, (90,)), ("H", -1.4, -0.7, ()), ("H", 1.4, -0.7, ()), ("H", 0, -1.6, ())],
            [(0, 1, 1), (0, 2, 1), (0, 3, 1)]),
    "co2": ([("O", -2, 0, (90, 270)), ("C", 0, 0, ()), ("O", 2, 0, (90, 270))], [(0, 1, 2), (1, 2, 2)]),
    "ch4": ([("C", 0, 0, ()), ("H", -1.6, 0, ()), ("H", 1.6, 0, ()), ("H", 0, 1.6, ()), ("H", 0, -1.6, ())],
            [(0, 1, 1), (0, 2, 1), (0, 3, 1), (0, 4, 1)]),
    "hcl": ([("H", -1.7, 0, ()), ("Cl", 0, 0, (0, 90, 270))], [(0, 1, 1)]),
    "hf": ([("H", -1.7, 0, ()), ("F", 0, 0, (0, 90, 270))], [(0, 1, 1)]),
    "o2": ([("O", -1, 0, (135, 225)), ("O", 1, 0, (45, 315))], [(0, 1, 2)]),
    "n2": ([("N", -1, 0, (180,)), ("N", 1, 0, (0,))], [(0, 1, 3)]),
    "f2": ([("F", -1, 0, (90, 180, 270)), ("F", 1, 0, (0, 90, 270))], [(0, 1, 1)]),
    "cl2": ([("Cl", -1.1, 0, (90, 180, 270)), ("Cl", 1.1, 0, (0, 90, 270))], [(0, 1, 1)]),
    "h2": ([("H", -0.9, 0, ()), ("H", 0.9, 0, ())], [(0, 1, 1)]),
    "hcn": ([("H", -2, 0, ()), ("C", 0, 0, ()), ("N", 2, 0, (0,))], [(0, 1, 1), (1, 2, 3)]),
    "ch2o": ([("C", 0, 0, ()), ("O", 0, 1.8, (45, 135)), ("H", -1.4, -1, ()), ("H", 1.4, -1, ())],
             [(0, 1, 2), (0, 2, 1), (0, 3, 1)]),
}
LEWIS_NAMES = {"water": "h2o", "ammonia": "nh3", "carbon dioxide": "co2", "methane": "ch4", "hydrogen chloride": "hcl",
               "hydrogen fluoride": "hf", "oxygen": "o2", "nitrogen": "n2", "fluorine": "f2", "chlorine": "cl2",
               "hydrogen": "h2", "hydrogen cyanide": "hcn", "formaldehyde": "ch2o"}
LEWIS = set(_LW) | set(LEWIS_NAMES)


def lewis_tikz(key):
    atoms, bonds = _LW[key]
    parts = []
    for k, (i, j, order) in enumerate(bonds):
        (_, x1, y1, _), (_, x2, y2, _) = atoms[i], atoms[j]
        dx, dy = x2 - x1, y2 - y1
        L = math.hypot(dx, dy) or 1
        ux, uy, nx, ny = dx / L, dy / L, -dy / L, dx / L
        r = 0.42
        for o in range(order):
            off = (o - (order - 1) / 2) * 0.16
            parts.append(rf"\draw[line width=1.6pt] ({x1 + ux * r + nx * off:.3f},{y1 + uy * r + ny * off:.3f}) -- "
                         rf"({x2 - ux * r + nx * off:.3f},{y2 - uy * r + ny * off:.3f});")
    for sym, x, y, lps in atoms:
        parts.append(rf"\node[font=\Huge] at ({x},{y}) {{{sym}}};")
        for ang in lps:
            a = math.radians(ang)
            cx, cy = x + 0.55 * math.cos(a), y + 0.55 * math.sin(a)
            px, py = -math.sin(a) * 0.11, math.cos(a) * 0.11
            parts.append(rf"\fill ({cx + px:.3f},{cy + py:.3f}) circle (2.2pt) ({cx - px:.3f},{cy - py:.3f}) circle (2.2pt);")
    shared = sum(o for _, _, o in bonds) * 2
    lone = sum(len(a[3]) for a in atoms) * 2
    return r"\begin{tikzpicture}" + " ".join(parts) + r"\end{tikzpicture}", shared, lone


def _mol_name(v):
    return str(v.get("name") or v.get("molecule") or "").strip().lower()


def spec_structure(v):
    code = str(v.get("chemfig") or "").strip()
    name = _mol_name(v)
    code = code or MOLECULES.get(name) or MOLECULES.get(name.rstrip("s"))
    if not code:
        return None
    label = v.get("label") or (name.title() if name else "")
    body = (r"\setchemfig{atom sep=2.2em}\Large " +
            (rf"\chemname{{\chemfig{{{code}}}}}{{{esc(label)}}}" if label else rf"\chemfig{{{code}}}"))
    return {"stages": [body], "pkgs": ["chemfig"],
            "fallback": {"type": "molecule", "formula": v.get("formula") or ""} if v.get("formula") else
            {"type": "list", "items": [label or "structure"]}}


def spec_lewis(v):
    name = _mol_name(v) or str(v.get("formula") or "").lower()
    key = name.replace(" ", "")
    key = key if key in _LW else LEWIS_NAMES.get(name)
    if not key:
        return None
    body, shared, lone = lewis_tikz(key)
    return {"stages": [body],
            "caption": f"Lewis structure of {v.get('formula') or name}: {shared} bonding electrons (lines), "
                       f"{lone} in lone pairs (dot pairs)",
            "fallback": {"type": "list", "items": [f"Lewis structure: {name}"]}}


ATOM = re.compile(r"([A-Z][a-z]?)(\d*)")


def _formula_atoms(f):
    """'Ca(OH)2' -> {'Ca': 1, 'O': 2, 'H': 2}; charges and states ignored."""
    f = re.sub(r"\((s|l|g|aq)\)", "", f)
    f = re.sub(r"\^?[+-]\d*$|\^\{?[+-]?\d*[+-]?\}?", "", f)
    stack = [{}]
    i = 0
    while i < len(f):
        c = f[i]
        if c in "([":
            stack.append({})
            i += 1
        elif c in ")]":
            m = re.match(r"\d+", f[i + 1:])
            k = int(m.group()) if m else 1
            top = stack.pop()
            for a, n in top.items():
                stack[-1][a] = stack[-1].get(a, 0) + n * k
            i += 1 + (len(m.group()) if m else 0)
        else:
            m = ATOM.match(f, i)
            if m and m.group(1):
                stack[-1][m.group(1)] = stack[-1].get(m.group(1), 0) + int(m.group(2) or 1)
                i = m.end()
            else:
                i += 1
    return stack[0]


def _side(s):
    tot = {}
    for term in re.split(r"\s\+\s|\s\+(?=\s*\d*[A-Z(\[])", s):
        term = term.strip()
        m = re.match(r"(\d+(?:/\d+)?)?\s*(.+)", term)
        if not m or not m.group(2):
            continue
        k = eval(m.group(1)) if m.group(1) else 1
        for a, n in _formula_atoms(m.group(2)).items():
            tot[a] = tot.get(a, 0) + n * k
    return tot


def balance_check(eq):
    parts = re.split(r"<=>|<->|->|→|⇌|=", eq)
    if len(parts) < 2:
        return None
    L, R = _side(parts[0]), _side(parts[-1])
    return L == R, L, R


def spec_reaction(v):
    eqs = v.get("equations") or ([v["equation"]] if v.get("equation") else [])
    eqs = [str(e).replace("→", "->").replace("⇌", "<=>") for e in eqs if str(e).strip()][:6]
    if not eqs:
        return None
    notes = []
    for e in eqs:
        b = balance_check(e)
        if b:
            notes.append("balanced" if b[0] else "NOT balanced: " + ", ".join(
                f"{a} {b[1].get(a, 0)} vs {b[2].get(a, 0)}" for a in sorted(set(b[1]) | set(b[2]))
                if b[1].get(a, 0) != b[2].get(a, 0)))
    cond = v.get("conditions") or []
    lines = []
    for i, e in enumerate(eqs):
        ce = e
        if i < len(cond) and cond[i] and "->" in ce:
            ce = ce.replace("->", f"->[{esc(cond[i])}]", 1)
        lines.append(rf"\ce{{{ce}}}")
    stages = [r"\Large\begin{tabular}{l}" + r"\\[10pt]".join(lines[:k]) + r"\end{tabular}"
              for k in stage_counts(len(lines))]
    cap = "; ".join(f"({i + 1}) {n}" for i, n in enumerate(notes)) if len(notes) > 1 else (notes[0] if notes else "")
    return {"stages": stages, "pkgs": ["mhchem"], "caption": "atoms each side: " + cap if cap else "",
            "fallback": {"type": "equation", "lines": eqs}}


# ======================================================================== accounting

def _t_table(name, dr, cr, show_bal=True):
    n = max(len(dr), len(cr), 1)
    rows = []
    for i in range(n):
        d = f"{esc(dr[i][0])} & {money(dr[i][1])}" if i < len(dr) else "&"
        c = f"{esc(cr[i][0])} & {money(cr[i][1])}" if i < len(cr) else "&"
        rows.append(f"{d} & {c}")
    sd, sc = sum(a for _, a in dr), sum(a for _, a in cr)
    bal = ""
    if show_bal and (dr or cr):
        rows.append(r"\cline{1-4}")
        tot = f"\\textbf{{Total}} & {money(sd)} & \\textbf{{Total}} & {money(sc)}"
        rows.append(tot)
        side = "debit" if sd >= sc else "credit"
        bal = (rf"\multicolumn{{4}}{{c}}{{\cellcolor{{{'green' if side == 'debit' else 'orange'}!15}}"
               rf"\textbf{{Balance: {money(abs(sd - sc))} {side}}}}}")
    out = []
    for r in rows:
        out.append(r if r.startswith(r"\cline") else r + r" \\")
    if bal:
        out.append(bal + r" \\")
    return (r"\begin{tabular}{lr|lr}" + rf"\multicolumn{{4}}{{c}}{{\large\textbf{{{esc(name)}}}}} \\ \hline\hline"
            + r"\multicolumn{2}{c|}{\textit{Debit (Dr)}} & \multicolumn{2}{c}{\textit{Credit (Cr)}} \\ \hline "
            + " ".join(out) + r"\end{tabular}")


def spec_t_account(v):
    accts = v.get("accounts") or ([v] if v.get("debits") or v.get("credits") else [])
    accts = [{"name": a.get("name") or a.get("account") or "Account", "dr": pairs(a.get("debits")),
              "cr": pairs(a.get("credits"))} for a in accts if isinstance(a, dict)][:4]
    if not accts:
        return None
    total = max(len(a["dr"]) + len(a["cr"]) for a in accts)
    stages = []
    for k in stage_counts(total, 6):
        cols = []
        for a in accts:
            seq = [("d", x) for x in a["dr"]] + [("c", x) for x in a["cr"]]
            shown = seq[:k]
            cols.append(_t_table(a["name"], [x for s, x in shown if s == "d"], [x for s, x in shown if s == "c"],
                                 show_bal=k == total))
        stages.append(r"\Large " + r"\hspace{1.2cm}".join(cols))
    bals = []
    for a in accts:
        d = sum(x for _, x in a["dr"]) - sum(x for _, x in a["cr"])
        bals.append(f"{a['name']}: {money(abs(d))} {'Dr' if d >= 0 else 'Cr'}")
    return {"stages": stages, "pkgs": ["array", "colortbl"], "caption": "balances: " + "; ".join(bals),
            "fallback": {"type": "table", "columns": ["Account", "Debits", "Credits", "Balance"],
                         "rows": [[a["name"], money(sum(x for _, x in a["dr"])), money(sum(x for _, x in a["cr"])), b.split(": ")[1]]
                                  for a, b in zip(accts, bals)]}}


def spec_journal(v):
    ents = [e for e in v.get("entries") or ([v] if v.get("debits") else []) if isinstance(e, dict)][:6]
    if not ents:
        return None
    rows, ok = [], []
    for e in ents:
        dr, cr = pairs(e.get("debits")), pairs(e.get("credits"))
        ok.append(abs(sum(a for _, a in dr) - sum(a for _, a in cr)) < 0.005)
        part = []
        for i, (a, x) in enumerate(dr):
            part.append(f"{esc(e.get('date', '')) if i == 0 else ''} & {esc(a)} & {money(x)} & \\\\")
        for a, x in cr:
            part.append(rf" & \hspace{{1.2em}}{esc(a)} & & {money(x)} \\")
        if e.get("memo"):
            part.append(rf" & \textit{{\small ({esc(e['memo'])})}} & & \\")
        rows.append(" ".join(part) + r" \hline")
    head = r"\begin{tabular}{llrr}\hline \textbf{Date} & \textbf{Account} & \textbf{Debit} & \textbf{Credit} \\ \hline\hline "
    stages = [r"\Large " + head + " ".join(rows[:k]) + r"\end{tabular}" for k in range(1, len(rows) + 1)]
    cap = "every entry: debits = credits" if all(ok) else \
        "entry " + ", ".join(str(i + 1) for i, o in enumerate(ok) if not o) + " does NOT balance (debits ≠ credits)"
    return {"stages": stages, "caption": cap,
            "fallback": {"type": "table", "columns": ["Date", "Account", "Debit", "Credit"],
                         "rows": [[e.get("date", ""), a, money(x), ""] for e in ents for a, x in pairs(e.get("debits"))] +
                                 [["", "  " + a, "", money(x)] for e in ents for a, x in pairs(e.get("credits"))]}}


def _section(title, items, total_label):
    rows = [rf"\hspace{{1em}}{esc(a)} & {money(x)} \\" for a, x in items]
    t = sum(x for _, x in items)
    return ([rf"\multicolumn{{2}}{{l}}{{\textbf{{{esc(title)}}}}} \\"] + rows +
            [rf"\cline{{2-2}} \textbf{{{esc(total_label)}}} & \textbf{{{money(t)}}} \\[4pt]"]), t


def _group(v, key):
    x = v.get(key)
    if isinstance(x, dict) and any(isinstance(val, (list, dict)) for val in x.values()):
        out = []
        for sub, items in x.items():
            out.append((sub.replace("_", " ").title(), pairs(items)))
        return out
    return [(key.title(), pairs(x))]


def spec_balance_sheet(v):
    A, L, E = _group(v, "assets"), _group(v, "liabilities"), _group(v, "equity")
    if not any(i for _, i in A):
        return None
    secs, totals = [], {}
    for name, groups in (("Assets", A), ("Liabilities", L), ("Equity", E)):
        rows, tot = [], 0
        for sub, items in groups:
            r, t = _section(sub, items, f"Total {sub.lower()}")
            rows += r
            tot += t
        if len(groups) > 1:
            rows.append(rf"\hline \textbf{{Total {name.lower()}}} & \textbf{{{money(tot)}}} \\[6pt]")
        secs.append(rows)
        totals[name] = tot
    le = totals["Liabilities"] + totals["Equity"]
    ok = abs(totals["Assets"] - le) < 0.005
    check = (rf"\hline\hline \textbf{{Liabilities + Equity}} & \textbf{{{money(le)}}} \\ "
             rf"\multicolumn{{2}}{{c}}{{\cellcolor{{{'green' if ok else 'red'}!15}}"
             rf"{money(totals['Assets'])} {'=' if ok else r'$\neq$'} {money(le)}: "
             rf"{'balances' if ok else 'does not balance'}}} \\")
    title = rf"\multicolumn{{2}}{{c}}{{\large\textbf{{{esc(v.get('company') or 'Balance Sheet')}}}}} \\ " + \
        (rf"\multicolumn{{2}}{{c}}{{\small {esc(v.get('date'))}}} \\" if v.get("date") else "") + r"\hline "
    stages, acc = [], []
    for part in secs + [[check]]:
        acc += part
        stages.append(r"\Large\begin{tabular}{lr}" + title + " ".join(acc) + r"\end{tabular}")
    return {"stages": stages, "pkgs": ["colortbl"],
            "caption": f"Assets {money(totals['Assets'])} = Liabilities {money(totals['Liabilities'])} + "
                       f"Equity {money(totals['Equity'])}" + ("" if ok else "  (does NOT balance)"),
            "fallback": {"type": "table", "columns": ["", "Amount"],
                         "rows": [[k, money(t)] for k, t in totals.items()] + [["L + E", money(le)]]}}


def spec_income(v):
    rev = pairs(v.get("revenues") or v.get("revenue") or ([["Sales", v["sales"]]] if v.get("sales") else []))
    if not rev:
        return None
    cogs = num(v.get("cogs") or v.get("cost_of_goods_sold"), 0)
    exps = pairs(v.get("expenses") or v.get("operating_expenses"))
    other = pairs(v.get("other") or [])
    tax_rate = num(v.get("tax_rate"), 0)
    tax_rate = tax_rate / 100 if tax_rate > 1 else tax_rate
    R = sum(x for _, x in rev)
    GP = R - cogs
    OE = sum(x for _, x in exps)
    OI = GP - OE
    EBT = OI + sum(x for _, x in other)
    tax = max(0.0, EBT * tax_rate)
    NI = EBT - tax
    blocks = []
    blocks.append([rf"\hspace{{1em}}{esc(a)} & {money(x)} \\" for a, x in rev] +
                  [rf"\cline{{2-2}}\textbf{{Total revenue}} & \textbf{{{money(R)}}} \\"])
    if cogs:
        blocks.append([rf"Less: cost of goods sold & ({money(cogs)}) \\",
                       rf"\hline\textbf{{Gross profit}} & \textbf{{{money(GP)}}} \\[4pt]"])
    if exps:
        blocks.append([r"\multicolumn{2}{l}{\textit{Operating expenses}} \\"] +
                      [rf"\hspace{{1em}}{esc(a)} & ({money(x)}) \\" for a, x in exps] +
                      [rf"\hline\textbf{{Operating income}} & \textbf{{{money(OI)}}} \\[4pt]"])
    if other:
        blocks.append([rf"\hspace{{1em}}{esc(a)} & {money(x)} \\" for a, x in other] +
                      [rf"\hline\textbf{{Income before tax}} & \textbf{{{money(EBT)}}} \\"])
    if tax_rate:
        blocks.append([rf"Income tax ({tax_rate * 100:g}\%) & ({money(tax)}) \\"])
    blocks.append([rf"\hline\hline\rowcolor{{{'green' if NI >= 0 else 'red'}!15}}\textbf{{Net income}} & "
                   rf"\textbf{{{money(NI)}}} \\"])
    title = rf"\multicolumn{{2}}{{c}}{{\large\textbf{{{esc(v.get('company') or 'Income Statement')}}}}} \\ " + \
        (rf"\multicolumn{{2}}{{c}}{{\small {esc(v.get('period'))}}} \\" if v.get("period") else "") + r"\hline "
    stages, acc = [], []
    for b in blocks:
        acc += b
        stages.append(r"\Large\begin{tabular}{lr}" + title + " ".join(acc) + r"\end{tabular}")
    margin = NI / R * 100 if R else 0
    return {"stages": stages, "pkgs": ["colortbl"],
            "caption": f"net income {money(NI)} = {margin:.1f}% of revenue" + (f"; gross margin {GP / R * 100:.1f}%" if cogs and R else ""),
            "fallback": {"type": "table", "columns": ["", "Amount"],
                         "rows": [["Revenue", money(R)], ["Gross profit", money(GP)], ["Operating income", money(OI)],
                                  ["Net income", money(NI)]]}}


# ======================================================================== business

def spec_swot(v):
    q = [("Strengths", "green", v.get("strengths")), ("Weaknesses", "red", v.get("weaknesses")),
         ("Opportunities", "blue", v.get("opportunities")), ("Threats", "orange", v.get("threats"))]
    if not any(x for _, _, x in q):
        return None
    pos = [(0, 0), (8.2, 0), (0, -5.4), (8.2, -5.4)]
    nodes = []
    for (name, col, items), (x, y) in zip(q, pos):
        its = r"\\[2pt] ".join(r"$\bullet$ " + esc(i) for i in (items or [])[:5]) or r"\ "
        nodes.append(rf"\node[draw={col}!70!black, fill={col}!12, rounded corners, minimum width=7.8cm, minimum height=5cm,"
                     rf" text width=7.2cm, align=left, anchor=north west, line width=1.5pt] at ({x},{y})"
                     rf" {{\textbf{{\huge {name}}}\\[8pt]\Large {its}}};")
    labels = [r"\node[font=\large\bfseries, gray] at (7.95,0.5) {Internal};",
              r"\node[font=\large\bfseries, gray] at (7.95,-10.9) {External};"]
    stages = [r"\begin{tikzpicture}" + " ".join(nodes[:k] + (labels if k == 4 else [])) + r"\end{tikzpicture}"
              for k in range(1, 5)]
    return {"stages": stages, "fallback": {"type": "table", "columns": ["Strengths", "Weaknesses", "Opportunities", "Threats"],
                                           "rows": [[(x or [""])[i] if i < len(x or []) else "" for _, _, x in q]
                                                    for i in range(max(len(x or []) for _, _, x in q))]}}


def _forest(node, depth=0):
    lab = node.get("label") or node.get("name") or "" if isinstance(node, dict) else str(node)
    kids = node.get("children") or [] if isinstance(node, dict) else []
    return "[{" + esc(lab) + "}" + "".join(_forest(c, depth + 1) for c in kids[:8]) + "]"


def _depth(node):
    kids = node.get("children") or [] if isinstance(node, dict) else []
    return 1 + max([_depth(k) for k in kids] or [0])


def spec_org_chart(v):
    root = v.get("root") or v.get("tree")
    if not isinstance(root, dict):
        return None
    d = min(_depth(root), 5)
    stages = []
    for k in range(1, d + 1):
        def cut(n, lvl):
            if not isinstance(n, dict):
                n = {"label": str(n)}
            return {"label": n.get("label") or n.get("name") or "",
                    "children": [cut(c, lvl + 1) for c in (n.get("children") or [])] if lvl < k else []}
        stages.append(r"\begin{forest} for tree={draw, rounded corners, fill=blue!8, font=\large, align=center, "
                      r"edge={thick}, l sep=1.2cm, s sep=0.6cm, inner sep=6pt, parent anchor=south, child anchor=north, "
                      r"edge path={\noexpand\path[\forestoption{edge}] (!u.parent anchor) -- +(0,-0.5) -| (.child anchor)"
                      r"\forestoption{edge label};}} " + _forest(cut(root, 1)) + r" \end{forest}")
    return {"stages": stages, "pkgs": ["forest"], "fallback": {"type": "tree", "root": root}}


def schedule(tasks):
    """Earliest start / finish from 'after' dependencies + the critical path."""
    T = {}
    for i, t in enumerate(tasks):
        name = str(t.get("name") or f"Task {i + 1}")
        T[name] = {"d": max(0.0, num(t.get("duration"), 1)), "after": [str(a) for a in (t.get("after") or [])],
                   "start": t.get("start")}
    es = {}

    def ES(n, seen=()):
        if n in es:
            return es[n]
        if n in seen:
            return 0
        t = T[n]
        if t["start"] is not None and not t["after"]:
            es[n] = num(t["start"], 0)
        else:
            es[n] = max([ES(a, seen + (n,)) + T[a]["d"] for a in t["after"] if a in T] or [0])
        return es[n]
    for n in T:
        ES(n)
    end = max(es[n] + T[n]["d"] for n in T)
    lf = {}

    def LF(n):
        if n in lf:
            return lf[n]
        succ = [m for m in T if n in T[m]["after"]]
        lf[n] = min([LF(m) - T[m]["d"] for m in succ] or [end])
        return lf[n]
    crit = [n for n in T if abs(LF(n) - (es[n] + T[n]["d"])) < 1e-9]
    return T, es, end, crit


def spec_gantt(v):
    tasks = [t for t in v.get("tasks") or [] if isinstance(t, dict)][:12]
    if not tasks:
        return None
    T, es, end, crit = schedule(tasks)
    unit = v.get("unit") or "week"
    E = int(math.ceil(end))
    width = max(0.45, min(1.0, 14 / max(E, 1)))
    rows = []
    for n, t in T.items():
        s, f = es[n] + 1, es[n] + t["d"]
        col = "red!60" if n in crit else "blue!40"
        if t["d"] <= 0:
            rows.append(rf"\ganttmilestone{{{esc(n)}}}{{{int(es[n])}}} \\")
        else:
            rows.append(rf"\ganttbar[bar/.append style={{fill={col}}}]{{{esc(n)}}}{{{s:g}}}{{{f:g}}} \\")
    head = (rf"\begin{{ganttchart}}[hgrid, vgrid, x unit={width}cm, y unit chart=0.75cm, bar height=0.6, "
            rf"title label font=\small, bar label font=\large]{{1}}{{{max(E, 1)}}}"
            rf"\gantttitle{{{esc(unit.title())}s}}{{{max(E, 1)}}} \\ \gantttitlelist{{1,...,{max(E, 1)}}}{{1}} \\ ")
    stages = [head + " ".join(rows[:k]).rstrip(r" \\") + r"\end{ganttchart}" for k in stage_counts(len(rows), 6)]
    return {"stages": stages, "pkgs": ["pgfgantt"],
            "caption": f"project takes {end:g} {unit}s; critical path (red): {' → '.join(n for n in T if n in crit)}",
            "fallback": {"type": "table", "columns": ["Task", "Start", "Finish", "Critical"],
                         "rows": [[n, f"{es[n]:g}", f"{es[n] + T[n]['d']:g}", "yes" if n in crit else ""] for n in T]}}


def spec_pie(v):
    sl = pairs(v.get("slices") or v.get("data"))
    sl = [(a, x) for a, x in sl if x > 0][:8]
    if not sl:
        return None
    tot = sum(x for _, x in sl)
    items = ", ".join(f"{x / tot * 100:.1f}/{{{esc(a)}}}" for a, x in sl)
    body = rf"\begin{{tikzpicture}}\pie[radius=3.2, text=legend, sum=auto, after number=\%, font=\large]{{{items}}}\end{{tikzpicture}}"
    big = max(sl, key=lambda p: p[1])
    return {"stages": [body], "pkgs": ["pgf-pie"],
            "caption": f"total {money(tot)}; largest: {big[0]} ({big[1] / tot * 100:.1f}%)",
            "fallback": {"type": "table", "columns": ["", "share"], "rows": [[a, f"{x / tot * 100:.1f}%"] for a, x in sl]}}


def spec_bar(v):
    cats = [str(c) for c in v.get("categories") or []][:12]
    ser = [s for s in v.get("series") or [] if isinstance(s, dict)][:4]
    if not cats or not ser:
        return None
    plots = []
    for s in ser:
        vals = [num(x) for x in (s.get("values") or [])][:len(cats)]
        coords = " ".join(f"({{{esc(c)}}},{y:g})" for c, y in zip(cats, vals))
        plots.append(rf"\addplot coordinates {{{coords}}};")
    leg = r"\legend{" + ",".join(esc(s.get("name") or f"series {i + 1}") for i, s in enumerate(ser)) + "}" if len(ser) > 1 else ""
    ax = (rf"\begin{{axis}}[ybar, width=16cm, height=9cm, symbolic x coords={{{','.join('{' + esc(c) + '}' for c in cats)}}}, "
          rf"xtick=data, x tick label style={{rotate=20, anchor=east, font=\large}}, nodes near coords, ymin=0, "
          rf"enlarge x limits=0.12, ylabel={{{esc(v.get('ylabel', ''))}}}, legend style={{at={{(0.5,1.02)}}, anchor=south, legend columns=-1}}]")
    stages = [r"\begin{tikzpicture}" + ax + " ".join(plots[:k]) + (leg if k == len(plots) else "") + r"\end{axis}\end{tikzpicture}"
              for k in range(1, len(plots) + 1)]
    return {"stages": stages, "pkgs": ["pgfplots"],
            "fallback": {"type": "table", "columns": [""] + cats,
                         "rows": [[s.get("name", "")] + [f"{num(x):g}" for x in s.get("values") or []] for s in ser]}}


# ======================================================================== finance

def npv(rate, flows):
    return sum(c / (1 + rate) ** t for t, c in enumerate(flows))


def irr(flows):
    if not (any(c < 0 for c in flows) and any(c > 0 for c in flows)):
        return None
    lo, hi = -0.99, 10.0
    f_lo = npv(lo, flows)
    if f_lo * npv(hi, flows) > 0:
        return None
    for _ in range(200):
        mid = (lo + hi) / 2
        f = npv(mid, flows)
        if abs(f) < 1e-9:
            break
        if f_lo * f < 0:
            hi = mid
        else:
            lo, f_lo = mid, f
    return (lo + hi) / 2


def spec_cash_flows(v):
    flows = [num(x) for x in v.get("flows") or v.get("cash_flows") or []][:11]
    if len(flows) < 2:
        return None
    r = num(v.get("rate"), 10)
    r = r / 100 if r > 1 else r
    n = len(flows)
    big = max(abs(c) for c in flows) or 1
    pv = [c / (1 + r) ** t for t, c in enumerate(flows)]
    NPV, IRR = sum(pv), irr(flows)
    cum, pay = 0.0, None
    for t, c in enumerate(flows):
        prev = cum
        cum += c
        if pay is None and t > 0 and prev < 0 <= cum:
            pay = t - 1 + (-prev / c if c else 0)
    dx = min(3.2, 16 / n)
    low = -max([2.6 * abs(c) / big + 0.2 for c in flows if c < 0] or [0]) - 1.0
    arrows, pvs = [], []
    for t, c in enumerate(flows):
        x = t * dx
        h = 2.6 * abs(c) / big + 0.2
        col = "green!50!black" if c >= 0 else "red!70!black"
        y = h if c >= 0 else -h
        arrows.append(rf"\draw[-{{Latex[length=3mm]}}, line width=2pt, {col}] ({x},0) -- ({x},{y:.2f}) "
                      rf"node[{'above' if c >= 0 else 'below'}, font=\Large] {{{money(c)}}};")
        pvs.append(rf"\node[font=\large, blue!70!black, align=center] at ({x},{low - 0.9:.2f}) "
                   rf"{{PV\\{money(round(pv[t], 2))}}};")
    axis = (rf"\draw[thick, ->] (-0.4,0) -- ({(n - 1) * dx + 0.8},0) node[right] {{year}};" +
            " ".join(rf"\draw ({t * dx},0.08) -- ({t * dx},-0.08) node[below right=-1pt, font=\small] {{{t}}};" for t in range(n)))
    res = (rf"\node[draw, fill=yellow!15, rounded corners, font=\LARGE, align=left, anchor=north west] at (-0.5,{low - 1.9:.2f}) "
           rf"{{NPV at {r * 100:g}\% $=$ {money(round(NPV, 2))}"
           + (rf"\quad IRR $=$ {IRR * 100:.2f}\%" if IRR is not None else "")
           + (rf"\quad payback $\approx$ {pay:.2f} years" if pay is not None else "") + "};")
    s1 = r"\begin{tikzpicture}" + axis + " ".join(arrows) + r"\end{tikzpicture}"
    s2 = r"\begin{tikzpicture}" + axis + " ".join(arrows + pvs) + r"\end{tikzpicture}"
    s3 = r"\begin{tikzpicture}" + axis + " ".join(arrows + pvs) + res + r"\end{tikzpicture}"
    return {"stages": [s1, s2, s3], "libs": ["arrows.meta"],
            "caption": f"each PV = cash flow / (1 + {r:g})^year; NPV {'> 0: accept' if NPV > 0 else '< 0: reject' if NPV < 0 else '= 0'}",
            "fallback": {"type": "table", "columns": ["Year", "Cash flow", "PV"],
                         "rows": [[t, money(c), money(round(p, 2))] for t, (c, p) in enumerate(zip(flows, pv))] +
                                 [["NPV", "", money(round(NPV, 2))]]}}


def spec_bond(v):
    F = num(v.get("face"), 1000)
    c = num(v.get("coupon"), 5)
    c = c / 100 if c > 1 else c
    y = num(v.get("ytm") or v.get("yield"), 6)
    y = y / 100 if y > 1 else y
    n = int(num(v.get("years"), 10))
    m = int(num(v.get("frequency"), 1)) or 1
    C, i, N = F * c / m, y / m, n * m
    pv_c = C * (1 - (1 + i) ** -N) / i if i else C * N
    pv_f = F / (1 + i) ** N
    P = pv_c + pv_f
    kind = "premium" if P > F + 0.005 else "discount" if P < F - 0.005 else "par"
    lines = [rf"P &= \sum_{{t=1}}^{{{N}}} \frac{{C}}{{(1+i)^t}} + \frac{{F}}{{(1+i)^{{{N}}}}}",
             rf"C &= {F:g}\times {c:g}/{m} = {C:,.2f},\quad i = {y:g}/{m} = {i:g}",
             rf"P &= {C:,.2f}\cdot\frac{{1-(1+{i:g})^{{-{N}}}}}{{{i:g}}} + \frac{{{F:,.0f}}}{{(1+{i:g})^{{{N}}}}}",
             rf"P &= {pv_c:,.2f} + {pv_f:,.2f} = \boxed{{{P:,.2f}}}"]
    stages = [r"\LARGE$\begin{aligned}" + r"\\[6pt]".join(lines[:k]) + r"\end{aligned}$" for k in range(1, 5)]
    return {"stages": stages,
            "caption": f"price {P:,.2f}: a {kind} bond (coupon {c * 100:g}% {'>' if c > y else '<' if c < y else '='} yield {y * 100:g}%)",
            "fallback": {"type": "equation", "lines": [f"P = {pv_c:,.2f} + {pv_f:,.2f} = {P:,.2f}"]}}


def spec_depreciation(v):
    cost, salv, life = num(v.get("cost"), 10000), num(v.get("salvage"), 0), max(1, int(num(v.get("life"), 5)))
    meth = str(v.get("method") or "straight_line").lower()
    rows, book = [], cost
    for yr in range(1, life + 1):
        if "double" in meth or "declin" in meth or meth == "ddb":
            d = min(book * 2 / life, max(0.0, book - salv))
            if yr == life:
                d = max(0.0, book - salv)
            name = "double-declining balance"
        elif "sum" in meth or "syd" in meth:
            d = (cost - salv) * (life - yr + 1) / (life * (life + 1) / 2)
            name = "sum-of-the-years'-digits"
        else:
            d = (cost - salv) / life
            name = "straight-line"
        acc = cost - book + d
        book -= d
        rows.append((yr, d, acc, book))
    tab = (r"\begin{tabular}{crrr}\hline \textbf{Year} & \textbf{Depreciation} & \textbf{Accumulated} & \textbf{Book value} \\ \hline "
           + rf"0 & & & {money(cost)} \\ ")
    body = [rf"{y} & {money(round(d, 2))} & {money(round(a, 2))} & {money(round(b, 2))} \\" for y, d, a, b in rows]
    coords = "(0,%g) " % cost + " ".join(f"({y},{b:.2f})" for y, _, _, b in rows)
    plot = (r"\begin{tikzpicture}\begin{axis}[width=8cm, height=6cm, xlabel=year, ylabel=book value, ymin=0, grid=major]"
            rf"\addplot[very thick, blue, mark=*] coordinates {{{coords}}};\end{{axis}}\end{{tikzpicture}}")
    stages = []
    for k in stage_counts(len(body), 5):
        stages.append(r"\Large" + tab + " ".join(body[:k]) + r"\hline\end{tabular}" +
                      (r"\hspace{1cm}\raisebox{-2.5cm}{" + plot + "}" if k == len(body) else ""))
    return {"stages": stages, "pkgs": ["pgfplots"],
            "caption": f"{name}: cost {money(cost)}, salvage {money(salv)}, {life} years",
            "fallback": {"type": "table", "columns": ["Year", "Depreciation", "Book value"],
                         "rows": [[y, money(round(d, 2)), money(round(b, 2))] for y, d, _, b in rows]}}


RATIOS = [  # name, formula (LaTeX), needs, fn
    ("Current ratio", r"\frac{\text{current assets}}{\text{current liabilities}}", ("current_assets", "current_liabilities"),
     lambda g: g("current_assets") / g("current_liabilities")),
    ("Quick ratio", r"\frac{\text{current assets} - \text{inventory}}{\text{current liabilities}}",
     ("current_assets", "inventory", "current_liabilities"), lambda g: (g("current_assets") - g("inventory")) / g("current_liabilities")),
    ("Debt to equity", r"\frac{\text{total liabilities}}{\text{equity}}", ("total_liabilities", "equity"),
     lambda g: g("total_liabilities") / g("equity")),
    ("Net profit margin", r"\frac{\text{net income}}{\text{revenue}}", ("net_income", "revenue"),
     lambda g: g("net_income") / g("revenue") * 100),
    ("Gross margin", r"\frac{\text{revenue} - \text{COGS}}{\text{revenue}}", ("revenue", "cogs"),
     lambda g: (g("revenue") - g("cogs")) / g("revenue") * 100),
    ("Return on assets", r"\frac{\text{net income}}{\text{total assets}}", ("net_income", "total_assets"),
     lambda g: g("net_income") / g("total_assets") * 100),
    ("Return on equity", r"\frac{\text{net income}}{\text{equity}}", ("net_income", "equity"),
     lambda g: g("net_income") / g("equity") * 100),
    ("Asset turnover", r"\frac{\text{revenue}}{\text{total assets}}", ("revenue", "total_assets"),
     lambda g: g("revenue") / g("total_assets")),
    ("Inventory turnover", r"\frac{\text{COGS}}{\text{inventory}}", ("cogs", "inventory"), lambda g: g("cogs") / g("inventory")),
    ("Times interest earned", r"\frac{\text{EBIT}}{\text{interest expense}}", ("ebit", "interest_expense"),
     lambda g: g("ebit") / g("interest_expense")),
    ("Earnings per share", r"\frac{\text{net income}}{\text{shares}}", ("net_income", "shares"),
     lambda g: g("net_income") / g("shares")),
    ("Price to earnings", r"\frac{\text{share price}}{\text{EPS}}", ("price", "net_income", "shares"),
     lambda g: g("price") / (g("net_income") / g("shares"))),
]
PERCENT = {"Net profit margin", "Gross margin", "Return on assets", "Return on equity"}


def spec_ratios(v):
    vals = {re.sub(r"\W+", "_", str(k).lower()).strip("_"): num(x) for k, x in (v.get("values") or v).items()
            if k != "type" and not isinstance(x, (list, dict))}
    g = vals.__getitem__
    rows = []
    for name, f, need, fn in RATIOS:
        if all(vals.get(k) not in (None,) and k in vals for k in need):
            try:
                r = fn(g)
            except ZeroDivisionError:
                continue
            rows.append((name, f, r))
    if not rows:
        return None
    body = [rf"{esc(n)} & ${f}$ & \textbf{{{r:,.2f}{'\\%' if n in PERCENT else ''}}} \\[6pt]" for n, f, r in rows[:8]]
    head = r"\begin{tabular}{llr}\hline \textbf{Ratio} & \textbf{Formula} & \textbf{Value} \\ \hline "
    stages = [r"\Large" + head + " ".join(body[:k]) + r"\hline\end{tabular}" for k in stage_counts(len(body), 6)]
    return {"stages": stages, "fallback": {"type": "table", "columns": ["Ratio", "Value"],
                                           "rows": [[n, f"{r:,.2f}"] for n, _, r in rows]}}


# ======================================================================== maths

def spec_align(v):
    lines = [str(x).strip().strip("$") for x in v.get("lines") or [] if str(x).strip()][:8]
    if not lines:
        return None
    lines = [ln if "&" in ln else ln.replace("=", "&=", 1) for ln in lines]
    stages = [r"\LARGE$\begin{aligned}" + r"\\[8pt]".join(lines[:k]) + r"\end{aligned}$" for k in stage_counts(len(lines), 8)]
    return {"stages": stages, "pkgs": ["amsmath", "cancel"],
            "fallback": {"type": "equation", "lines": [ln.replace("&", "") for ln in lines]}}


def spec_matrix(v):
    import sympy as sp
    A = v.get("A") or v.get("matrix")
    if not A:
        return None
    A = sp.Matrix(A)
    op = str(v.get("op") or "det").lower()
    L = sp.latex
    lines = []
    if op.startswith("det"):
        d = A.det()
        if A.shape == (2, 2):
            a, b, c, e = A
            lines = [rf"\det A &= \det{L(A)}", rf"&= ({L(a)})({L(e)}) - ({L(b)})({L(c)})", rf"&= \boxed{{{L(d)}}}"]
        else:
            lines = [rf"\det A &= \det{L(A)}", rf"&= \boxed{{{L(sp.simplify(d))}}}"]
        cap = f"det A = {d}" + ("  (A is not invertible)" if d == 0 else "")
    elif op.startswith("inv"):
        d = A.det()
        if d == 0:
            lines = [rf"\det{L(A)} &= 0", r"&\Rightarrow A \text{ has no inverse}"]
        else:
            lines = [rf"A &= {L(A)},\quad \det A = {L(d)}", rf"A^{{-1}} &= \frac{{1}}{{{L(d)}}}{L(A.adjugate())}",
                     rf"&= \boxed{{{L(A.inv())}}}"]
        cap = "check: A · A⁻¹ = I" if d != 0 else "det = 0: singular"
    elif op.startswith("rref") or op.startswith("row"):
        R, piv = A.rref()
        lines = [rf"A &= {L(A)}", rf"\operatorname{{rref}}(A) &= \boxed{{{L(R)}}}"]
        cap = f"pivot columns {[p + 1 for p in piv]}, rank {len(piv)}"
    elif op.startswith("trans"):
        lines = [rf"A &= {L(A)}", rf"A^T &= \boxed{{{L(A.T)}}}"]
        cap = "rows become columns"
    else:
        B = sp.Matrix(v.get("B") or [[1], [1]])
        if A.shape[1] != B.shape[0]:
            return None
        C = A * B
        terms = sp.Matrix(A.shape[0], B.shape[1],
                          lambda i, j: sp.Symbol("+".join(f"({A[i, k]})({B[k, j]})" for k in range(A.shape[1]))))
        lines = [rf"AB &= {L(A)}{L(B)}", rf"&= {L(terms)}", rf"&= \boxed{{{L(C)}}}"]
        cap = f"({A.shape[0]}×{A.shape[1]})·({B.shape[0]}×{B.shape[1]}) = {C.shape[0]}×{C.shape[1]}"
    stages = [r"\LARGE$\begin{aligned}" + r"\\[10pt]".join(lines[:k]) + r"\end{aligned}$" for k in range(1, len(lines) + 1)]
    return {"stages": stages, "caption": cap, "fallback": {"type": "equation", "lines": [cap]}}


def _f(expr):
    import numpy as np
    import sympy as sp
    x = sp.Symbol("x")
    e = sp.sympify(str(expr).replace("^", "**").replace("ln(", "log("), locals={"e": sp.E, "pi": sp.pi})
    return sp.lambdify(x, e, "numpy"), e


def _coords(fn, a, b, n=160, lim=1e6):
    import numpy as np
    xs = np.linspace(a, b, n)
    with np.errstate(all="ignore"):
        ys = np.asarray(fn(xs), dtype=float) * np.ones_like(xs)
    segs, cur = [], []
    for x, y in zip(xs, ys):
        if np.isfinite(y) and abs(y) < lim:
            cur.append(f"({x:.4f},{y:.4f})")
        elif cur:
            segs.append(cur)
            cur = []
    if cur:
        segs.append(cur)
    return segs, ys


def spec_function_plot(v):
    import numpy as np
    import sympy as sp
    funcs = [f for f in v.get("functions") or ([{"expr": v["expr"]}] if v.get("expr") else []) if f][:4]
    if not funcs:
        return None
    a, b = (list(v.get("x_range") or [-5, 5]) + [5])[:2]
    a, b = num(a, -5), num(b, 5)
    cols = ["blue", "red", "green!60!black", "orange"]
    plots, allys = [], []
    for i, f in enumerate(funcs):
        expr = f.get("expr") if isinstance(f, dict) else f
        fn, e = _f(expr)
        segs, ys = _coords(fn, a, b)
        allys += [y for y in ys if np.isfinite(y)]
        lab = f.get("label") if isinstance(f, dict) and f.get("label") else f"$y={sp.latex(e)}$"
        for j, s in enumerate(segs):
            plots.append(rf"\addplot[very thick, {cols[i]}{', forget plot' if j else ''}] coordinates {{{' '.join(s)}}};")
        plots.append(rf"\addlegendentry{{{lab if lab.startswith('$') else esc(lab)}}}")
    yr = v.get("y_range")
    if yr:
        y0, y1 = num(yr[0]), num(yr[1])
    else:
        q = np.percentile(allys, [2, 98]) if allys else (-5, 5)
        pad = (q[1] - q[0]) * 0.15 + 0.5
        y0, y1 = q[0] - pad, q[1] + pad
    ax = (rf"\begin{{axis}}[width=15cm, height=9.5cm, axis lines=middle, grid=major, grid style={{gray!25}}, "
          rf"xmin={a:g}, xmax={b:g}, ymin={y0:.3g}, ymax={y1:.3g}, xlabel=$x$, ylabel=$y$, legend pos=outer north east, "
          rf"tick label style={{font=\large}}, legend style={{font=\large}}]")
    stages = [r"\begin{tikzpicture}" + ax + " ".join(plots) + r"\end{axis}\end{tikzpicture}"]
    cap = ""
    sh = v.get("shade")
    if isinstance(sh, dict):
        s0, s1 = num(sh.get("from"), a), num(sh.get("to"), b)
        fn, e = _f(sh.get("expr") or (funcs[0].get("expr") if isinstance(funcs[0], dict) else funcs[0]))
        xs = np.linspace(s0, s1, 801)
        with np.errstate(all="ignore"):
            ys = np.asarray(fn(xs), dtype=float) * np.ones_like(xs)
        area = float(np.trapezoid(ys, xs)) if hasattr(np, "trapezoid") else float(np.trapz(ys, xs))
        try:
            exact = sp.integrate(e, (sp.Symbol("x"), sp.nsimplify(s0), sp.nsimplify(s1)))
            ex_s = sp.latex(sp.nsimplify(exact)) if exact.is_number else ""
            area = float(exact) if exact.is_number else area
        except Exception:
            ex_s = ""
        poly = " ".join(f"({x:.4f},{y:.4f})" for x, y in zip(xs[::8], ys[::8]))
        fill = (rf"\addplot[fill=blue!20, draw=none, forget plot] coordinates {{({s0:.4f},0) {poly} ({s1:.4f},0)}} \closedcycle;"
                rf"\node[font=\Large, fill=white, draw, rounded corners] at (axis cs:{(s0 + s1) / 2:.3f},{(y1 * 0.82):.3f}) "
                rf"{{$\int_{{{s0:g}}}^{{{s1:g}}} f\,dx = {ex_s + ' \\approx ' if ex_s and ex_s != f'{area:.4g}' else ''}{area:.4g}$}};")
        stages.append(r"\begin{tikzpicture}" + ax + fill + " ".join(plots) + r"\end{axis}\end{tikzpicture}")
        cap = f"shaded area from {s0:g} to {s1:g} = {area:.4g} (area below the x-axis counts as negative)"
    return {"stages": stages, "pkgs": ["pgfplots"], "caption": cap,
            "fallback": {"type": "plot", "functions": [f if isinstance(f, dict) else {"expr": f} for f in funcs],
                         "x_range": [a, b]}}


def spec_number_line(v):
    pts = [num(p) for p in v.get("points") or []]
    ivs = [i for i in v.get("intervals") or [] if isinstance(i, dict)]
    vals = pts + [num(i.get("from"), -10) for i in ivs if i.get("from") is not None] + \
        [num(i.get("to"), 10) for i in ivs if i.get("to") is not None]
    if not vals:
        return None
    lo, hi = math.floor(min(vals)) - 2, math.ceil(max(vals)) + 2
    span = hi - lo
    sx = 15 / span
    X = lambda t: (t - lo) * sx
    parts = [rf"\draw[<->, very thick] ({X(lo) - 0.3},0) -- ({X(hi) + 0.3},0);"]
    step = 1 if span <= 16 else 2 if span <= 32 else 5
    for t in range(int(lo), int(hi) + 1):
        if t % step == 0:
            parts.append(rf"\draw ({X(t)},0.15) -- ({X(t)},-0.15) node[below, font=\large] {{{t}}};")
    ivd = []
    for k, i in enumerate(ivs[:3]):
        a = num(i.get("from"), lo - 0.5) if i.get("from") is not None else lo - 0.4
        b = num(i.get("to"), hi + 0.5) if i.get("to") is not None else hi + 0.4
        y = 0.95 + 0.6 * k
        col = ["blue", "red", "green!60!black"][k]
        arrow = ("<" if i.get("from") is None else "") + "-" + (">" if i.get("to") is None else "")
        ivd.append(rf"\draw[{arrow}, line width=4pt, {col}!70] ({X(a)},{y}) -- ({X(b)},{y});")
        for end, closed in ((a, i.get("from") is not None and not i.get("open_left")),
                            (b, i.get("to") is not None and not i.get("open_right"))):
            if (end == a and i.get("from") is None) or (end == b and i.get("to") is None):
                continue
            ivd.append(rf"\draw[{col}, very thick, fill={'%s' % col if closed else 'white'}] ({X(end)},{y}) circle (0.14);")
        if i.get("label"):
            ivd.append(rf"\node[{col}, font=\large, above] at ({(X(a) + X(b)) / 2},{y + 0.1}) {{{esc(i['label'])}}};")
    pd = [rf"\fill[black] ({X(p)},0) circle (0.12) node[above=3pt, font=\large] {{{p:g}}};" for p in pts]
    stages = [r"\begin{tikzpicture}" + " ".join(parts + pd) + r"\end{tikzpicture}"]
    if ivd:
        stages.append(r"\begin{tikzpicture}" + " ".join(parts + pd + ivd) + r"\end{tikzpicture}")
    return {"stages": stages, "caption": "filled dot = included (≤, ≥), open dot = not included (<, >)" if ivd else "",
            "fallback": {"type": "list", "items": [f"{i.get('from', '-∞')} to {i.get('to', '∞')}" for i in ivs] or [str(pts)]}}


# ======================================================================== physics

def spec_schematic(v):
    comps = [c for c in v.get("components") or [] if isinstance(c, dict)][:5]
    if not comps:
        comps = [{"kind": "R", "value": x} for x in v.get("resistors") or []][:5]
    if not comps:
        return None
    V = num(v.get("voltage"), 12)
    arr = str(v.get("arrangement") or "series").lower()
    Rs = [num(c.get("value"), 0) for c in comps if str(c.get("kind", "R")).upper() in ("R", "RESISTOR", "LAMP")]
    if arr.startswith("par"):
        Req = 1 / sum(1 / r for r in Rs if r) if Rs and all(Rs) else 0
    else:
        Req = sum(Rs)
    I = V / Req if Req else 0
    sym = {"R": "R", "RESISTOR": "R", "C": "C", "CAPACITOR": "C", "L": "L", "INDUCTOR": "L", "LAMP": "lamp"}
    unit = {"R": r"\ohm", "C": r"\micro\farad", "L": r"\milli\henry", "lamp": r"\ohm"}

    def el(c, i):
        k = sym.get(str(c.get("kind", "R")).upper(), "R")
        val = c.get("value")
        lab = c.get("label") or f"{k if k != 'lamp' else 'L'}{i + 1}"
        txt = rf"$\mathrm{{{esc(lab)}}}$" + (rf"$\,=\,$\SI{{{num(val):g}}}{{{unit[k]}}}" if val not in (None, "") else "")
        return k, txt
    parts = [rf"\draw (0,0) to[battery1, l={{\SI{{{V:g}}}{{\volt}}}}, invert] (0,4);"]
    n = len(comps)
    if arr.startswith("par"):
        W = 3.2
        parts.append(rf"\draw (0,4) -- ({W * n},4); \draw (0,0) -- ({W * n},0);")
        for i, c in enumerate(comps):
            k, txt = el(c, i)
            x = W * (i + 1)
            Ii = V / Rs[i] if i < len(Rs) and Rs[i] else None
            parts.append(rf"\draw ({x},4) to[{k}, l_={{{txt}}}" + (rf", i>^={{\SI{{{Ii:.3g}}}{{\ampere}}}}" if Ii else "")
                         + rf", *-*] ({x},0);")
    else:
        L = 3.6
        pts = [(i * L, 4) for i in range(n + 1)]
        for i, c in enumerate(comps):
            k, txt = el(c, i)
            drop = I * Rs[i] if i < len(Rs) else None
            parts.append(rf"\draw ({pts[i][0]},4) to[{k}, l={{{txt}}}" + (rf", v_={{\SI{{{drop:.3g}}}{{\volt}}}}" if drop else "")
                         + rf"] ({pts[i + 1][0]},4);")
        parts.append(rf"\draw ({n * L},4) -- ({n * L},0) to[short, i={{\SI{{{I:.3g}}}{{\ampere}}}}] (0,0);")
    body = r"\begin{circuitikz}[scale=1.25, transform shape, european resistors, font=\large]" + " ".join(parts) + r"\end{circuitikz}"
    cap = (f"{'parallel' if arr.startswith('par') else 'series'}: R_eq = {Req:.4g} Ω, I = V/R_eq = {V:g}/{Req:.4g} = {I:.4g} A"
           if Req else "")
    return {"stages": [body], "pkgs": ["siunitx", "circuitikz"], "caption": cap,
            "fallback": {"type": "circuit", "voltage": V, "resistors": Rs, "arrangement": arr}}


def spec_energy_levels(v):
    lv = v.get("levels")
    if not lv:          # hydrogen
        lv = [{"n": n, "E": -13.6 / n ** 2} for n in range(1, 6)]
    lv = [{"n": l.get("n", i + 1), "E": num(l.get("E", l.get("energy")))} for i, l in enumerate(lv) if isinstance(l, dict)][:7]
    tr = [t for t in v.get("transitions") or [[3, 2]] if isinstance(t, (list, tuple)) and len(t) == 2][:4]
    E = {l["n"]: l["E"] for l in lv}
    lo, hi = min(E.values()), max(E.values())
    Y = lambda e: (e - lo) / ((hi - lo) or 1) * 8
    order = sorted(E.items(), key=lambda kv: kv[1])
    ly, last = {}, -1e9
    for n_, e in order:                                  # labels at least 0.5 apart (levels crowd at the top)
        ly[n_] = max(Y(e), last + 0.5)
        last = ly[n_]
    lines = []
    for n_, e in E.items():
        lines.append(rf"\draw[very thick] (0,{Y(e):.3f}) -- (7,{Y(e):.3f});")
        lines.append(rf"\draw[gray] (7,{Y(e):.3f}) -- (7.4,{ly[n_]:.3f}) node[right, font=\Large, black] "
                     rf"{{$n={n_}$: \SI{{{e:.2f}}}{{\electronvolt}}}};")
    arrows, notes = [], []
    cols = ["red", "blue", "green!60!black", "violet"]
    for k, (a, b) in enumerate(tr):
        if a not in E or b not in E:
            continue
        dE = abs(E[a] - E[b])
        lam = 1239.84 / dE if dE else 0
        x = 1.2 + 1.4 * k
        kind = "emits" if E[a] > E[b] else "absorbs"
        arrows.append(rf"\draw[-{{Latex[length=3mm]}}, line width=2pt, {cols[k]}, decorate, decoration={{snake, amplitude=0.6mm, "
                      rf"segment length=3mm, post length=3mm}}] ({x},{Y(E[a]):.3f}) -- ({x},{Y(E[b]):.3f});")
        arrows.append(rf"\node[{cols[k]}, font=\large, rotate=90, anchor=south] at ({x - 0.2},{(Y(E[a]) + Y(E[b])) / 2:.3f}) "
                      rf"{{{a}$\to${b}}};")
        notes.append(f"{a}→{b} {kind} {dE:.3g} eV, λ = hc/ΔE = {lam:.0f} nm")
    body0 = r"\begin{tikzpicture}" + " ".join(lines) + r"\end{tikzpicture}"
    body1 = r"\begin{tikzpicture}" + " ".join(lines + arrows) + r"\end{tikzpicture}"
    return {"stages": [body0, body1] if arrows else [body0], "pkgs": ["siunitx"], "libs": ["arrows.meta", "decorations.pathmorphing"],
            "caption": "; ".join(notes), "fallback": {"type": "list", "items": notes or [f"n={n}: {e:.2f} eV" for n, e in E.items()]}}


# ======================================================================== biology

def spec_pedigree(v):
    ppl = [p for p in v.get("people") or [] if isinstance(p, dict) and p.get("id")][:16]
    if not ppl:
        return None
    P = {str(p["id"]): p for p in ppl}
    gen = {}

    def G(i, seen=()):
        if i in gen:
            return gen[i]
        par = [str(x) for x in (P[i].get("parents") or []) if str(x) in P and str(x) not in seen]
        gen[i] = 1 + max([G(x, seen + (i,)) for x in par] or [0])
        return gen[i]
    for i in P:
        G(i)
    for i in P:                                   # partners without parents sit with their partner
        for j in P:
            kids_i = {k for k in P if i in map(str, P[k].get("parents") or [])}
            kids_j = {k for k in P if j in map(str, P[k].get("parents") or [])}
            if i != j and kids_i & kids_j:
                g = max(gen[i], gen[j])
                gen[i] = gen[j] = g
    rows = {}
    for i in P:
        rows.setdefault(gen[i], []).append(i)
    pos = {}
    for g, ids in rows.items():
        for k, i in enumerate(ids):
            pos[i] = (k * 2.6 - (len(ids) - 1) * 1.3, -g * 2.8)
    couples = {}
    for i, p in P.items():
        par = tuple(sorted(str(x) for x in (p.get("parents") or []) if str(x) in P))
        if len(par) == 2:
            couples.setdefault(par, []).append(i)
    left = min(x for x, _ in pos.values()) - 1.8
    roman = "I II III IV V VI".split()
    gens = {g: rf"\node[font=\Large\bfseries, gray] at ({left},{-g * 2.8}) {{{roman[g - 1] if g <= 6 else g}}};" for g in rows}
    aff = sum(1 for p in P.values() if p.get("affected"))
    # generation by generation, links once the children are shown
    stages = []
    for upto in sorted(rows):
        parts = []
        for i, p in P.items():
            if gen[i] > upto:
                continue
            x, y = pos[i]
            fill = "black!80" if p.get("affected") else "white"
            parts.append(rf"\draw[very thick, fill={fill}] ({x},{y}) circle (0.45);" if str(p.get("sex", "")).upper().startswith("F")
                         else rf"\draw[very thick, fill={fill}] ({x - 0.45},{y - 0.45}) rectangle ({x + 0.45},{y + 0.45});")
            if p.get("carrier") and not p.get("affected"):
                parts.append(rf"\fill ({x},{y}) circle (0.13);")
            parts.append(rf"\node[font=\large, below] at ({x},{y - 0.5}) {{{esc(p.get('label') or i)}}};")
        for (a, b), kids in couples.items():
            if gen[a] > upto or gen[b] > upto:
                continue
            (xa, ya), (xb, yb) = sorted([pos[a], pos[b]])
            parts.append(rf"\draw[very thick] ({xa + 0.45},{ya}) -- ({xb - 0.45},{yb});")
            shown = [k for k in kids if gen[k] <= upto]
            if shown:
                mx, ky = (xa + xb) / 2, pos[shown[0]][1] + 0.45
                mid = (ya + ky) / 2
                xs = [pos[k][0] for k in shown] + [mx]
                parts.append(rf"\draw[very thick] ({mx},{ya}) -- ({mx},{mid}) ({min(xs)},{mid}) -- ({max(xs)},{mid});")
                parts += [rf"\draw[very thick] ({pos[k][0]},{mid}) -- ({pos[k][0]},{ky});" for k in shown]
        parts += [t for g, t in gens.items() if g <= upto]
        stages.append(r"\begin{tikzpicture}" + " ".join(parts) + r"\end{tikzpicture}")
    return {"stages": stages,
            "caption": f"square = male, circle = female, filled = affected ({aff} of {len(P)}), dot = carrier",
            "fallback": {"type": "tree", "root": {"label": "family", "children": [{"label": i} for i in P]}}}


def needleman(a, b, match=1, mis=-1, gap=-2):
    n, m = len(a), len(b)
    S = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        S[i][0] = i * gap
    for j in range(1, m + 1):
        S[0][j] = j * gap
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            S[i][j] = max(S[i - 1][j - 1] + (match if a[i - 1] == b[j - 1] else mis), S[i - 1][j] + gap, S[i][j - 1] + gap)
    i, j, A, B = n, m, [], []
    while i > 0 or j > 0:
        if i > 0 and j > 0 and S[i][j] == S[i - 1][j - 1] + (match if a[i - 1] == b[j - 1] else mis):
            A.append(a[i - 1]); B.append(b[j - 1]); i -= 1; j -= 1
        elif i > 0 and S[i][j] == S[i - 1][j] + gap:
            A.append(a[i - 1]); B.append("-"); i -= 1
        else:
            A.append("-"); B.append(b[j - 1]); j -= 1
    return "".join(reversed(A)), "".join(reversed(B)), S[n][m]


def spec_sequence_align(v):
    a, b = re.sub(r"\W", "", str(v.get("a") or "")).upper()[:24], re.sub(r"\W", "", str(v.get("b") or "")).upper()[:24]
    if not a or not b:
        return None
    A, B, score = needleman(a, b, num(v.get("match"), 1), num(v.get("mismatch"), -1), num(v.get("gap"), -2))
    col = {"A": "green!25", "T": "red!20", "U": "red!20", "G": "orange!30", "C": "blue!20", "-": "white"}

    def row(s):
        return " & ".join(rf"\cellcolor{{{col.get(c, 'gray!15')}}}\texttt{{{c}}}" for c in s)
    marks = " & ".join("|" if x == y else (r"$\cdot$" if "-" not in (x, y) else " ") for x, y in zip(A, B))
    spec = "c" * len(A)
    t = lambda rows: (r"\Large\setlength{\tabcolsep}{5pt}\renewcommand{\arraystretch}{1.5}\begin{tabular}{r" + spec + "}"
                      + r" \\ ".join(rows) + r"\end{tabular}")
    s1 = t([r"\textbf{seq 1} & " + row(A), r" & " + " & ".join(" " for _ in A), r"\textbf{seq 2} & " + row(B)])
    s2 = t([r"\textbf{seq 1} & " + row(A), r" & " + marks, r"\textbf{seq 2} & " + row(B)])
    ident = sum(x == y for x, y in zip(A, B))
    return {"stages": [s1, s2], "pkgs": ["colortbl"],
            "caption": f"Needleman-Wunsch: {ident}/{len(A)} identical ({ident / len(A) * 100:.0f}%), "
                       f"{A.count('-') + B.count('-')} gaps, score {score:g}",
            "fallback": {"type": "list", "items": [A, B, f"score {score:g}"]}}


# ======================================================================== CS / engineering

KW = re.compile(r"^(if|else if|elif|else|for|for each|while|repeat|until|return|function|procedure|def|end|do|then|"
                r"break|continue|print|input|output|call)\b", re.I)


def spec_pseudocode(v):
    lines = [str(x).rstrip() for x in v.get("lines") or str(v.get("code") or "").splitlines() if str(x).strip()][:22]
    if not lines:
        return None
    out = []
    for ln in lines:
        ind = (len(ln) - len(ln.lstrip(" "))) // 2 + ln.count("\t")
        s = ln.strip()
        m = KW.match(s)
        txt = esc(s)
        if m:
            txt = r"\textbf{" + esc(m.group(0)) + "}" + esc(s[m.end():])
        txt = re.sub(r"(&lt;-|<-|←)", r"$\\gets$", txt.replace(r"\textless{}-", "<-"))
        txt = txt.replace("<-", r"$\gets$")
        out.append(rf"\State \hspace{{{ind * 1.4}em}}{txt}")
    title = esc(v.get("title") or "Algorithm")
    stages = []
    for k in stage_counts(len(out), 8):
        stages.append(r"\LARGE\begin{minipage}{17cm}\textbf{" + title + r"}\par\smallskip\hrule\begin{algorithmic}[1]"
                      + " ".join(out[:k]) + r"\end{algorithmic}\hrule\end{minipage}")
    return {"stages": stages, "pkgs": ["algpseudocode"], "fallback": {"type": "list", "items": lines}}


BYTEFIELDS = {
    "tcp": [("Source port", 16), ("Destination port", 16), ("Sequence number", 32), ("Acknowledgment number", 32),
            ("Data offset", 4), ("Reserved", 3), ("Flags", 9), ("Window size", 16),
            ("Checksum", 16), ("Urgent pointer", 16), ("Options (0-40 bytes)", 32)],
    "udp": [("Source port", 16), ("Destination port", 16), ("Length", 16), ("Checksum", 16), ("Data", 32)],
    "ipv4": [("Version", 4), ("IHL", 4), ("DSCP", 6), ("ECN", 2), ("Total length", 16), ("Identification", 16),
             ("Flags", 3), ("Fragment offset", 13), ("TTL", 8), ("Protocol", 8), ("Header checksum", 16),
             ("Source IP address", 32), ("Destination IP address", 32)],
    "ethernet": [("Destination MAC", 48), ("Source MAC", 48), ("EtherType", 16)],
    "dns": [("ID", 16), ("QR", 1), ("Opcode", 4), ("AA", 1), ("TC", 1), ("RD", 1), ("RA", 1), ("Z", 3), ("RCODE", 4),
            ("QDCOUNT", 16), ("ANCOUNT", 16), ("NSCOUNT", 16), ("ARCOUNT", 16)],
    "mips_r": [("opcode", 6), ("rs", 5), ("rt", 5), ("rd", 5), ("shamt", 5), ("funct", 6)],
    "mips_i": [("opcode", 6), ("rs", 5), ("rt", 5), ("immediate", 16)],
    "float32": [("sign", 1), ("exponent", 8), ("mantissa (fraction)", 23)],
}


def spec_bytefield(v):
    pre = str(v.get("preset") or v.get("name") or "").lower().replace(" header", "").replace("-", "").strip()
    fields = pairs(v.get("fields")) or [(n, b) for n, b in BYTEFIELDS.get(pre, [])]
    fields = [(n, int(b)) for n, b in fields if b > 0][:20]
    if not fields:
        return None
    W = int(num(v.get("width"), 32 if sum(b for _, b in fields) > 16 else 16))
    rows, cur, line = [], 0, []
    for n, b in fields:
        while b > 0:
            take = min(b, W - cur)
            nm = n if take > 3 or take == b else ""
            line.append(rf"\bitbox{{{take}}}{{\{'small' if take < 8 else 'normalsize'} {esc(nm)}}}")
            cur += take
            b -= take
            if cur == W:
                rows.append("".join(line) + r" \\")
                line, cur = [], 0
    if line:
        rows.append("".join(line) + r" \\")
    head = rf"\begin{{bytefield}}[bitwidth={min(1.6, 28 / W):.2f}em, bitheight=3.2ex]{{{W}}}\bitheader{{0,{','.join(str(x) for x in range(4, W, 4))},{W - 1}}} \\ "
    stages = [r"\Large" + head + " ".join(rows[:k]) + r"\end{bytefield}" for k in stage_counts(len(rows), 6)]
    total = sum(b for _, b in fields)
    return {"stages": stages, "pkgs": ["bytefield"],
            "caption": f"{(pre.upper() + ' ') if pre else ''}{total} bits = {total // 8} bytes" +
                       (" (+ options); flags: NS CWR ECE URG ACK PSH RST SYN FIN" if pre == "tcp" else ""),
            "fallback": {"type": "table", "columns": ["Field", "Bits"], "rows": [[n, b] for n, b in fields]}}


def dff(d):
    """D sampled at each rising clock edge (one bit per clock period): Q takes that value half a
    period later and holds it for a full period. Returns the Q bits, period by period."""
    return [1 if str(bit) in ("1", "H") else 0 for bit in d]


def spec_timing(v):
    pre = str(v.get("preset") or "").lower()
    sig = [s for s in v.get("signals") or [] if isinstance(s, dict)][:6]
    cap = ""
    if pre in ("dff", "d flip-flop", "d_flip_flop", "flip-flop") or (not sig and v.get("d")):
        D = [1 if str(x) in ("1", "H", "h") else 0 for x in (v.get("d") or "01101001")][:12]
        Q = dff(D)
        rows = [r"\texttt{CLK} & " + "C" * (2 * len(D)) + r" \\",
                r"\texttt{D} & " + "".join(("2H" if b else "2L") for b in D) + r" \\",
                r"\texttt{Q} & " + "1L" + "".join(("2H" if b else "2L") for b in Q[:-1]) + ("1H" if Q[-1] else "1L") + r" \\"]
        cap = "Q copies D at each rising clock edge and holds it until the next: Q = " + "".join(map(str, Q))
    else:
        if not sig:
            return None
        rows = []
        for s in sig:
            w = str(s.get("wave") or "")
            if w.lower() == "clock":
                w = "C" * 16
            w = re.sub(r"[^HLZXCDUhlzxcdu0-9{}. ]", "", w.replace("1", "H").replace("0", "L")) if not re.search(r"\d[HLZXCD]", w) else w
            rows.append(rf"\texttt{{{esc(s.get('name', 'sig'))}}} & {w} \\")
    body_k = lambda k: (r"\Large\begin{tikztimingtable}[timing/wscale=1.3, timing/rowdist=4ex, timing/coldist=1em, "
                        r"line width=1.2pt]" + " ".join(rows[:k]) + (r"\extracode\begin{background}[shift={(0,0)}, help lines]"
                                                                     r"\vertlines{}\end{background}" if k == len(rows) else "")
                        + r"\end{tikztimingtable}")
    stages = [body_k(k) for k in range(1, len(rows) + 1)]
    return {"stages": stages, "pkgs": ["tikz-timing"], "caption": cap,
            "fallback": {"type": "list", "items": [r.split("&")[0].replace(r"\texttt{", "").strip("} ") for r in rows]}}


def run_dfa(states, start, accept, trans, word):
    cur, path = start, [start]
    for ch in word:
        nxt = trans.get(f"{cur},{ch}")
        if nxt is None:
            path.append("dead")
            return path, False
        cur = nxt
        path.append(cur)
    return path, cur in accept


def spec_automaton(v):
    states = [str(s) for s in v.get("states") or []][:8]
    trans = {str(k).replace(" ", ""): str(x) for k, x in (v.get("transitions") or {}).items()}
    if not states or not trans:
        return None
    start = str(v.get("start") or states[0])
    acc = {str(a) for a in v.get("accept") or []}
    word = str(v.get("input") or "")[:10]
    n = len(states)
    if n <= 2:
        pos = {s: (i * 4.0, 0) for i, s in enumerate(states)}
    else:                                   # on a circle: no edge passes through another state
        R = max(2.6, 1.1 * n)
        pos = {s: (round(R * math.cos(math.pi - 2 * math.pi * i / n), 3), round(R * math.sin(math.pi - 2 * math.pi * i / n), 3))
               for i, s in enumerate(states)}
    edges = {}
    for k, dst in trans.items():
        src, _, sym = k.partition(",")
        if src in pos and dst in pos:
            edges.setdefault((src, dst), []).append(sym)

    def pic(hl=None, used=None):
        nodes = []
        for s in states:
            st = ["state", "very thick"] + (["initial"] if s == start else []) + (["accepting"] if s in acc else [])
            if hl == s:
                st.append("fill=yellow!60")
            x, y = pos[s]
            nodes.append(rf"\node[{','.join(st)}, minimum size=1.2cm, font=\Large] ({re.sub(r'\W', '', s) or 'q'}) at ({x},{y}) {{${esc(s)}$}};")
        es = []
        for (a, b), syms in edges.items():
            A, B = re.sub(r"\W", "", a) or "q", re.sub(r"\W", "", b) or "q"
            lab = ",".join(esc(x) for x in syms)
            if a == b:
                x, y = pos[a]
                style = "loop " + ("above" if y > 0.3 or a == start else "below" if y < -0.3 else ("left" if x < 0 else "right"))
            else:
                style = "bend left=20" if (b, a) in edges else ""
            col = "red, line width=2pt" if used == (a, b) else "thick"
            es.append(rf"\path[->, {col}] ({A}) edge[{style}] node[font=\Large, auto] {{{lab}}} ({B});")
        return r"\begin{tikzpicture}[>=Stealth, initial text=start, node distance=3cm]" + " ".join(nodes + es) + r"\end{tikzpicture}"
    stages = [pic()]
    cap = ""
    if word:
        path, ok = run_dfa(states, start, acc, trans, word)
        for i in range(1, len(path)):
            if path[i] == "dead":
                break
            stages.append(pic(path[i], (path[i - 1], path[i])))
        stages = stages[:9]
        cap = f"input '{word}': {' → '.join(path)}  ⇒ {'ACCEPTED' if ok else 'REJECTED'}"
    return {"stages": stages, "libs": ["automata", "arrows.meta", "positioning"], "caption": cap,
            "fallback": {"type": "fsm", "states": states, "start": start, "accept": list(acc), "transitions": trans, "input": word}}


def spec_uml(v):
    cls = [c for c in v.get("classes") or [] if isinstance(c, dict) and c.get("name")][:6]
    if not cls:
        return None
    nodes = []
    for i, c in enumerate(cls):
        at = r"\\ ".join(esc(a) for a in c.get("attributes") or []) or r"\ "
        me = r"\\ ".join(esc(m) for m in c.get("methods") or []) or r"\ "
        x, y = (i % 3) * 7, -(i // 3) * 6
        nodes.append(rf"\node[draw, very thick, rectangle split, rectangle split parts=3, fill=yellow!8, align=left, "
                     rf"font=\large, text width=5cm] ({re.sub(r'\W', '', c['name'])}) at ({x},{y}) "
                     rf"{{\centering\textbf{{{esc(c['name'])}}}\nodepart{{second}}{at}\nodepart{{third}}{me}}};")
    arr = {"inherits": "-{Triangle[open, length=4mm, width=4mm]}", "extends": "-{Triangle[open, length=4mm, width=4mm]}",
           "implements": "dashed, -{Triangle[open, length=4mm, width=4mm]}", "has": "{Diamond[length=5mm]}-",
           "composition": "{Diamond[length=5mm]}-", "aggregation": "{Diamond[open, length=5mm]}-", "uses": "dashed, ->"}
    rels = []
    for r in v.get("relations") or []:
        if isinstance(r, (list, tuple)) and len(r) >= 2:
            a, b = re.sub(r"\W", "", str(r[0])), re.sub(r"\W", "", str(r[1]))
            k = str(r[2] if len(r) > 2 else "uses").lower()
            rels.append(rf"\draw[very thick, {arr.get(k, '->')}] ({a}) -- ({b}) node[midway, above, sloped, font=\small] {{{esc(k)}}};")
    stages = [r"\begin{tikzpicture}" + " ".join(nodes) + r"\end{tikzpicture}"]
    if rels:
        stages.append(r"\begin{tikzpicture}" + " ".join(nodes + rels) + r"\end{tikzpicture}")
    return {"stages": stages, "libs": ["shapes.multipart", "arrows.meta"],
            "fallback": {"type": "table", "columns": ["Class", "Attributes", "Methods"],
                         "rows": [[c["name"], ", ".join(c.get("attributes") or []), ", ".join(c.get("methods") or [])] for c in cls]}}


def spec_block(v):
    fwd = [str(x) for x in v.get("forward") or v.get("blocks") or ["Controller", "Plant"]][:4]
    fb = v.get("feedback")
    fb = str(fb) if fb else ("Sensor" if v.get("feedback", True) is not False else "")
    G, H = v.get("G"), v.get("H")
    parts = [r"\node[draw, circle, very thick, minimum size=0.8cm] (sum) at (0,0) {};",
             r"\node at (sum) {\Large$\Sigma$};",
             r"\draw[->, very thick] (-2.2,0) node[left, font=\Large] {$R(s)$} -- (sum) node[pos=0.85, above, font=\Large] {$+$};"]
    prev = "sum"
    for i, b in enumerate(fwd):
        parts.append(rf"\node[draw, very thick, fill=blue!10, minimum width=3cm, minimum height=1.4cm, font=\Large] (b{i}) at ({3.6 * (i + 1)},0) {{{esc(b)}}};")
        parts.append(rf"\draw[->, very thick] ({prev}) -- (b{i});")
        prev = f"b{i}"
    xe = 3.6 * len(fwd) + 2.6
    parts.append(rf"\draw[->, very thick] ({prev}) -- ({xe},0) node[right, font=\Large] {{$Y(s)$}};")
    if fb:
        parts.append(rf"\node[draw, very thick, fill=orange!12, minimum width=3cm, minimum height=1.4cm, font=\Large] (h) at ({3.6 * len(fwd) / 2 + 1.8},-2.8) {{{esc(fb)}}};")
        parts.append(rf"\draw[->, very thick] ({xe - 1},0) |- (h); \draw[->, very thick] (h) -| (sum) node[pos=0.95, right, font=\Large] {{$-$}};")
    cap = "closed loop: T(s) = G(s) / (1 + G(s)H(s))"
    lines = []
    if G is not None:
        import sympy as sp
        s = sp.Symbol("s")
        g = sp.sympify(str(G).replace("^", "**"))
        h = sp.sympify(str(H).replace("^", "**")) if H is not None else sp.Integer(1)
        T = sp.simplify(g / (1 + g * h))
        cap = f"T(s) = {T}"
        poles = sp.solve(sp.denom(sp.together(T)), s)
        if poles:
            cap += f";  poles {', '.join(str(sp.nsimplify(p)) for p in poles[:4])}" + \
                ("  (stable)" if all(sp.re(sp.N(p)) < 0 for p in poles) else "  (NOT stable)")
        lines = [rf"\node[font=\Large, draw, fill=yellow!15, rounded corners] at ({xe / 2},-4.6) "
                 rf"{{$T(s)=\dfrac{{G}}{{1+GH}}={sp.latex(T)}$}};"]
    stages = [r"\begin{tikzpicture}" + " ".join(parts) + r"\end{tikzpicture}"]
    if lines:
        stages.append(r"\begin{tikzpicture}" + " ".join(parts + lines) + r"\end{tikzpicture}")
    return {"stages": stages, "pkgs": ["amsmath"], "caption": cap,
            "fallback": {"type": "flow", "steps": ["R(s)"] + fwd + ["Y(s)"]}}


def beam_solve(Lb, loads, udl=0.0):
    """Simply supported beam (pins at 0 and L): point loads [(P, a)] down + a uniform load w over L."""
    W = udl * Lb
    Rb = (sum(P * a for P, a in loads) + W * Lb / 2) / Lb
    Ra = sum(P for P, _ in loads) + W - Rb
    xs = sorted(set([i * Lb / 400 for i in range(401)] + [a for _, a in loads if 0 <= a <= Lb]))
    V, M = [], []
    for x in xs:
        v = Ra - sum(P for P, a in loads if a <= x) - udl * x
        m = Ra * x - sum(P * (x - a) for P, a in loads if a <= x) - udl * x * x / 2
        V.append(v)
        M.append(m)
    k = max(range(len(M)), key=lambda i: abs(M[i]))
    return Ra, Rb, xs, V, M, (xs[k], M[k])


def spec_beam(v):
    Lb = num(v.get("length"), 6)
    loads = [(num(l.get("P")), num(l.get("at"))) for l in v.get("loads") or [] if isinstance(l, dict)][:4]
    udl = num(v.get("udl") or v.get("w"), 0)
    if not loads and not udl:
        loads = [(10, Lb / 2)]
    Ra, Rb, xs, V, M, (xm, mm) = beam_solve(Lb, loads, udl)
    s = 12 / Lb
    unit = v.get("unit") or "kN"
    beam = [rf"\fill[gray!30] (0,0) rectangle ({Lb * s},0.35); \draw[very thick] (0,0) rectangle ({Lb * s},0.35);",
            r"\draw[very thick, fill=white] (0,0) -- (-0.35,-0.6) -- (0.35,-0.6) -- cycle;",
            rf"\draw[very thick, fill=white] ({Lb * s},0) -- ({Lb * s - 0.35},-0.6) -- ({Lb * s + 0.35},-0.6) -- cycle;"
            rf"\foreach \i in {{-0.3,-0.1,0.1,0.3}} \draw ({Lb * s}+\i,-0.75) circle (0.08);"]
    for P, a in loads:
        beam.append(rf"\draw[-{{Latex[length=3mm]}}, line width=2pt, red] ({a * s},1.8) -- ({a * s},0.4) node[pos=0, above, font=\LARGE] {{{P:g} {unit}}};")
    if udl:
        beam.append(rf"\foreach \x in {{0,{s * Lb / 10:.3f},...,{s * Lb + 0.01:.3f}}} \draw[->, thick, red] (\x,1.1) -- (\x,0.4);"
                    rf"\draw[thick, red] (0,1.1) -- ({Lb * s},1.1) node[right, font=\large] {{{udl:g} {unit}/m}};")
    reac = [rf"\draw[-{{Latex[length=3mm]}}, line width=2pt, blue] (0,-2.2) -- (0,-0.7) node[pos=0, below, font=\LARGE] {{$R_A={Ra:.3g}$}};",
            rf"\draw[-{{Latex[length=3mm]}}, line width=2pt, blue] ({Lb * s},-2.2) -- ({Lb * s},-0.7) node[pos=0, below, font=\LARGE] {{$R_B={Rb:.3g}$}};"]
    pv = " ".join(f"({x:.3f},{y:.4f})" for x, y in zip(xs[::4], V[::4]))
    pm = " ".join(f"({x:.3f},{y:.4f})" for x, y in zip(xs[::4], M[::4]))
    plot = lambda name, pts, col: (rf"\begin{{axis}}[width=14.5cm, height=4.6cm, xmin=0, xmax={Lb:g}, axis lines=middle, "
                                   rf"ylabel={{{name}}}, xlabel=$x$, grid=major, grid style={{gray!20}}, tick label style={{font=\Large}}, label style={{font=\LARGE}}]"
                                   rf"\addplot[very thick, {col}, fill={col}!20] coordinates {{(0,0) {pts} ({Lb:g},0)}} \closedcycle;\end{{axis}}")
    pic = lambda extra: r"\begin{tikzpicture}" + " ".join(beam + extra) + r"\end{tikzpicture}"
    s1, s2 = pic([]), pic(reac)
    s3 = r"\begin{tikzpicture}" + " ".join(beam + reac) + r"\begin{scope}[yshift=-7.6cm, xshift=-1.5cm]" + plot("$V$", pv, "blue") + \
        r"\end{scope}\begin{scope}[yshift=-12.6cm, xshift=-1.5cm]" + plot("$M$", pm, "red") + r"\end{scope}\end{tikzpicture}"
    return {"stages": [s1, s2, s3], "pkgs": ["pgfplots"], "libs": ["arrows.meta"],
            "caption": f"R_A = {Ra:.4g} {unit}, R_B = {Rb:.4g} {unit} (moments about A); max bending moment {mm:.4g} {unit}·m at x = {xm:.3g} m",
            "fallback": {"type": "table", "columns": ["", "value"],
                         "rows": [["R_A", f"{Ra:.4g}"], ["R_B", f"{Rb:.4g}"], ["M max", f"{mm:.4g} at x={xm:.3g}"]]}}


# ======================================================================== statistics / ML

def _phi(z):
    return 0.5 * (1 + math.erf(z / math.sqrt(2)))


def spec_distribution(v):
    d = str(v.get("dist") or v.get("distribution") or "normal").lower()
    sh = v.get("shade") if isinstance(v.get("shade"), dict) else {}
    lo_s, hi_s = sh.get("from"), sh.get("to")
    discrete = d in ("binomial", "poisson")
    if d == "binomial":
        n, p = int(num(v.get("n"), 10)), num(v.get("p"), 0.5)
        ks = list(range(0, n + 1))
        pm = [math.comb(n, k) * p ** k * (1 - p) ** (n - k) for k in ks]
        title = rf"Binomial$(n={n}, p={p:g})$"
        mean, sd = n * p, math.sqrt(n * p * (1 - p))
    elif d == "poisson":
        lam = num(v.get("lambda") or v.get("lam") or v.get("mean"), 3)
        ks = list(range(0, int(lam + 4 * math.sqrt(lam) + 3)))
        pm = [math.exp(-lam) * lam ** k / math.factorial(k) for k in ks]
        title = rf"Poisson$(\lambda={lam:g})$"
        mean, sd = lam, math.sqrt(lam)
    if discrete:
        a = int(num(lo_s, ks[0])) if lo_s is not None else ks[0]
        b = int(num(hi_s, ks[-1])) if hi_s is not None else ks[-1]
        prob = sum(q for k, q in zip(ks, pm) if a <= k <= b)
        base = " ".join(f"({k},{q:.5f})" for k, q in zip(ks, pm))
        hl = " ".join(f"({k},{q:.5f})" for k, q in zip(ks, pm) if a <= k <= b)
        ax = (rf"\begin{{axis}}[ybar, bar width={max(3, 300 / len(ks)):.0f}pt, width=15cm, height=9cm, ymin=0, xlabel=$k$, "
              rf"ylabel=$P(X=k)$, title={{{title}}}, tick label style={{font=\large}}, title style={{font=\Large}}]")
        s1 = r"\begin{tikzpicture}" + ax + rf"\addplot[fill=gray!40] coordinates {{{base}}};" + r"\end{axis}\end{tikzpicture}"
        s2 = r"\begin{tikzpicture}" + ax + rf"\addplot[fill=gray!40] coordinates {{{base}}};\addplot[fill=blue!60] coordinates {{{hl}}};" + \
            rf"\node[draw, fill=white, font=\Large, rounded corners] at (rel axis cs:0.78,0.85) {{$P({a}\le X\le {b}) = {prob:.4f}$}};" + \
            r"\end{axis}\end{tikzpicture}"
        stages = [s1, s2] if (lo_s is not None or hi_s is not None) else [s1]
        cap = f"mean {mean:.4g}, sd {sd:.4g}" + (f"; P({a} ≤ X ≤ {b}) = {prob:.4f}" if len(stages) > 1 else "")
        return {"stages": stages, "pkgs": ["pgfplots"], "caption": cap,
                "fallback": {"type": "table", "columns": ["k", "P"], "rows": [[k, f"{q:.4f}"] for k, q in zip(ks, pm)][:12]}}
    if d.startswith("exp"):
        lam = num(v.get("lambda") or v.get("rate"), 1)
        pdf = lambda x: lam * math.exp(-lam * x) if x >= 0 else 0
        cdf = lambda x: 1 - math.exp(-lam * x) if x >= 0 else 0
        x0, x1 = 0, 5 / lam
        title = rf"Exponential$(\lambda={lam:g})$"
        mean, sd = 1 / lam, 1 / lam
    elif d.startswith("uni"):
        a_, b_ = num(v.get("a"), 0), num(v.get("b"), 1)
        pdf = lambda x: 1 / (b_ - a_) if a_ <= x <= b_ else 0
        cdf = lambda x: min(1, max(0, (x - a_) / (b_ - a_)))
        x0, x1 = a_ - (b_ - a_) * 0.3, b_ + (b_ - a_) * 0.3
        title = rf"Uniform$({a_:g}, {b_:g})$"
        mean, sd = (a_ + b_) / 2, (b_ - a_) / math.sqrt(12)
    else:
        mu, sg = num(v.get("mean") or v.get("mu"), 0), num(v.get("sd") or v.get("sigma"), 1) or 1
        pdf = lambda x: math.exp(-((x - mu) / sg) ** 2 / 2) / (sg * math.sqrt(2 * math.pi))
        cdf = lambda x: _phi((x - mu) / sg)
        x0, x1 = mu - 4 * sg, mu + 4 * sg
        title = rf"Normal$(\mu={mu:g}, \sigma={sg:g})$"
        mean, sd = mu, sg
    N = 200
    xs = [x0 + (x1 - x0) * i / N for i in range(N + 1)]
    curve = " ".join(f"({x:.4f},{pdf(x):.5f})" for x in xs)
    ax = (rf"\begin{{axis}}[width=15cm, height=9cm, ymin=0, xmin={x0:.4g}, xmax={x1:.4g}, axis lines=left, title={{{title}}}, "
          rf"tick label style={{font=\large}}, title style={{font=\Large}}, xlabel=$x$, ylabel=density]")
    s1 = r"\begin{tikzpicture}" + ax + rf"\addplot[very thick, blue] coordinates {{{curve}}};" + r"\end{axis}\end{tikzpicture}"
    stages, cap = [s1], f"mean {mean:.4g}, sd {sd:.4g}"
    if lo_s is not None or hi_s is not None:
        a = num(lo_s, x0) if lo_s is not None else x0
        b = num(hi_s, x1) if hi_s is not None else x1
        prob = cdf(b) - cdf(a)
        fx = [x for x in xs if a <= x <= b]
        fill = " ".join(f"({x:.4f},{pdf(x):.5f})" for x in [a] + fx + [b])
        lab = (f"P({a:g} < X < {b:g})" if lo_s is not None and hi_s is not None else
               f"P(X < {b:g})" if lo_s is None else f"P(X > {a:g})")
        zs = ""
        if d.startswith("norm"):
            zs = "; z = " + ", ".join(f"{(t - mean) / sd:.3g}" for t in ([a] if lo_s is not None else []) + ([b] if hi_s is not None else []))
        s2 = r"\begin{tikzpicture}" + ax + rf"\addplot[fill=blue!25, draw=none] coordinates {{({a:.4f},0) {fill} ({b:.4f},0)}} \closedcycle;" + \
            rf"\addplot[very thick, blue] coordinates {{{curve}}};" + \
            rf"\node[draw, fill=white, font=\Large, rounded corners] at (rel axis cs:0.8,0.85) {{${lab.replace('<', r'<').replace('>', r'>')} = {prob:.4f}$}};" + \
            r"\end{axis}\end{tikzpicture}"
        stages.append(s2)
        cap += f"; {lab} = {prob:.4f}{zs}"
    return {"stages": stages, "pkgs": ["pgfplots"], "caption": cap,
            "fallback": {"type": "normal_dist", "mean": mean, "sd": sd} if d.startswith("norm") else {"type": "list", "items": [cap]}}


def spec_ci(v):
    m, s, n = num(v.get("mean"), 50), num(v.get("sd"), 10), max(2, int(num(v.get("n"), 25)))
    lvl = num(v.get("level"), 95)
    lvl = lvl / 100 if lvl > 1 else lvl
    use_t = bool(v.get("t", n < 30))
    crit, how = None, "z"
    if use_t:
        try:
            from scipy import stats
            crit, how = float(stats.t.ppf((1 + lvl) / 2, n - 1)), f"t(df={n - 1})"
        except Exception:
            crit = None
    if crit is None:
        lo, hi = 0.0, 10.0
        for _ in range(100):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if _phi(mid) < (1 + lvl) / 2 else (lo, mid)
        crit, how = (lo + hi) / 2, "z"
    se = s / math.sqrt(n)
    E = crit * se
    lines = [rf"SE &= \frac{{s}}{{\sqrt{{n}}}} = \frac{{{s:g}}}{{\sqrt{{{n}}}}} = {se:.4g}",
             rf"E &= {'t' if how != 'z' else 'z'}^{{*}}\cdot SE = {crit:.4g}\times {se:.4g} = {E:.4g}",
             rf"\bar x \pm E &= {m:g} \pm {E:.4g} = \boxed{{({m - E:.4g},\ {m + E:.4g})}}"]
    stages = [r"\LARGE$\begin{aligned}" + r"\\[8pt]".join(lines[:k]) + r"\end{aligned}$" for k in range(1, 4)]
    nl = spec_number_line({"points": [m], "intervals": [{"from": round(m - E, 3), "to": round(m + E, 3),
                                                         "label": f"{lvl * 100:g}% CI"}]})
    stages.append(stages[-1] + r"\\[1cm]" + nl["stages"][-1])
    return {"stages": stages,
            "caption": f"{lvl * 100:g}% confidence interval with {how} critical value {crit:.4g}",
            "fallback": {"type": "equation", "lines": [f"{m:g} ± {E:.4g} = ({m - E:.4g}, {m + E:.4g})"]}}


# ======================================================================== raw LaTeX (AI)

def spec_raw(v):
    code = str(v.get("code") or v.get("latex") or "").strip()
    if not code or len(code) > 6000:
        return None
    pk = [p for p in v.get("packages") or [] if isinstance(p, str)]
    for env, p in (("chemfig", "chemfig"), (r"\ce{", "mhchem"), ("circuitikz", "circuitikz"), ("axis", "pgfplots"),
                   (r"\pie", "pgf-pie"), ("ganttchart", "pgfgantt"), ("forest", "forest"), ("bytefield", "bytefield"),
                   ("tikztimingtable", "tikz-timing"), ("algorithmic", "algpseudocode"), (r"\SI{", "siunitx")):
        if env in code and p not in pk:
            pk.append(p)
    if not re.search(r"\\begin\{|\\chemfig|\\ce\{|\\\[|\$", code):
        code = "$" + code + "$"
    libs = [l for l in v.get("tikzlibs") or [] if re.fullmatch(r"[\w.]+", str(l))] or \
        (["arrows.meta", "positioning", "automata", "shapes", "calc"] if "tikzpicture" in code else [])
    return {"stages": [r"\Large " + code], "pkgs": pk, "libs": libs, "fallback": {"type": "list", "items": [v.get("caption") or "diagram"]},
            "caption": str(v.get("caption") or "")}


# ======================================================================== registration

register("chem_structure", spec_structure, {"name": "acetaldehyde"}, ("chemfig", "structural_formula", "skeletal"))
register("biomolecule", spec_structure, {"name": "alanine"})
register("lewis", spec_lewis, {"molecule": "ammonia"}, ("lewis_structure", "lewis_dot"))
register("reaction", spec_reaction, {"equations": ["CH4 + 2O2 -> CO2 + 2H2O", "N2 + 3H2 <=> 2NH3"],
                                     "conditions": ["", "Fe catalyst"]}, ("chemical_equation", "mhchem"))
register("t_account", spec_t_account, {"accounts": [
    {"name": "Cash", "debits": [["Owner investment", 20000], ["Sales", 5000]], "credits": [["Rent", 1500], ["Supplies", 800]]},
    {"name": "Revenue", "debits": [], "credits": [["Sales", 5000]]}]}, ("t_accounts", "ledger"))
register("journal_entry", spec_journal, {"entries": [
    {"date": "Jan 1", "debits": [["Cash", 20000]], "credits": [["Owner's capital", 20000]], "memo": "owner invests"},
    {"date": "Jan 3", "debits": [["Rent expense", 1500]], "credits": [["Cash", 1500]], "memo": "pay January rent"}]},
    ("journal", "general_journal"))
register("balance_sheet", spec_balance_sheet, {"company": "Example Bakery Co.", "date": "December 31, 2026",
    "assets": {"current": [["Cash", 12000], ["Accounts receivable", 3000], ["Inventory", 5000]],
               "non_current": [["Equipment", 25000]]},
    "liabilities": [["Accounts payable", 4000], ["Bank loan", 15000]], "equity": [["Owner's capital", 20000], ["Retained earnings", 6000]]})
register("income_statement", spec_income, {"company": "Example Bakery Co.", "period": "Year ended Dec 31, 2026",
    "revenues": [["Sales", 120000]], "cogs": 48000, "expenses": [["Salaries", 30000], ["Rent", 18000], ["Utilities", 4000]],
    "tax_rate": 21}, ("profit_and_loss", "p_and_l"))
register("swot", spec_swot, {"strengths": ["Loyal customers", "Low costs"], "weaknesses": ["Small team"],
                             "opportunities": ["Online orders", "New suburb"], "threats": ["Big chain opening", "Rising flour price"]})
register("org_tree", spec_org_chart, {"root": {"label": "CEO", "children": [
    {"label": "CFO", "children": [{"label": "Accounting"}, {"label": "Finance"}]},
    {"label": "COO", "children": [{"label": "Operations"}, {"label": "Logistics"}]}, {"label": "CTO", "children": [{"label": "IT"}]}]}},
    ("organization_chart", "hierarchy_chart"))
register("project_gantt", spec_gantt, {"unit": "week", "tasks": [
    {"name": "Research", "duration": 2}, {"name": "Design", "duration": 3, "after": ["Research"]},
    {"name": "Build", "duration": 4, "after": ["Design"]}, {"name": "Marketing", "duration": 2, "after": ["Research"]},
    {"name": "Test", "duration": 2, "after": ["Build"]}, {"name": "Launch", "duration": 1, "after": ["Test", "Marketing"]}]},
    ("gantt_chart", "critical_path", "cpm", "pert"))
register("pie_chart", spec_pie, {"slices": [["Rent", 1500], ["Food", 600], ["Transport", 300], ["Savings", 800], ["Other", 400]]},
         ("pie",))
register("column_chart", spec_bar, {"categories": ["Q1", "Q2", "Q3", "Q4"], "series": [{"name": "2025", "values": [12, 15, 14, 20]},
                                                                                {"name": "2026", "values": [14, 18, 17, 25]}]},
         ("grouped_bars",))
register("cash_flows", spec_cash_flows, {"flows": [-10000, 3000, 4000, 4000, 3500], "rate": 8},
         ("cash_flow_timeline", "npv_timeline", "irr"))
register("bond_price", spec_bond, {"face": 1000, "coupon": 5, "ytm": 6, "years": 10}, ("bond", "bond_valuation"))
register("depreciation", spec_depreciation, {"cost": 50000, "salvage": 5000, "life": 5, "method": "double_declining"},
         ("depreciation_schedule",))
register("ratios", spec_ratios, {"values": {"current_assets": 20000, "current_liabilities": 8000, "inventory": 5000,
                                            "total_liabilities": 19000, "equity": 26000, "net_income": 15000, "revenue": 120000,
                                            "cogs": 48000, "total_assets": 45000}}, ("financial_ratios", "ratio_analysis"))
register("align", spec_align, {"lines": [r"2x + 3 = 11", r"2x = 8", r"x = 4"]}, ("latex_equation", "derivation"))
register("matrix_calc", spec_matrix, {"A": [[2, 1], [5, 3]], "op": "inverse"}, ("matrix_ops", "determinant", "inverse_matrix"))
register("shaded_plot", spec_function_plot, {"functions": [{"expr": "x^2"}], "x_range": [-1, 3],
                                               "shade": {"from": 0, "to": 2}}, ("pgfplot", "area_under_curve", "integral_area"))
register("number_line", spec_number_line, {"points": [], "intervals": [{"from": -2, "to": 3, "open_left": True, "label": "-2 < x ≤ 3"}]},
         ("inequality", "interval"))
register("schematic", spec_schematic, {"voltage": 12, "arrangement": "series",
                                       "components": [{"kind": "R", "value": 100}, {"kind": "R", "value": 200}, {"kind": "R", "value": 300}]},
         ("circuitikz", "circuit_diagram"))
register("energy_levels", spec_energy_levels, {"transitions": [[3, 2], [4, 2], [2, 1]]},
         ("energy_level_diagram", "bohr_transitions", "hydrogen_spectrum"))
register("pedigree", spec_pedigree, {"people": [
    {"id": "I-1", "sex": "M", "carrier": True}, {"id": "I-2", "sex": "F", "carrier": True},
    {"id": "II-1", "sex": "F", "parents": ["I-1", "I-2"]}, {"id": "II-2", "sex": "M", "affected": True, "parents": ["I-1", "I-2"]},
    {"id": "II-3", "sex": "F", "carrier": True, "parents": ["I-1", "I-2"]}]}, ("pedigree_chart", "family_tree"))
register("sequence_align", spec_sequence_align, {"a": "GATTACA", "b": "GCATGCA"}, ("alignment", "needleman_wunsch"))
register("pseudocode", spec_pseudocode, {"title": "Binary search(A, target)", "lines": [
    "lo <- 0, hi <- n - 1", "while lo <= hi do", "  mid <- (lo + hi) / 2", "  if A[mid] = target then", "    return mid",
    "  else if A[mid] < target then", "    lo <- mid + 1", "  else", "    hi <- mid - 1", "return -1"]}, ("algorithm_box",))
register("bytefield", spec_bytefield, {"preset": "tcp"}, ("packet_header", "header_format", "bit_layout"))
register("timing", spec_timing, {"preset": "dff", "d": "01101001"}, ("timing_diagram", "waveform"))
register("dfa_run", spec_automaton, {"states": ["q0", "q1", "q2"], "start": "q0", "accept": ["q2"],
                                       "transitions": {"q0,a": "q1", "q0,b": "q0", "q1,a": "q1", "q1,b": "q2", "q2,a": "q1", "q2,b": "q0"},
                                       "input": "aab"}, ("dfa_trace",))
register("uml_class", spec_uml, {"classes": [{"name": "Account", "attributes": ["- balance: float"], "methods": ["+ deposit(x)", "+ withdraw(x)"]},
                                             {"name": "Savings", "attributes": ["- rate: float"], "methods": ["+ addInterest()"]}],
                                 "relations": [["Savings", "Account", "inherits"]]}, ("class_diagram", "uml"))
register("block_diagram", spec_block, {"forward": ["Controller", "Plant"], "feedback": "Sensor", "G": "10/(s*(s+2))", "H": "1"},
         ("control_loop", "feedback_system"))
register("beam", spec_beam, {"length": 6, "loads": [{"P": 12, "at": 2}, {"P": 6, "at": 4.5}]},
         ("beam_diagram", "shear_moment", "bending_moment"))
register("distribution", spec_distribution, {"dist": "normal", "mean": 100, "sd": 15, "shade": {"from": 85, "to": 130}},
         ("probability_distribution", "normal_area", "z_area"))
register("conf_interval", spec_ci, {"mean": 72, "sd": 8, "n": 16, "level": 95}, ("confidence_interval", "ci"))
register("latex", spec_raw, {"code": r"\chemfig{H-C(-[2]H)(-[6]H)-C(=[1]O)-[7]H}"}, ("tikz", "raw_latex"))


# molecules: drawn natively from SMILES with RDKit when it is installed (molecule2d.py), chemfig otherwise
def _molecule_first(name, latex_build, style=None):
    def build(cv, v, box, step):
        if LOOK != "image" and v.get("look") != "image":
            try:
                import molecule2d
                if molecule2d.available() and (v.get("smiles") or molecule2d.smiles_for(v)):
                    w = dict(v, type="molecule2d")
                    if style:
                        w["style"] = style
                    nxt = molecule2d.build_molecule(cv, w, box, step)
                    if nxt > step:
                        return nxt
            except Exception as e:
                print(f"[molecule] {name}: RDKit drawing failed ({type(e).__name__}: {str(e)[:80]}); chemfig is used")
        return latex_build(cv, v, box, step)
    visuals.BUILDERS[name] = build


for _n, _style in (("chem_structure", None), ("biomolecule", None), ("lewis", "lewis")):
    _molecule_first(_n, visuals.BUILDERS[_n], _style)
try:
    import molecule2d  # noqa: F401,E402   (registers molecule2d)
except Exception:
    pass


# ======================================================================== rules: when the text asks for one

def _named_molecule(low):
    best = None
    try:
        import molecule2d
        names = set(MOLECULES) | (set(molecule2d.NAMES) if molecule2d.available() else set())
    except Exception:
        names = set(MOLECULES)
    try:                                        # a formula written in the text: H2O, NH3, CH4, CO2, C2H5OH ...
        import molecule2d
        if molecule2d.available():
            for f in re.findall(r"\b(?:[A-Z][a-z]?\d*){1,6}\b", _RAW.get("text", "")):
                if re.search(r"\d", f) and molecule2d.smiles_for({"name": f}):
                    return f                       # as written (NH4), so it is shown as NH₄⁺, not H₄N⁺
    except Exception:
        pass
    elements = {"hydrogen", "oxygen", "nitrogen", "chlorine", "fluorine", "water"} - {"water"}
    for name in sorted(names, key=len, reverse=True):
        if name in elements and not re.search(rf"\b{name} (gas|molecule)", low):
            continue                                # "hydrogen atom", "hydrogenic" are not the H2 molecule
        if len(name) > 4 and re.search(rf"\b{re.escape(name)}s?\b", low):
            return name
    return best


RULES_LATEX = [   # (pattern, type) - strict: only clear mentions
    (r"\bt[- ]accounts?\b|\bledger accounts?\b|post(?:ing|ed)? to the ledger", "t_account"),
    (r"journal entr(y|ies)|general journal|journali[sz]e", "journal_entry"),
    (r"balance sheet|statement of financial position|assets\s*=\s*liabilities\s*\+\s*(owner'?s\s+)?equity|accounting equation", "balance_sheet"),
    (r"income statement|profit and loss|statement of (operations|earnings)|\bp ?& ?l\b", "income_statement"),
    (r"\bswot\b", "swot"),
    (r"organi[sz]ational (chart|structure)|\borg chart\b|chain of command|span of control", "org_tree"),
    (r"critical path|\bcpm\b|\bpert\b|gantt chart|project schedul", "project_gantt"),
    (r"(straight[- ]line|declining[- ]balance|sum[- ]of[- ]the[- ]years).{0,30}depreciation|depreciation schedule", "depreciation"),
    (r"financial ratios?|ratio analysis|current ratio|quick ratio|debt[- ]to[- ]equity|return on (equity|assets)", "ratios"),
    (r"bond (price|pricing|valuation)|coupon rate|yield to maturity|\bytm\b", "bond_price"),
    (r"internal rate of return|\birr\b|payback period|cash flow timeline|discounted cash flow", "cash_flows"),
    (r"lewis (structures?|dots?|diagrams?|formulas?|model)|electron[- ]dot (structure|diagram)|hybridi[sz]|"
     r"vsepr|molecular (shape|geometry)|shapes? (would you expect|of the (molecule|ion|species))|shapes? (of|for) \w*\d|"
     r"bond angles?|lone pairs?", "lewis"),
    (r"pedigree", "pedigree"),
    (r"sequence alignment|needleman|smith[- ]waterman|aligning (dna|protein) sequences", "sequence_align"),
    (r"\bpseudo ?code\b", "pseudocode"),
    (r"\b(tcp|udp|ipv4|ip|ethernet|dns) (header|segment format|packet format|frame format)", "bytefield"),
    (r"timing diagram|flip[- ]flops?|clock edge|rising edge|\blatch(es)?\b", "timing"),
    (r"\buml\b|class diagram", "uml_class"),
    (r"transfer function|closed[- ]loop (system|control|transfer|gain)|feedback control|control systems?\b", "block_diagram"),
    (r"shear force|bending moment|simply supported beam|beam reactions?|cantilever", "beam"),
    (r"confidence interval|margin of error", "conf_interval"),
    (r"poisson distribution|binomial probabilit|exponential distribution|z[- ]scores? and (area|probabilit)|"
     r"area under the (normal|standard normal) curve|normal probabilit", "distribution"),
    (r"energy[- ]level diagram|emission spectr|absorption spectr|line spectr|balmer|lyman|paschen|hydrogen spectrum|"
     r"electron transitions?", "energy_levels"),
    (r"determinant|inverse (of a|matrix)|row[- ]reduc|reduced row echelon|\brref\b|matrix transpose", "matrix_calc"),
    (r"number line|interval notation|solve (the|each) inequalit|compound inequalit", "number_line"),
    (r"area under (the )?curve|definite integral", "shaded_plot"),
    (r"structural formula|functional groups?|organic (molecule|compound)s?|skeletal formula|condensed formula", "chem_structure"),
    (r"chemical equation|reaction (equation|scheme)|reactants and products", "reaction"),
]
RULES_LATEX = [(re.compile(p, re.I), t) for p, t in RULES_LATEX]


def _rdkit():
    try:
        import molecule2d
        return molecule2d.available()
    except Exception:
        return False


def _nums(low, n=12):
    return [float(x.replace(",", "")) for x in re.findall(r"(?<![\w.])-?\d[\d,]*(?:\.\d+)?", low)][:n]


_RAW = {}


def rules_visual_latex(text, low):
    """The text clearly asks for one of the LaTeX drawings: the type with the example input
    (the tutor puts the item's real values in it). None if nothing matches."""
    _RAW["text"] = text
    mol = _named_molecule(low)
    for rx, typ in RULES_LATEX:
        if rx.search(low):
            v = dict(GALLERY.get(typ, {"type": typ}))
            if typ in ("chem_structure", "lewis"):
                if not mol or (typ == "lewis" and mol not in LEWIS and not _rdkit()):
                    continue                     # no molecule named: nothing exact to draw
                v = {"type": typ, "name": mol}
            if typ == "bytefield":
                m = re.search(r"\b(tcp|udp|ipv4|ethernet|dns)\b", low)
                v = {"type": typ, "preset": m.group(1) if m else "tcp"}
            if typ == "reaction":
                if re.search(r"balanc", low):
                    continue                     # balancing: drawlib4's 'balance' finds the coefficients
                eqs = re.findall(r"((?:\d*\s*[A-Z][a-z]?[\w()]*\s*\+\s*)*\d*\s*[A-Z][a-z]?[\w()]*\s*(?:->|→|⇌|<=>)\s*"
                                 r"(?:\d*\s*[A-Z][a-z]?[\w()]*\s*\+\s*)*\d*\s*[A-Z][a-z]?[\w()]*)", text)
                if not eqs:
                    continue
                v = {"type": typ, "equations": [e.strip() for e in eqs[:4]]}
            elif typ == "matrix_calc":
                op = ("det" if "determinant" in low else "inverse" if "inverse" in low else
                      "rref" if re.search(r"row[- ]reduc|echelon|rref", low) else "transpose" if "transpose" in low else "det")
                v.update(op=op, example=True)
            elif typ not in ("bytefield", "chem_structure", "lewis"):
                v["example"] = True              # the example input: the tutor puts the text's real values in
            return v
    if mol and re.search(r"\b(structure|molecule|formula|bond|compound)s?\b", low):
        return {"type": "biomolecule" if mol in ("glucose", "glycine", "alanine", "amino acid", "serine", "cysteine",
                                                 "peptide bond", "dipeptide", "fatty acid", "lactic acid", "pyruvate")
                else "chem_structure", "name": mol}
    return None


MENU = """  Molecules (drawn from SMILES; formula, molar mass, functional groups, lone pairs computed):
  molecule2d [smiles e.g. "CC(=O)O" | name, style full|skeletal|lewis]
  LaTeX drawings (laid out like a textbook, drawn as strokes; the engine computes every number):
  chem_structure [name e.g. "ethanol" | smiles | chemfig]   biomolecule [name glucose|alanine|peptide bond...]   lewis [molecule]
  reaction [equations: ["2H2 + O2 -> 2H2O"], conditions]   t_account [accounts: [{name, debits: [[label, amt]], credits}]]
  journal_entry [entries: [{date, debits, credits, memo}]]   balance_sheet [assets, liabilities, equity: [[name, amt]]]
  income_statement [revenues, cogs, expenses, tax_rate]   swot [strengths, weaknesses, opportunities, threats]
  org_tree [root: {label, children}]   project_gantt [tasks: [{name, duration, after: [...]}]]   pie_chart [slices]
  column_chart [categories, series: [{name, values}]]   cash_flows [flows, rate]   bond_price [face, coupon, ytm, years]
  depreciation [cost, salvage, life, method]   ratios [values: {current_assets, current_liabilities, net_income, ...}]
  align [lines: LaTeX maths, one step per line]   matrix_calc [A, op det|inverse|rref|transpose|multiply, B]
  shaded_plot [functions: [{expr}], x_range, shade: {from, to}]   number_line [points, intervals: [{from, to, open_left}]]
  schematic [voltage, components: [{kind R|C|L|lamp, value}], arrangement]   energy_levels [levels, transitions: [[3, 2]]]
  pedigree [people: [{id, sex, affected, carrier, parents}]]   sequence_align [a, b]   pseudocode [title, lines]
  bytefield [preset tcp|udp|ipv4|ethernet|dns | fields: [[name, bits]]]   timing [preset dff, d "0110" | signals]
  dfa_run [states, start, accept, transitions {"q0,a": "q1"}, input]   uml_class [classes, relations]
  block_diagram [forward, feedback, G, H]   beam [length, loads: [{P, at}], udl]
  distribution [dist normal|binomial|poisson|exponential|uniform, mean, sd, n, p, lambda, shade: {from, to}]
  conf_interval [mean, sd, n, level]   latex [code: any LaTeX/TikZ snippet, packages]  (only if nothing else fits)"""
