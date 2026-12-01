"""
Plain-text / LaTeX math -> readable Unicode for Excalidraw text.

    pretty("sin^2(x) + cos^2(x) = 1")   -> "sin²(x) + cos²(x) = 1"
    pretty("\\frac{-b \\pm \\sqrt{b^2-4ac}}{2a}") -> "(-b ± √(b²-4ac)) / (2a)"
    pretty("A = pi x r^2")               -> "A = π × r²"
    pretty("log2(n)")                    -> "log₂(n)"

v2 rendered equations as matplotlib SVG *images*; Excalimate drew those as a
tiny squiggle. v3 keeps every equation as real text, so it is always crisp,
hand-drawn like the rest, and animates like the rest.
"""
import re

SUP = str.maketrans("0123456789+-=()niabcxyk", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿⁱᵃᵇᶜˣʸᵏ")
SUB = str.maketrans("0123456789+-=()aeoxn", "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₒₓₙ")
SUP_OK = set("0123456789+-=()niabcxyk")
SUB_OK = set("0123456789+-=()aeoxn")

GREEK = {"alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "Delta": "Δ", "theta": "θ",
         "lambda": "λ", "mu": "μ", "sigma": "σ", "Sigma": "Σ", "omega": "ω", "Omega": "Ω",
         "phi": "φ", "rho": "ρ", "epsilon": "ε", "tau": "τ", "pi": "π"}
LATEX_SYMBOLS = {r"\pm": "±", r"\mp": "∓", r"\times": "×", r"\cdot": "·", r"\div": "÷",
                 r"\leq": "≤", r"\le": "≤", r"\geq": "≥", r"\ge": "≥", r"\neq": "≠",
                 r"\ne": "≠", r"\approx": "≈", r"\infty": "∞", r"\to": "→",
                 r"\rightarrow": "→", r"\Rightarrow": "⇒", r"\leftarrow": "←", r"\degree": "°",
                 r"\circ": "°", r"\angle": "∠", r"\perp": "⊥", r"\sum": "Σ", r"\int": "∫",
                 r"\partial": "∂", r"\in": "∈", r"\ldots": "…", r"\dots": "…", r"\cdots": "⋯",
                 r"\%": "%", r"\,": " ", r"\;": " ", r"\!": "", r"\quad": "  ", r"\left": "",
                 r"\right": "", r"\log": "log", r"\ln": "ln", r"\sin": "sin", r"\cos": "cos",
                 r"\tan": "tan", r"\lim": "lim", r"\max": "max", r"\min": "min"}
TRIG_LIKE = {"sin", "cos", "tan", "cot", "sec", "csc", "angle", "of", "at", "is", "for",
             "to", "and", "or", "where", "let", "if", "point", "when", "with", "the", "a"}


def _brace(s, i):
    """Return (content, end) of the {...} group starting at s[i] == '{'."""
    depth = 0
    for j in range(i, len(s)):
        if s[j] == "{":
            depth += 1
        elif s[j] == "}":
            depth -= 1
            if depth == 0:
                return s[i + 1:j], j + 1
    return s[i + 1:], len(s)


def _wrap(x):
    x = x.strip()
    return x if re.fullmatch(r"[\d.]+|[A-Za-zπ]", x) else f"({x})"


def latex_to_plain(s):
    s = s.replace("\\\\", "\\").replace("$", "")
    out, i = "", 0
    while i < len(s):
        if s.startswith(r"\frac", i) or s.startswith(r"\dfrac", i) or s.startswith(r"\tfrac", i):
            j = s.index("{", i) if "{" in s[i:] else len(s)
            num, j = _brace(s, j)
            if j < len(s) and s[j] == "{":
                den, j = _brace(s, j)
            else:
                den = ""
            out += f"{_wrap(latex_to_plain(num))}/{_wrap(latex_to_plain(den))}"
            i = j
        elif s.startswith(r"\sqrt", i):
            j = i + 5
            if j < len(s) and s[j] == "[":
                k = s.index("]", j)
                root = s[j + 1:k]
                j = k + 1
                out += root.translate(SUP) if set(root) <= SUP_OK else root
            if j < len(s) and s[j] == "{":
                inner, j = _brace(s, j)
                out += "√" + _wrap(latex_to_plain(inner))
            else:
                out += "√"
            i = j
        elif s[i] == "\\":
            m = re.match(r"\\([A-Za-z]+|.)", s[i:])
            if m is None:                 # lone "\" at a line end (e.g. ASCII tree "/ \")
                out += "\\"
                i += 1
                continue
            name = m.group(0)
            if name in LATEX_SYMBOLS:
                out += LATEX_SYMBOLS[name]
            elif m.group(1) in GREEK:
                out += GREEK[m.group(1)]
            elif m.group(1) in ("text", "mathrm", "mathbf", "operatorname", "textbf", "mathit"):
                pass                      # keep the {...} that follows as plain text
            else:
                out += m.group(1)
            i += len(name)
        else:
            out += s[i]
            i += 1
    return out


def _script(s, mark, table, ok):
    def rep(m):
        body = m.group(1) or m.group(2) or m.group(3)
        body = body.strip()
        if body and set(body) <= ok:
            return body.translate(table)
        return mark + ("(" + body + ")" if len(body) > 1 and not body.startswith("(") else body)
    # x^{...} | x^(...) | x^token
    return re.sub(re.escape(mark) + r"(?:\{([^{}]*)\}|\(([^()]*)\)|([A-Za-z0-9]+|[+-]?\d+))", rep, s)


def _times(s):
    """'5 x 3', 'l x w', 'pi x r', '1/2 x base x height' -> use ×. Leave 'sin x', 'angle x' alone."""
    toks = s.split(" ")
    chained = False
    for k in range(1, len(toks) - 1):
        if toks[k] not in ("x", "X", "*"):
            continue
        prev, nxt = toks[k - 1], toks[k + 1]
        p = prev.strip("(),").rstrip("⁰¹²³⁴⁵⁶⁷⁸⁹ⁿ").lower()
        prev_ok = (re.fullmatch(r"[\d.,/]+|π|\)|[a-wyz]|[\d.]+[a-z]{0,2}", prev) is not None
                   or prev.endswith(")") or prev.endswith("²") or chained)
        nxt_ok = nxt not in ("=", ",", "") and not nxt.startswith(("=", ","))
        if p in TRIG_LIKE:
            prev_ok = False
        if prev_ok and nxt_ok or toks[k] == "*":
            toks[k] = "×"
            chained = True
        else:
            chained = False
    return " ".join(toks)


def pretty(s):
    """Best-effort readable math. Safe on ordinary sentences (leaves words alone)."""
    if not s:
        return ""
    s = str(s)
    if "\\" in s or "$" in s:
        s = latex_to_plain(s)
    s = re.sub(r"\bsqrt\s*\(", "√(", s)
    s = re.sub(r"\bsqrt\s+(\w+)", r"√\1", s)
    s = re.sub(r"\bpi\b", "π", s)
    s = re.sub(r"\btheta\b", "θ", s)
    s = re.sub(r"\balpha\b", "α", s)
    s = re.sub(r"\bbeta\b", "β", s)
    s = re.sub(r"\blog2\b", "log₂", s)
    s = re.sub(r"\blog10\b", "log₁₀", s)
    s = re.sub(r"\blog_(\d+)", lambda m: "log" + m.group(1).translate(SUB), s)
    s = re.sub(r"(?<=\d) ?degrees\b", "°", s) if re.search(r"\d ?degrees\b", s) and len(s) < 40 else s
    s = s.replace("**", "^").replace("<=", "≤").replace(">=", "≥").replace("!=", "≠")
    s = s.replace("+/-", "±").replace("->", "→").replace("~=", "≈")
    s = _script(s, "^", SUP, SUP_OK)
    # identifiers like student_id, aws_db_instance, __init__ are code, not subscripts
    s = re.sub(r"\b\w*[A-Za-z]{2}\w*_\w+|\w+_\w*[A-Za-z]{2}\w*|\b_\w+", lambda m: m.group(0).replace("_", "\x00"), s)
    s = _script(s, "_", SUB, SUB_OK)
    s = s.replace("\x00", "_")
    s = _times(s)
    s = re.sub(r"(\d) π", r"\1π", s)
    s = s.replace("{", "").replace("}", "")
    return re.sub(r"[ \t]+", " ", s).strip()


# ---------------------------------------------------------------- textbook equations (LaTeX look)
# An equation line with real structure (powers, roots, fractions) is drawn as a typeset image:
# matplotlib's own TeX engine ("mathtext"), so no LaTeX install is needed. Anything it cannot read
# stays hand-drawn text (pretty() above), so nothing is ever lost.

FUNC_TEX = {"sin": r"\sin", "cos": r"\cos", "tan": r"\tan", "log": r"\log", "ln": r"\ln",
            "exp": r"\exp", "lim": r"\lim", "max": r"\max", "min": r"\min"}
UNI_TEX = {"·": r" \cdot ", "×": r" \times ", "÷": r" \div ", "≈": r" \approx ", "±": r" \pm ",
           "≤": r" \leq ", "≥": r" \geq ", "≠": r" \neq ", "→": r" \rightarrow ", "∞": r"\infty ",
           "°": r"^{\circ}", "∠": r"\angle ", "Δ": r"\Delta ", "θ": r"\theta ", "π": r"\pi ",
           "α": r"\alpha ", "β": r"\beta ", "λ": r"\lambda ", "μ": r"\mu ", "σ": r"\sigma ",
           "ω": r"\omega ", "ρ": r"\rho ", "φ": r"\phi ", "%": r"\%", "#": r"\#", "&": r"\&"}
UNITS = {"cm", "mm", "km", "kg", "mg", "ms", "min", "hr", "kJ", "kW", "Pa", "kPa", "mol", "mL", "Hz",
         "atm", "cal", "kcal", "rad", "deg", "nm", "um", "MPa", "GPa", "kN", "eV", "mph", "ft", "in",
         "yd", "lb", "oz", "sec", "hrs", "mins", "kHz", "MHz", "GHz", "dB", "kb", "MB", "GB"}
SUP_DIG = {c: str(i) for i, c in enumerate("⁰¹²³⁴⁵⁶⁷⁸⁹")}
SUB_DIG = {c: str(i) for i, c in enumerate("₀₁₂₃₄₅₆₇₈₉")}
STRUCTURE = re.compile(r"\^|\*\*|sqrt|√|\\frac|\\sqrt|[²³⁰¹⁴-⁹]|\)\s*/|/\s*\(|\d\s*/\s*\d|\\[a-z]+")


def has_structure(s):
    """Worth typesetting: powers, roots or fractions, and not a sentence."""
    s = str(s or "")
    if re.search(r"\\(frac|sqrt|lim|int|left|cdot|Delta)", s):    # LaTeX from the solver: always
        return True
    words = re.findall(r"[A-Za-z]{3,}", re.sub(r"\\[a-z]+|sqrt|sin|cos|tan|log|exp", "", s))
    return bool(STRUCTURE.search(s)) and len(words) <= 4 and len(s) <= 90


def _group(s, i):
    """s[i] == '(' -> (inside, index after the matching ')')."""
    depth = 0
    for j in range(i, len(s)):
        depth += {"(": 1, ")": -1}.get(s[j], 0)
        if depth == 0:
            return s[i + 1:j], j + 1
    return s[i + 1:], len(s)


def to_tex(s):
    """'c = sqrt(6^2 + 8^2) ≈ 10 cm' -> 'c = \\sqrt{6^{2} + 8^{2}} \\approx 10\\ \\mathrm{cm}'."""
    s = str(s or "").strip()
    if "\\" in s:                                  # already LaTeX (from the model)
        return s.replace("$", "").replace("\\dfrac", "\\frac").replace("\\tfrac", "\\frac")
    s = s.replace("**", "^").replace("√(", "sqrt(")
    s = re.sub(r"√(\w+)", r"sqrt(\1)", s)
    s = re.sub(r"[⁰¹²³⁴⁵⁶⁷⁸⁹]+", lambda m: "^(" + "".join(SUP_DIG[c] for c in m.group(0)) + ")", s)
    s = re.sub(r"[₀₁₂₃₄₅₆₇₈₉]+", lambda m: "_(" + "".join(SUB_DIG[c] for c in m.group(0)) + ")", s)
    s = s.replace("*", "·")

    def conv(t):
        out, i = "", 0
        while i < len(t):
            m = re.match(r"sqrt\s*\(", t[i:])
            if m:
                inner, j = _group(t, i + m.end() - 1)
                out += r"\sqrt{" + conv(inner) + "}"
                i = j
                continue
            if t[i] in "^_" and i + 1 < len(t):
                if t[i + 1] == "(":
                    inner, j = _group(t, i + 1)
                else:
                    m2 = re.match(r"-?[A-Za-z0-9.]+", t[i + 1:])
                    inner, j = (m2.group(0), i + 1 + m2.end()) if m2 else ("", i + 1)
                out += t[i] + "{" + conv(inner) + "}"
                i = j
                continue
            m = re.match(r"[A-Za-z]{2,}", t[i:])
            if m and not (i and t[i - 1] == "\\"):
                w = m.group(0)
                out += FUNC_TEX.get(w) or (r"\pi " if w == "pi" else rf"\{w} " if w in GREEK
                                           else r"\mathrm{" + w + "}" if w in UNITS or len(w) > 3
                                           else w)          # '4ac' is a times c, not a word
                i += m.end()
                continue
            ch = t[i]
            out += UNI_TEX.get(ch, ch)
            i += 1
        return out
    tex = conv(s)
    words = []                                     # keep 'km/h' a unit, not a fraction

    def hide(m):
        words.append(m.group(0))
        return f"\x01{len(words) - 1}\x01"
    tex = re.sub(r"\\mathrm\{[^{}]*\}(?:\s*/\s*[A-Za-z]+)?", hide, tex)
    # a/b with simple sides -> a fraction: 3/4, (a+b)/2, \sqrt{x}/2
    side = r"(\{[^{}]*\}|\\sqrt\{[^{}]*\}|\([^()]*\)|[A-Za-z0-9.]+(?:\^\{[^{}]*\})?)"
    for _ in range(3):
        tex2 = re.sub(side + r"\s*/\s*" + side,
                      lambda m: r"\frac{" + _unparen(m.group(1)) + "}{" + _unparen(m.group(2)) + "}", tex)
        if tex2 == tex:
            break
        tex = tex2
    tex = re.sub(r"\x01(\d+)\x01", lambda m: re.sub(r"/\s*([A-Za-z]+)$", r"/\\mathrm{\1}",
                                                    words[int(m.group(1))]), tex)
    tex = re.sub(r"(?<=[0-9A-Za-z}])\s+(?=\\mathrm)", r"\\ ", tex)   # '10 cm' keeps its space
    return re.sub(r"\s+", " ", tex).strip()


def _unparen(x):
    x = x.strip()
    return x[1:-1] if x.startswith("(") and x.endswith(")") and _group(x, 0)[1] == len(x) else x


def tex_svg(s, color="#1e1e1e"):
    """Typeset one equation line -> (svg bytes, width_pt, height_pt), or None if it cannot."""
    try:
        import io
        import matplotlib
        matplotlib.use("Agg")
        from matplotlib import mathtext, rc_context
        tex = re.sub(r"\\frac(?=\s*\{)", r"\\dfrac", to_tex(s))   # full-size numerators, like a book
        buf = io.BytesIO()
        with rc_context({"mathtext.fontset": "cm", "svg.fonttype": "path"}):
            mathtext.math_to_image(f"${tex}$", buf, format="svg", color=color)
        svg = buf.getvalue()
        m = re.search(rb'width="([\d.]+)pt" height="([\d.]+)pt"', svg)
        if not m:
            return None
        return svg, float(m.group(1)), float(m.group(2))
    except Exception:
        return None


if __name__ == "__main__":
    for t in ["c^2 = 6^2 + 8^2", "c = sqrt(100) ≈ 10 cm", "x = (-b ± sqrt(b^2 - 4ac))/(2a)",
              "A = π·r²", "v = d/t = 120/2 = 60 km/h", "sin(θ) = 3/5", "x_1 + x_2 = 7",
              "PV = nRT", "E = m·c^2 = 9·10^16 J", "n = 12/2 = 6 mol", "x = 4/3 ≈ 1.333"]:
        print(f"{t!r:40} -> {to_tex(t)!r:60} {'ok' if tex_svg(t) else 'FAIL'}")
    for t in ["sin^2(x) + cos^2(x) = 1", "a^2 + b^2 = c^2", "A = pi x r^2, C = 2 x pi x r",
              "A = 1/2 x base x height", "A = l x w", "sin x = opp / hyp", "about log2(n) steps",
              r"x = \frac{-b \pm \sqrt{b^2-4ac}}{2a}", "sqrt(48^2 + 27^2) = sqrt(3033)",
              "5 x sin(60), about 4.33 m", "O(n^2)", "O(n log n)", "cm^2", "x_1 + x_2",
              "$\\sin^2 x + \\cos^2 x = 1$", "Relative to another angle x, the side across from x"]:
        print(f"{t!r:45} -> {pretty(t)}")
