"""
Worked algebra, step by step: limits, derivatives, integrals, simplifying.

The model only says WHAT to do ({"op": "limit", "expr": "(sqrt(625-(7+dx)^2)-24)/dx",
"var": "dx", "at": "0"}); SymPy does every step, so each line is right, and each line comes
with a short note saying what was done. The lines are LaTeX, so the equation visual typesets them.

    derive({"op": "limit", "expr": "(sqrt(625-(7+dx)^2)-24)/dx", "var": "dx", "at": "0"})
    -> lines:  lim (sqrt(625-(Δx+7)^2) - 24)/Δx        the limit to find
               = 0/0 when Δx = 0                       can't substitute yet
               = ... · (√... + 24)/(√... + 24)         multiply by the conjugate
               = (-Δx^2 - 14Δx) / (Δx(√... + 24))      (a-b)(a+b) = a^2 - b^2, then expand
               = -Δx(Δx + 14) / (Δx(√... + 24))        factor out Δx
               = -(Δx + 14)/(√... + 24)                cancel Δx
               = -14/48 = -7/24                        now let Δx -> 0
"""
import re

OPS = {"limit": "limit", "lim": "limit", "derivative": "derivative", "differentiate": "derivative",
       "diff": "derivative", "integral": "integral", "integrate": "integral", "simplify": "simplify",
       "factor": "factor", "factorise": "factor", "factorize": "factor", "expand": "expand"}
FUNCS = {"sqrt", "sin", "cos", "tan", "asin", "acos", "atan", "log", "ln", "exp", "pi", "E", "oo",
         "Abs", "abs", "sec", "csc", "cot", "sinh", "cosh", "tanh"}


def _norm(s):
    s = str(s or "").strip()
    s = re.sub(r"^\s*lim\w*\s*(_\{[^}]*\}|\([^)]*->[^)]*\))?\s*", "", s)          # 'lim_{dx->0} ...'
    s = re.sub(r"^\s*(d/d\w+|∫)\s*", "", s)
    s = re.sub(r"\s*d([a-z])\s*$", "", s) if s.startswith("∫") else s
    s = (s.replace("Δ", "d").replace("∆", "d").replace("−", "-").replace("×", "*").replace("·", "*")
         .replace("÷", "/").replace("²", "^2").replace("³", "^3").replace("√", "sqrt").replace("π", "pi")
         .replace("∞", "oo"))
    s = re.sub(r"\b[Dd]elta_?\s*([a-z])\b", r"d\1", s)
    s = re.sub(r"\binf(inity)?\b", "oo", s)
    return s


def _parse(text, names):
    import sympy as sp
    from sympy.parsing.sympy_parser import (convert_xor, implicit_multiplication_application,
                                            parse_expr, standard_transformations)
    T = standard_transformations + (implicit_multiplication_application, convert_xor)
    s = _norm(text)
    if s.count("=") == 1:                          # 'f(x) = x^2 + 1' -> the right-hand side
        s = s.split("=")[1]
    words = set(re.findall(r"\b[A-Za-z_]\w*\b", s)) - FUNCS
    for w in words:
        names.setdefault(w, sp.Symbol(w))
    loc = dict(names, pi=sp.pi, E=sp.E, e=names.get("e", sp.E), oo=sp.oo, ln=sp.log, abs=sp.Abs)
    return parse_expr(s, local_dict=loc, transformations=T)


def _display_names(names):
    """dx -> Δx, dt -> Δt, theta -> θ in the typeset lines."""
    out = {}
    for n, sym in names.items():
        if re.fullmatch(r"d[a-z]", n):
            out[sym] = r"\Delta " + n[1]
        elif n in ("theta", "alpha", "beta", "phi", "lambda", "mu", "omega"):
            out[sym] = "\\" + n
    return out


def _spoken(v):
    """-7/24 -> 'minus 7 over 24' (for the voice)."""
    import sympy as sp
    v = sp.nsimplify(v) if getattr(v, "is_number", False) else v
    if isinstance(v, sp.Rational) and v.q != 1:
        return f"{'minus ' if v < 0 else ''}{abs(v.p)} over {v.q}"
    s = str(v).replace("**2", " squared").replace("**3", " cubed").replace("**", " to the power ")
    s = s.replace("*", " ").replace("sqrt", "the square root of ").replace(" + ", " plus ").replace(" - ", " minus ")
    s = s.replace("/", " over ")
    return ("minus " + s[1:]) if s.startswith("-") else s


def derive(work):
    """{"op", "expr", "var", "at" | "from"/"to"} -> {"lines": [{"math", "note"}], "value", "answer",
    "say", "setup"} or None. Never raises."""
    try:
        return _derive(work)
    except Exception:
        return None


