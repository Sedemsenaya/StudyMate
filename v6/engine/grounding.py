"""
StudyMate - grounding guard: drop what the AI says that the source never mentions.

Small models drift to the topics of the examples they have seen most (triangles, the hypotenuse,
Pythagoras, algebra) when a page only says "shape" or "figure", and vision models copy a prompt's
format examples back as facts. Used by the page tutor (pagetutor.py) and the lesson teacher (teach.py).
"""
import json
import re

# Small models drift to the topics of the examples they have seen most (triangles, hypotenuse,
# Pythagoras, algebra) when a page only says "shape" or "figure". A sentence that brings in one of
# these topics while the page, the item and the picture never mention it is dropped.
OFF_TOPIC = [  # (pattern in the model's words, stems the source must contain for it to be allowed)
    (r"hypotenuse", ("hypoten", "pythag", "right angle", "right-angle", "right triangle", "trigonom")),
    (r"right[- ]?angle[ds]?|right triangle|90[- ]?degree", ("right angle", "right-angle", "right triangle",
                                                            "90", "perpendicular", "hypoten", "pythag")),
    (r"pythag\w*|a\s*(?:²|\^2|\*\*2)\s*\+\s*b\s*(?:²|\^2|\*\*2)", ("pythag", "hypoten", "right triangle")),
    (r"triangles?\b", ("triang", "pythag", "hypoten", "trigonom")),
    (r"\balgebra(?:ic)?\b", ("algebra", "equation", "solve", "unknown", "variable", "expression", "find", "calculate", "work out", "simplif")),
    (r"quadratic", ("quadratic", "x²", "x^2", "x**2", "squared", "parabola")),
    (r"trigonometr\w*|\bsoh ?cah", ("trig", "sin", "cos", "tan", "angle")),
]
OFF_TOPIC = [(re.compile(p, re.I), stems) for p, stems in OFF_TOPIC]
ECHO = ["8cm is on the longest side, opposite the right angle", "x is the bottom side",
        "the arrow goes from A to B", "the y-axis is time in seconds", "the side opposite the right angle"]


LABEL_RX = re.compile(r"\b(?:part|side|point|arrow|line|box|angle|atom)?\s*(?:labell?ed|marked)\s+['\"‘’“”]?([A-Za-z0-9]{1,8})['\"‘’“”]?")


def _labels_ok(sentence, raw_source):
    """'the part labelled N' only if N is really a label / word on the page."""
    for m in LABEL_RX.finditer(sentence):
        if not re.search(r"(?<![A-Za-z0-9])" + re.escape(m.group(1)) + r"(?![A-Za-z0-9])", raw_source):
            return False
    return True


def _allowed(sentence, source):
    for rx, stems in OFF_TOPIC:
        if rx.search(sentence) and not any(s in source for s in stems):
            return False
    return True


def _echo(s):
    """A 'fact' that is one of the prompt's format examples copied back."""
    w = set(re.findall(r"\w+", s.lower()))
    return any(len(w & set(re.findall(r"\w+", e.lower()))) >= 0.7 * len(set(re.findall(r"\w+", e.lower())))
               for e in ECHO) and len(w) <= 14


def ground_text(text, source):
    """Drop the sentences of text that bring in a topic the source never mentions."""
    if not text:
        return text, 0
    sents = re.split(r"(?<=[.!?])\s+", str(text))
    keep = [s for s in sents if _allowed(s, source)]
    return " ".join(keep).strip(), len(sents) - len(keep)


def ground_tutor(out, source, log=None, where=""):
    """The tutor's answer with off-topic sentences, terms and drawings removed."""
    if not isinstance(out, dict):
        return out
    src = source.lower()
    out = dict(out)
    dropped = 0
    for k in ("intuition", "explain"):            # no pointing at labels the page does not have
        if isinstance(out.get(k), str):
            sents = re.split(r"(?<=[.!?])\s+", out[k])
            keep = [s_ for s_ in sents if _labels_ok(s_, source)]
            dropped += len(sents) - len(keep)
            out[k] = " ".join(keep)
    for k in ("intuition", "explain", "analogy", "misconception", "example", "takeaway", "title", "topic",
              "checkpoint", "checkpoint_answer"):
        if isinstance(out.get(k), str):
            out[k], d = ground_text(out[k], src)
            dropped += d
    if isinstance(out.get("terms"), list):
        n = len(out["terms"])
        out["terms"] = [t for t in out["terms"] if isinstance(t, dict) and
                        _allowed(f"{t.get('term', '')} {t.get('meaning', '')}", src)]
        dropped += n - len(out["terms"])
    if out.get("equation") and not _allowed(str(out["equation"]).replace("**2", "²"), src):
        out["equation"], dropped = "", dropped + 1
    if out.get("equation") and re.search(r"\w\*\*2\s*\+\s*\w\*\*2\s*=\s*\w\*\*2", str(out["equation"])) \
            and not any(s in src for s in ("pythag", "hypoten", "right angle", "right triangle", "triang")):
        out["equation"], dropped = "", dropped + 1
    v = out.get("visual")
    if isinstance(v, dict) and (v.get("type") == "right_triangle" and
                                not any(s in src for s in ("triang", "pythag", "hypoten", "right angle"))
                                or not _allowed(json.dumps(v, ensure_ascii=False), src)):
        out["visual"], dropped = None, dropped + 1
    if dropped and log:
        log(f"[ai] {where}: dropped {dropped} off-topic sentence(s)/drawing(s) the page never mentions")
    return out


def ground_figure(out, source):
    """Picture reading without copied format examples or invented topics."""
    src = source.lower()
    out["facts"] = [f for f in out.get("facts") or [] if not _echo(f) and _allowed(f, src)]
    out["what"], _ = ground_text(out.get("what") or "", src)
    return out
