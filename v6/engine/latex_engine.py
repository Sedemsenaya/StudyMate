"""
StudyMate - LaTeX renderer: a LaTeX snippet -> a transparent PNG for an Excalidraw scene.

    from latex_engine import render, available
    png_b64, w, h = render(r"\\chemfig{H-C(-[2]H)(-[6]H)-C(=[1]O)-[7]H}", ["chemfig"])

Finds a TeX engine once: STUDYMATE_TEX (full path to pdflatex/lualatex/tectonic), then PATH, then
the usual MiKTeX / TeX Live folders on Windows. Without one, render() returns None and every
LaTeX visual draws its hand-drawn fallback instead (the run never stops).

Install on Windows (either):
  winget install MiKTeX.MiKTeX         # then: MiKTeX Console -> Settings -> "Always install missing packages"
  winget install TeXLive.TeXLive       # full install, every package already there (big)
  (or tectonic: winget install Tectonic.Tectonic - downloads packages itself)

Every result (and every failure, with the TeX log) is cached in Engine/Output/.latex_cache,
keyed by the snippet, so a re-run or the test-draw does not compile twice.
Safety: -no-shell-escape, and snippets with \\write18, \\input, \\openout ... are refused.
"""
import base64
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path

import paths  # noqa: E402
CACHE = Path(os.environ.get("STUDYMATE_LATEX_CACHE", paths.CACHE / "latex"))
TIMEOUT = int(os.environ.get("STUDYMATE_LATEX_TIMEOUT", 180))     # MiKTeX may install a package first
SCALE = 3.0                                                        # 216 dpi
MAX_SIDE = 2400

ALLOWED = {"chemfig", "mhchem", "circuitikz", "pgfplots", "pgf-pie", "pgfgantt", "forest", "bytefield",
           "tikz-timing", "algpseudocode", "algorithm", "booktabs", "siunitx", "tikz", "amsmath", "amssymb",
           "xcolor", "array", "multirow", "colortbl", "tabularx", "modiagram", "tikz-3dplot", "tkz-euclide",
           "chemmacros", "bm", "mathtools", "cancel", "tikz-qtree", "genealogytree", "pgfplotstable", "makecell",
           "fp", "calc", "graphicx", "textcomp", "gensymb", "esvect", "physics"}
FORBIDDEN = re.compile(r"\\(write18|immediate|input|include|openout|openin|read|catcode|csname|ShellEscape|"
                       r"directlua|newwrite|newread|special|usepackage|documentclass|end\s*\{document\})", re.I)
_LOCK = threading.Lock()
_TEX = {"path": None, "tried": False, "warned": False}


def find_tex():
    """Path of a TeX engine, or None."""
    with _LOCK:
        if _TEX["tried"]:
            return _TEX["path"]
        _TEX["tried"] = True
        cands = [os.environ.get("STUDYMATE_TEX")]
        cands += [shutil.which(x) for x in ("pdflatex", "lualatex", "tectonic")]
        la, pf = os.environ.get("LOCALAPPDATA", ""), os.environ.get("ProgramFiles", r"C:\Program Files")
        cands += [os.path.join(la, r"Programs\MiKTeX\miktex\bin\x64\pdflatex.exe"),
                  os.path.join(pf, r"MiKTeX\miktex\bin\x64\pdflatex.exe")]
        cands += sorted(glob.glob(r"C:\texlive\*\bin\windows\pdflatex.exe") +
                        glob.glob(r"C:\texlive\*\bin\win32\pdflatex.exe"), reverse=True)
        cands += [os.path.join(la, r"Programs\Tectonic\tectonic.exe"), str(Path.home() / ".cargo/bin/tectonic.exe")]
        for c in cands:
            if c and Path(c).exists():
                _TEX["path"] = str(c)
                break
        return _TEX["path"]


def available():
    return bool(find_tex())


def _bad(body):
    return bool(FORBIDDEN.search(body))


def document(body, packages=(), tikzlibs=(), preamble=""):
    pk = []
    for p in packages:
        opt, _, name = p.rpartition("]") if "]" in p else ("", "", p)
        name = name.strip()
        if name not in ALLOWED:
            continue
        pk.append(f"\\usepackage{opt + ']' if opt else ''}{{{name}}}")
    tl = f"\\usetikzlibrary{{{','.join(tikzlibs)}}}" if tikzlibs else ""
    return "\n".join([
        r"\documentclass[border=8pt,varwidth=40cm]{standalone}",
        r"\ifdefined\pdfgentounicode\input glyphtounicode\pdfgentounicode=1\fi",   # real Unicode for maths letters
        r"\usepackage[T1]{fontenc}", r"\usepackage{amsmath,amssymb}", r"\usepackage[table]{xcolor}",
        *pk, r"\usepackage{tikz}" if "tikz" not in packages else "", tl,
        r"\ifdefined\pgfplotsset\pgfplotsset{compat=1.17}\fi",
        preamble, r"\begin{document}", r"\sffamily", body, r"\end{document}"])