def _derive(work):
    import sympy as sp
    if not isinstance(work, dict):
        return None
    op = OPS.get(str(work.get("op") or "").strip().lower())
    if not op or not str(work.get("expr") or "").strip():
        return None
    names = {}
    var_name = _norm(work.get("var") or "").strip() or None
    if var_name:
        if not var_name.isidentifier():
            return None
        names[var_name] = sp.Symbol(var_name)
    e = _parse(work["expr"], names)
    free = sorted(e.free_symbols, key=str)
    v = names.get(var_name) if var_name else (free[0] if len(free) == 1 else None)
    if v is None and op in ("limit", "derivative", "integral"):
        v = next((s for s in free if str(s) in ("x", "dx", "h", "t", "n")), None)
        if v is None:
            return None
    show = _display_names(names)
    L = lambda z: sp.latex(z, symbol_names=show)
    V = L(v) if v is not None else ""
    steps = []                                     # (latex, note)

    if op == "limit":
        at = _parse(str(work.get("at", "0")), names) if str(work.get("at", "")).strip() else sp.Integer(0)
        true = sp.limit(e, v, at)
        steps.append((rf"\lim_{{{V} \to {L(at)}}} {L(e)}", "the limit to find"))
        direct = e.subs(v, at)
        if direct.is_finite and not direct.has(sp.nan, sp.zoo) and sp.simplify(direct - true) == 0:
            with sp.evaluate(False):
                put = e.subs(v, at)
            steps.append((f"= {L(put)} = {L(true)}", f"substitute {V} = {L(at)} directly"))
        else:
            num, den = sp.fraction(sp.together(e))
            if at.is_finite and num.subs(v, at) == 0 and den.subs(v, at) == 0:
                steps.append((r"= \frac{0}{0}" + rf"\ \mathrm{{when}}\ {V} = {L(at)}",
                              "can't substitute yet: simplify first"))
            roots = [t for t in sp.Add.make_args(num) if t.has(sp.sqrt(sp.Symbol("_")).func) and
                     any(p.exp == sp.Rational(1, 2) for p in t.atoms(sp.Pow))]
            e2 = None
            if isinstance(num, sp.Add) and len(sp.Add.make_args(num)) == 2 and len(roots) == 1:
                r = roots[0]
                rest = num - r
                conj = r - rest
                top = sp.expand(num * conj)
                bottom = sp.Mul(den, conj, evaluate=False)
                steps.append((rf"= {L(e)} \cdot \frac{{{L(conj)}}}{{{L(conj)}}}",
                              "multiply top and bottom by the conjugate"))
                steps.append((rf"= \frac{{{L(top)}}}{{{L(bottom)}}}", "(a - b)(a + b) = a² - b², then expand"))
                ft = sp.factor(top)
                if ft != top:
                    steps.append((rf"= \frac{{{L(ft)}}}{{{L(bottom)}}}", f"factor out {_plain_var(V)}"))
                e2 = sp.cancel(ft / den) / conj
                steps.append((f"= {L(e2)}", "cancel the common factor"))
            else:
                fn, fd = sp.factor(num), sp.factor(den)
                if (fn, fd) != (num, den):
                    steps.append((rf"= \frac{{{L(fn)}}}{{{L(fd)}}}", "factor top and bottom"))
                e2 = sp.cancel(sp.together(e))
                if e2 != e:
                    steps.append((f"= {L(e2)}", "cancel the common factor"))
            got = e2.subs(v, at) if e2 is not None else sp.nan
            if e2 is not None and got.is_finite and sp.simplify(got - true) == 0:
                with sp.evaluate(False):
                    put = e2.subs(v, at)
                last = f"= {L(put)}"
                n2, d2 = sp.fraction(sp.together(e2))
                n2, d2 = sp.simplify(n2.subs(v, at)), sp.simplify(d2.subs(v, at))
                if d2 != 1 and n2.is_number and d2.is_number and sp.gcd(n2, d2) != 1:
                    last += rf" = \frac{{{L(n2)}}}{{{L(d2)}}}"          # -14/48 before -7/24
                if not last.endswith(L(true)):
                    last += f" = {L(true)}"
                steps.append((last, f"now let {_plain_var(V)} → {L(at)}"))
            else:                                  # the steps did not get there: just the true limit
                steps = steps[:1] + [(f"= {L(true)}", "a standard limit")]
        value = true
        name = "the limit"

    elif op == "derivative":
        d = sp.diff(e, v)
        steps.append((rf"\frac{{d}}{{d {V}}}\left({L(e)}\right)", "the derivative to find"))
        terms = e.as_ordered_terms() if isinstance(e, sp.Add) else ()
        if 1 < len(terms) <= 5:                    # d/dx of each term, then the sum
            parts = [rf"\frac{{d}}{{d {V}}}\left({L(t)}\right)" for t in terms]
            steps.append(("= " + " + ".join(parts), "split into terms"))
            steps.append(("= " + " + ".join(f"\\left({L(sp.diff(t, v))}\\right)" for t in terms),
                          "differentiate each term"))
        steps.append((f"= {L(d)}", "tidy up" if terms else "use the derivative rules"))
        s2 = sp.simplify(d)
        if L(s2) != L(d) and len(L(s2)) < len(L(d)):
            steps.append((f"= {L(s2)}", "simplify"))
            d = s2
        value, name = d, "the derivative"

    elif op == "integral":
        lo, hi = work.get("from"), work.get("to")
        F = sp.integrate(e, v)
        if F.has(sp.Integral):
            return None
        if str(lo or "").strip() and str(hi or "").strip():
            a, b = _parse(str(lo), names), _parse(str(hi), names)
            steps.append((rf"\int_{{{L(a)}}}^{{{L(b)}}} {L(e)}\,d{V}", "the integral to find"))
            steps.append((rf"= \left[{L(F)}\right]_{{{L(a)}}}^{{{L(b)}}}", "find an antiderivative"))
            with sp.evaluate(False):
                fb, fa = F.subs(v, b), F.subs(v, a)
            val = sp.simplify(F.subs(v, b) - F.subs(v, a))
            steps.append((rf"= \left({L(fb)}\right) - \left({L(fa)}\right) = {L(val)}",
                          "top limit minus bottom limit"))
            value = val
        else:
            steps.append((rf"\int {L(e)}\,d{V}", "the integral to find"))
            steps.append((f"= {L(F)} + C", "integrate each term; add the constant C"))
            value = F
        name = "the integral"

    else:                                          # simplify / factor / expand
        f = {"simplify": sp.simplify, "factor": sp.factor, "expand": sp.expand}[op]
        r = f(e)
        steps.append((L(e), f"to {op}"))
        if op == "simplify" and sp.factor(e) not in (e, r):
            steps.append((f"= {L(sp.factor(e))}", "factor"))
        steps.append((f"= {L(r)}", {"simplify": "cancel and tidy up", "factor": "take out common factors",
                                    "expand": "multiply out the brackets"}[op]))
        value, name = r, "the result"

    if len(steps) < 2:
        return None
    if len(steps) > 7:                             # first, the last five: what fits on screen
        steps = steps[:1] + steps[-6:]
    lines = [{"math": m, "note": n} for m, n in steps]
    plain = str(sp.nsimplify(value) if value.is_number else value).replace("**", "^")
    say = " ".join(f"{n[0].upper()}{n[1:]}." for _, n in steps[1:] if n and n != "a standard limit") + \
        f" So {name} is {_spoken(value)}."
    say = say.strip()
    say = _voice(say)
    return {"lines": lines, "value": float(value) if value.is_number and value.is_real else None,
            "answer": f"{name} = {plain}", "say": say, "setup": lines[:2], "derived": True}