def _compile(tex, src):
    work = Path(tempfile.mkdtemp(prefix="smtex_"))
    try:
        (work / "s.tex").write_text(src, encoding="utf-8")
        name = Path(tex).name.lower()
        if name.startswith("tectonic"):
            cmd = [tex, "--keep-logs", "--outdir", str(work), str(work / "s.tex")]
        else:
            cmd = [tex, "-interaction=nonstopmode", "-halt-on-error", "-no-shell-escape",
                   "-output-directory", str(work), str(work / "s.tex")]
        flags = 0x08000000 if os.name == "nt" else 0                # CREATE_NO_WINDOW
        r = subprocess.run(cmd, cwd=work, capture_output=True, text=True, timeout=TIMEOUT,
                           creationflags=flags, errors="replace")
        pdf = work / "s.pdf"
        if r.returncode != 0 or not pdf.exists():
            log = (work / "s.log").read_text(errors="replace") if (work / "s.log").exists() else r.stdout + r.stderr
            err = [ln for ln in log.splitlines() if ln.startswith("!") or "Error" in ln][:4]
            return None, " | ".join(err) or (r.stdout + r.stderr)[-300:]
        return pdf.read_bytes(), ""
    except subprocess.TimeoutExpired:
        return None, f"timed out after {TIMEOUT}s"
    except Exception as ex:
        return None, f"{type(ex).__name__}: {ex}"
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _raster(pdf_bytes):
    import io
    import pypdfium2 as pdfium
    doc = pdfium.PdfDocument(pdf_bytes)
    try:
        page = doc[0]
        w, h = page.get_size()
        s = min(SCALE, MAX_SIDE / max(w, h, 1))
        img = page.render(scale=s, fill_color=(255, 255, 255, 0)).to_pil()
        buf = io.BytesIO()
        img.save(buf, "PNG", optimize=True)
        return base64.b64encode(buf.getvalue()).decode(), img.width, img.height
    finally:
        doc.close()


def render(body, packages=(), tikzlibs=(), preamble="", log=None):
    """LaTeX body -> (png_base64, width, height) or None. Cached, failures too."""
    if not body or _bad(body) or _bad(preamble.replace("\\usetikzlibrary", "")):
        return None
    src = document(body, packages, tikzlibs, preamble)
    key = hashlib.sha1(src.encode()).hexdigest()[:24]
    CACHE.mkdir(parents=True, exist_ok=True)
    png, meta, err = CACHE / f"{key}.png", CACHE / f"{key}.json", CACHE / f"{key}.err"
    pdf_path = CACHE / f"{key}.pdf"
    if png.exists() and meta.exists():
        m = json.loads(meta.read_text())
        return base64.b64encode(png.read_bytes()).decode(), m["w"], m["h"]
    if err.exists():
        return None
    tex = find_tex()
    if not tex:
        if not _TEX["warned"]:
            _TEX["warned"] = True
            (log or print)("[latex] no TeX engine found (pdflatex / lualatex / tectonic): LaTeX drawings use "
                           "their hand-drawn fallback. Install MiKTeX (winget install MiKTeX.MiKTeX) or set STUDYMATE_TEX")
        return None
    pdf, why = _compile(tex, src)
    if not pdf:
        err.write_text(why + "\n\n" + src, encoding="utf-8")
        (log or print)(f"[latex] compile failed ({why[:160]}); fallback drawing used. Source: {err.name}")
        return None
    b64, w, h = _raster(pdf)
    pdf_path.write_bytes(pdf)
    png.write_bytes(base64.b64decode(b64))
    meta.write_text(json.dumps({"w": w, "h": h}))
    return b64, w, h


UNI = {"≤": r"$\le$", "≥": r"$\ge$", "≠": r"$\neq$", "±": r"$\pm$", "×": r"$\times$", "÷": r"$\div$",
       "→": r"$\to$", "←": r"$\leftarrow$", "⇒": r"$\Rightarrow$", "↔": r"$\leftrightarrow$", "⇌": r"$\rightleftharpoons$",
       "°": r"\textdegree{}", "µ": r"$\mu$", "μ": r"$\mu$", "π": r"$\pi$", "Δ": r"$\Delta$", "δ": r"$\delta$",
       "θ": r"$\theta$", "λ": r"$\lambda$", "σ": r"$\sigma$", "Σ": r"$\Sigma$", "α": r"$\alpha$", "β": r"$\beta$",
       "γ": r"$\gamma$", "ω": r"$\omega$", "Ω": r"$\Omega$", "ρ": r"$\rho$", "φ": r"$\varphi$", "ε": r"$\varepsilon$",
       "∞": r"$\infty$", "√": r"$\surd$", "²": r"$^2$", "³": r"$^3$", "¹": r"$^1$", "½": r"$\frac12$", "≈": r"$\approx$",
       "∈": r"$\in$", "∑": r"$\Sigma$", "€": r"\texteuro{}", "£": r"\pounds{}", "–": "--", "—": "---", "•": r"$\bullet$",
       "✓": r"$\checkmark$", "…": r"\ldots{}", "·": r"$\cdot$", "′": "'", "″": "''"}


def render_pdf(body, packages=(), tikzlibs=(), preamble="", log=None):
    """Like render(), but returns the compiled PDF's bytes (for drawing it as Excalidraw strokes)."""
    if not render(body, packages, tikzlibs, preamble, log):
        return None
    key = hashlib.sha1(document(body, packages, tikzlibs, preamble).encode()).hexdigest()[:24]
    p = CACHE / f"{key}.pdf"
    if not p.exists():                                   # cached before PDFs were kept: compile once more
        pdf, _ = _compile(find_tex(), document(body, packages, tikzlibs, preamble))
        if not pdf:
            return None
        p.write_bytes(pdf)
    return p.read_bytes()


def esc(s):
    """Plain text -> safe LaTeX text (maths symbols and Greek letters typeset, unknown symbols dropped)."""
    s = str(s)
    rep = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#", "_": r"\_",
           "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}"}
    out = []
    for c in s:
        if c in rep:
            out.append(rep[c])
        elif c in UNI:
            out.append(UNI[c])
        elif ord(c) < 0x250 or c in "‘’“”":         # Latin letters with accents are fine with T1 + utf8
            out.append(c)
    return "".join(out)