def chunks(d, most=4):
    """A long working as scenes of at most `most` lines; each scene after the first starts from the
    line the previous one ended on. -> [(lines, say)]"""
    lines = d["lines"]
    if len(lines) <= most + 1:
        return [(lines, d["say"])]
    out, i = [], 0
    while i < len(lines):
        part = lines[max(0, i - 1):i + most] if i else lines[:most]
        new = part[1:]                             # the first line was explained already
        say = " ".join(f"{l['note'][0].upper()}{l['note'][1:]}." for l in new if l.get("note"))
        out.append((part, _voice(say)))
        i += most if not i else most - 1
    end = d["say"][d["say"].rfind("So "):] if "So " in d["say"] else ""
    out[-1] = (out[-1][0], f"{out[-1][1]} {end}".strip())                 # the answer, said once at the end
    return out


def _voice(t):
    """What the narrator says: 'Δx' -> 'delta x', '→' -> 'go to'."""
    t = re.sub(r"[Δ∆]\s*([a-z])", r"delta \1", t)
    return t.replace(" → ", " go to ").replace("a² - b²", "a squared minus b squared").replace("  ", " ")


def _plain_var(V):
    return V.replace(r"\Delta ", "Δ").replace("\\", "")


if __name__ == "__main__":
    import json
    for w in [{"op": "limit", "expr": "(sqrt(625-(7+dx)^2)-24)/dx", "var": "dx", "at": "0"},
              {"op": "limit", "expr": "(x^2-9)/(x-3)", "var": "x", "at": "3"},
              {"op": "limit", "expr": "sin(x)/x", "var": "x", "at": "0"},
              {"op": "derivative", "expr": "x^3 + 2x^2 - 5x", "var": "x"},
              {"op": "integral", "expr": "3x^2 + 1", "var": "x", "from": "0", "to": "2"},
              {"op": "simplify", "expr": "(x^2 - 1)/(x + 1)"}]:
        d = derive(w)
        print(w["op"], d["answer"] if d else None)
        for l in (d or {}).get("lines", []):
            print(f"   {l['math']:90}  {l['note']}")
        print("  say:", (d or {}).get("say"))
