"""
StudyMate icon resolver: concept word -> icon for an Excalidraw scene.

Sources, tried in order (change PREFER to reorder):
  1. excalidraw  - community Excalidraw libraries (hand-drawn, native shapes, MIT)
                   git clone --depth 1 https://github.com/excalidraw/excalidraw-libraries
  2. bioicons    - 2,800+ life-science SVG icons (CC0 / CC-BY / CC-BY-SA, credit needed)
                   git clone --depth 1 https://github.com/duerrsimon/bioicons
  3. local       - Iconify icon sets installed with npm, read offline (license-filtered,
                   keyword index, ranked by the lesson subject). In Engine/:
                     npm i @iconify-json/mdi @iconify-json/tabler @iconify-json/carbon
                           @iconify-json/healthicons @iconify-json/medical-icon @iconify-json/noto
                           @iconify-json/fluent-emoji-flat @iconify-json/devicon @iconify-json/logos
                           @iconify-json/simple-icons @iconify-json/vscode-icons @iconify-json/game-icons
                           @iconify-json/twemoji @iconify-json/streamline-color
                   (or the whole @iconify/json, ~700 MB). Any folder of SVGs can be added too:
                   Engine/icons_extra/<set name>/*.svg + LICENSE.txt whose first line is the
                   SPDX id (e.g. "CC-BY-4.0") and second line the author, e.g. Servier Medical Art.
  4. iconify     - the same sets online via https://api.iconify.design (needs internet)
  5. emoji       - always available fallback

Usage:
    from icons import IconResolver
    icons = IconResolver(excalidraw_dir="icons/excalidraw-libraries",
                         bioicons_dir="icons/bioicons")
    hit = icons.find("mitochondrion")      # -> IconHit or None
    els, files = hit.to_excalidraw(x, y, size=90)

Matching uses word matching by default. If Ollama is running with
nomic-embed-text, pass use_embeddings=True to also match by meaning
("powerhouse of the cell" -> mitochondrion).
"""
import base64
import copy
import difflib
import json
import os
import re
import time
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass, field
from pathlib import Path

PREFER = ["excalidraw", "bioicons", "local", "iconify", "emoji"]
# libraries whose items are abstract symbols, not pictures (add more as you find them)
BLOCK_LIBRARIES = {"astronomical symbols", "despair", "hearts"}
MIN_SCORE = {"excalidraw": 0.82, "bioicons": 0.82, "local": 0.84, "iconify": 0.0, "emoji": 0.0}
ICONIFY_SETS = "openmoji,noto,fluent-emoji-flat,streamline-color,mdi"  # colorful sets first
CACHE_DIR = __import__("paths").CACHE / "icons"

# other names the LLM might use -> the name an icon actually has. Extend freely.
ALIASES = {"hard drive": "hard disk", "hdd": "hard disk", "ssd": "disk", "storage": "disk",
           "hash table": "hashing table", "hash map": "hashing table", "hashmap": "hashing table",
           "and gate": "and", "or gate": "or", "not gate": "not", "xor gate": "xor",
           "browser": "web app", "web browser": "web app", "website": "web app",
           "web page": "web app", "webpage": "web app", "pc": "computer", "desktop": "computer",
           "mobile phone": "smartphone", "phone": "smartphone", "access point": "wifi",
           "mitochondria": "mitochondrion", "powerhouse": "mitochondrion"}

EMOJI = {"sun": "☀️", "leaf": "🍃", "plant": "🌱", "tree": "🌳", "water": "💧", "cell": "🦠",
         "bacteria": "🦠", "virus": "🦠", "dna": "🧬", "gene": "🧬", "heart": "❤️",
         "brain": "🧠", "lung": "🫁", "bone": "🦴", "blood": "🩸", "microscope": "🔬",
         "energy": "⚡", "atp": "⚡", "fire": "🔥", "glucose": "🍬", "oxygen": "🫧",
         "server": "🖥️", "computer": "💻", "router": "📡", "database": "🗄️", "cloud": "☁️",
         "lock": "🔒", "key": "🔑", "email": "📧", "phone": "📱", "globe": "🌍",
         "earth": "🌍", "book": "📘", "clock": "⏰", "money": "💰", "factory": "🏭"}


# ---------------- text matching ----------------

def _tokens(s):
    s = re.sub(r"([a-z])([A-Z])", r"\1 \2", str(s))
    s = re.sub(r"[_\-./]+|\d+", " ", s.lower())
    out = []
    for t in s.split():
        if len(t) > 3 and t.endswith("ies"):
            t = t[:-3] + "y"
        elif len(t) > 3 and t.endswith("s") and not t.endswith("ss"):
            t = t[:-1]
        out.append(t)
    return out


def _same(a, b):
    """Same word, allowing Latin/English plural endings: mitochondrion ~ mitochondria."""
    if a == b:
        return True
    p = len(os.path.commonprefix([a, b]))
    return p >= 6 and p >= max(len(a), len(b)) - 3


def word_score(query, name):
    """1.0 = same words; ~0.9 = name contains all query words; else fuzzy ratio."""
    q, n = _tokens(query), _tokens(name)
    if not q or not n:
        return 0.0
    if len(q) == len(n) and all(_same(a, b) for a, b in zip(q, n)):
        return 1.0
    if all(any(_same(t, u) for u in n) for t in q):
        return 0.95 - 0.03 * (len(n) - len(q))      # shorter names win
    a, b = " ".join(q), " ".join(n)
    return difflib.SequenceMatcher(None, a, b).ratio() * 0.9


# ---------------- results ----------------

@dataclass
class IconHit:
    source: str            # excalidraw | bioicons | iconify | emoji
    name: str
    score: float
    elements: list = None  # excalidraw library elements
    svg: bytes = None      # svg file contents
    emoji: str = None
    credit: str = ""       # author + license, for the video credits
    extra: dict = field(default_factory=dict)

    def to_excalidraw(self, x, y, size=90):
        """Return (elements, files) placed in a size x size box with top-left (x, y)."""
        if self.elements is not None:
            return place_library_item(self.elements, x, y, size), {}
        if self.svg is not None:
            return svg_image_element(self.svg, x, y, size)
        if self.emoji:
            return [_emoji_text(self.emoji, x, y, size)], {}
        return [], {}


# ---------------- excalidraw library items ----------------

def _load_library_items(root):
    items = []
    for p in Path(root).glob("libraries/**/*.excalidrawlib"):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except (ValueError, UnicodeDecodeError):
            continue
        lib_name = p.stem.replace("-", " ")
        raw = d.get("libraryItems") or d.get("library") or []
        for i, it in enumerate(raw):
            if isinstance(it, dict):
                name, els = it.get("name") or "", it.get("elements") or []
            else:                       # old format: a bare list of elements
                name, els = "", it
            els = [e for e in els if isinstance(e, dict) and not e.get("isDeleted")]
            if not els or any(e.get("type") == "image" for e in els):
                continue                # skip items needing external image files
            if not name:                # unnamed: use any text inside the item
                texts = [e.get("text", "") for e in els if e.get("type") == "text"]
                name = " ".join(texts)[:40]
            if name.strip() and lib_name not in BLOCK_LIBRARIES:
                items.append({"name": name.strip(), "library": lib_name,
                              "path": str(p), "index": i, "elements": els})
    return items


def place_library_item(elements, x, y, size):
    """Copy a library item, give it fresh ids, scale it into a size x size box at (x, y)."""
    els = copy.deepcopy(elements)
    minx = min(e["x"] for e in els)
    miny = min(e["y"] for e in els)
    maxx = max(e["x"] + max(e.get("width", 0), 0) for e in els)
    maxy = max(e["y"] + max(e.get("height", 0), 0) for e in els)
    k = size / max(maxx - minx, maxy - miny, 1)
    ox = x + (size - (maxx - minx) * k) / 2
    oy = y + (size - (maxy - miny) * k) / 2
    new_id = {e["id"]: uuid.uuid4().hex[:16] for e in els}
    new_group = {}
    group = uuid.uuid4().hex[:16]
    for e in els:
        e["id"] = new_id[e["id"]]
        e["x"] = ox + (e["x"] - minx) * k
        e["y"] = oy + (e["y"] - miny) * k
        e["width"] = e.get("width", 0) * k
        e["height"] = e.get("height", 0) * k
        if "points" in e:
            e["points"] = [[px * k, py * k] for px, py in e["points"]]
        if "fontSize" in e:
            e["fontSize"] = e["fontSize"] * k
        e["strokeWidth"] = max(1, e.get("strokeWidth", 1) * min(k, 1.5))
        e["groupIds"] = [new_group.setdefault(g, uuid.uuid4().hex[:16])
                         for g in e.get("groupIds", [])] + [group]
        if e.get("containerId"):
            e["containerId"] = new_id.get(e["containerId"])
        e["boundElements"] = [dict(b, id=new_id[b["id"]]) for b in (e.get("boundElements") or [])
                              if b.get("id") in new_id] or None
        for key in ("startBinding", "endBinding"):
            b = e.get(key)
            e[key] = dict(b, elementId=new_id[b["elementId"]]) if b and b.get("elementId") in new_id else None
        e["frameId"] = None
        e["locked"] = False
        e["version"] = 1
    return els


# ---------------- svg icons ----------------

def _svg_size(svg):
    head = svg[:2000].decode("utf-8", "ignore")
    m = re.search(r'viewBox="\s*[-\d.]+[\s,]+[-\d.]+[\s,]+([\d.]+)[\s,]+([\d.]+)', head)
    if m:
        return float(m.group(1)), float(m.group(2))
    w = re.search(r'\bwidth="([\d.]+)', head)
    h = re.search(r'\bheight="([\d.]+)', head)
    return (float(w.group(1)), float(h.group(1))) if w and h else (1.0, 1.0)


def crop_svg(svg):
    """Tighten the viewBox to the drawn content (many icon SVGs have big empty margins).
    Needs `pip install cairosvg`; returns the svg unchanged if that isn't available."""
    try:
        import io
        import cairosvg
        from PIL import Image
    except ImportError:
        return svg
    head = svg[:3000].decode("utf-8", "ignore")
    m = re.search(r'viewBox="\s*([-\d.]+)[\s,]+([-\d.]+)[\s,]+([\d.]+)[\s,]+([\d.]+)\s*"', head)
    if not m:
        return svg
    vx, vy, vw, vh = map(float, m.groups())
    try:
        png = cairosvg.svg2png(bytestring=svg, output_width=256)
        img = Image.open(io.BytesIO(png)).convert("RGBA")
        box = img.getchannel("A").getbbox()
    except Exception:
        return svg
    if not box:
        return svg
    sx, sy = vw / img.width, vh / img.height
    pad = 0.04 * max(vw, vh)
    nx, ny = vx + box[0] * sx - pad, vy + box[1] * sy - pad
    nw, nh = (box[2] - box[0]) * sx + 2 * pad, (box[3] - box[1]) * sy + 2 * pad
    new = f'viewBox="{nx:.2f} {ny:.2f} {nw:.2f} {nh:.2f}"'
    text = svg.decode("utf-8", "ignore").replace(m.group(0), new, 1)
    tag = re.search(r"<svg\b[^>]*>", text)
    if tag:                                   # drop fixed width/height so the viewBox rules
        clean = re.sub(r'\s(width|height)="[^"]*"', "", tag.group(0))
        text = text[:tag.start()] + clean + text[tag.end():]
    return text.encode("utf-8")


def svg_image_element(svg, x, y, size):
    svg = crop_svg(svg)
    vw, vh = _svg_size(svg)
    k = size / max(vw, vh, 1e-6)
    w, h = vw * k, vh * k
    file_id = uuid.uuid4().hex
    files = {file_id: {"id": file_id, "mimeType": "image/svg+xml",
                       "dataURL": "data:image/svg+xml;base64," + base64.b64encode(svg).decode(),
                       "created": int(time.time() * 1000)}}
    el = {"id": uuid.uuid4().hex[:16], "type": "image", "fileId": file_id, "status": "saved",
          "scale": [1, 1], "x": x + (size - w) / 2, "y": y + (size - h) / 2,
          "width": w, "height": h, "angle": 0, "strokeColor": "transparent",
          "backgroundColor": "transparent", "fillStyle": "solid", "strokeWidth": 1,
          "strokeStyle": "solid", "roughness": 0, "opacity": 100, "groupIds": [],
          "frameId": None, "roundness": None, "seed": 1, "version": 1, "versionNonce": 1,
          "isDeleted": False, "boundElements": None, "updated": 1, "link": None, "locked": False}
    return [el], files


def _emoji_text(ch, x, y, size):
    fs = size * 0.8
    return {"id": uuid.uuid4().hex[:16], "type": "text", "x": x, "y": y, "width": size,
            "height": size, "angle": 0, "strokeColor": "#1e1e1e", "backgroundColor": "transparent",
            "fillStyle": "solid", "strokeWidth": 1, "strokeStyle": "solid", "roughness": 0,
            "opacity": 100, "groupIds": [], "frameId": None, "roundness": None, "seed": 1,
            "version": 1, "versionNonce": 1, "isDeleted": False, "boundElements": None,
            "updated": 1, "link": None, "locked": False, "text": ch, "originalText": ch,
            "fontSize": fs, "fontFamily": 5, "textAlign": "center", "verticalAlign": "middle",
            "containerId": None, "lineHeight": 1.25, "autoResize": True}


def _load_bioicons(root):
    items = []
    for p in Path(root).glob("static/icons/*/*/*/*.svg"):
        lic, category, author = p.parts[-4], p.parts[-3], p.parts[-2]
        items.append({"name": p.stem, "category": category.replace("_", " "),
                      "author": author.replace("-", " "), "license": lic, "path": str(p)})
    return items


# ---------------- local Iconify sets (offline, license-filtered) ----------------

# Licenses an icon may have and still go into a video. CC-BY needs a credit (kept in IconHit.credit).
# Share-alike (the video would have to be CC-BY-SA too), non-commercial and GPL sets are left out
# unless you add them here or set STUDYMATE_ICON_LICENSES="MIT,CC-BY-SA-4.0,...".
ALLOW_LICENSES = {"CC0-1.0", "MIT", "Apache-2.0", "ISC", "BSD-2-Clause", "BSD-3-Clause", "0BSD",
                  "Unlicense", "OFL-1.1", "MPL-2.0", "CC-BY-3.0", "CC-BY-4.0"}
NEEDS_CREDIT = re.compile(r"^CC-BY", re.I)
# brand logo sets: only good when the lesson is about technology ("apple" in biology is a fruit)
BRAND_CATEGORIES = {"logos", "programming", "brands / social"}
# variants that are a different meaning from the base word: penalised unless the query asks for them
MODIFIERS = {"off", "outline", "alert", "remove", "plus", "minus", "cancel", "check", "edit", "sync",
             "question", "clock", "cog", "lock", "search", "star", "heart", "arrow", "box", "circle",
             "multiple", "variant", "outlined", "filled", "sharp", "rounded", "small", "negative",
             "slash", "x", "dot", "badge", "settings", "wordmark", "plain", "original", "line"}
# subject words -> sets to try first (by Iconify prefix). Extend freely.
SUBJECT_SETS = [
    (r"bio|medic|anatom|physiol|health|nurs|pharma|immun|genet|micro|neuro|cell|disease|clinic",
     ["healthicons", "medical-icon", "fluent-emoji-flat", "noto", "twemoji", "mdi"]),
    (r"comput|program|software|code|algorithm|data|network|cloud|aws|azure|devops|security|cyber|"
     r"database|sql|web|linux|python|java|\bcs\b|machine learning|\bai\b|llm",
     ["devicon", "logos", "vscode-icons", "simple-icons", "carbon", "mdi", "fluent-emoji-flat", "tabler"]),
    (r"physic|mechanic|electr|circuit|optic|energy|motion|force|momentum|chem|molecul|atom",
     ["mdi", "carbon", "game-icons", "fluent-emoji-flat", "noto", "tabler"]),
    (r"math|algebra|geometr|calcul|statistic|probab|trigon|pythag|equation",
     ["tabler", "mdi", "carbon", "fluent-emoji-flat"]),
    (r"geo|gis|map|earth|climate|weather|ecolog|environment",
     ["carbon", "mdi", "fluent-emoji-flat", "noto", "tabler"]),
    (r"econ|business|financ|market|account|trade",
     ["fluent-emoji-flat", "noto", "carbon", "mdi", "tabler"]),
]
DEFAULT_SETS = ["fluent-emoji-flat", "noto", "twemoji", "mdi", "tabler", "carbon"]


def _allowed(spdx):
    extra = {x.strip() for x in os.environ.get("STUDYMATE_ICON_LICENSES", "").split(",") if x.strip()}
    return bool(spdx) and (spdx in ALLOW_LICENSES or spdx in extra)


def _iconify_files(root):
    """(prefix, icons.json path, info dict) for every installed set, either npm layout."""
    out, root = [], Path(root)
    for p in sorted(root.glob("@iconify-json/*/icons.json")):           # @iconify-json/<prefix>
        info_p = p.parent / "info.json"
        info = json.loads(info_p.read_text(encoding="utf-8")) if info_p.exists() else {}
        out.append((p.parent.name, p, info))
    big = root / "@iconify" / "json" / "json"                           # @iconify/json (all sets)
    have = {o[0] for o in out}
    for p in sorted(big.glob("*.json")) if big.exists() else []:
        if p.stem not in have:
            out.append((p.stem, p, None))                                # info is inside the file
    return out


class LocalIcons:
    """Offline Iconify sets (and folders of SVGs) with a word index.

    find(concept, subject) -> IconHit or None. Only names (and aliases) are matched, so an icon is
    used only when its own name says what it is; the lesson subject decides which sets win a tie."""

    def __init__(self, node_modules=None, extra_dir=None, log=print):
        self.sets, self.items, self.index, self.skipped, self.raw = {}, [], {}, [], []
        for prefix, path, info in _iconify_files(node_modules) if node_modules else []:
            try:
                data = json.loads(Path(path).read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            info = info or data.get("info") or {}
            lic = (info.get("license") or {}).get("spdx") or (info.get("license") or {}).get("title", "")
            if not _allowed(lic):
                self.skipped.append(f"{prefix} ({lic or 'no license'})")
                continue
            self.sets[prefix] = {"name": info.get("name") or prefix, "license": lic,
                                 "author": (info.get("author") or {}).get("name", ""),
                                 "palette": bool(info.get("palette")),
                                 "brand": str(info.get("category", "")).lower() in BRAND_CATEGORIES,
                                 "data": data}
            for name in data.get("icons", {}):
                self._add(prefix, name)
            for name, al in (data.get("aliases") or {}).items():
                if al.get("parent") in data.get("icons", {}) and not any(k in al for k in ("hFlip", "vFlip", "rotate")):
                    self._add(prefix, name)
        if extra_dir and Path(extra_dir).exists():                       # plain SVG folders
            for d in sorted(p for p in Path(extra_dir).iterdir() if p.is_dir()):
                lic_f = next((d / n for n in ("LICENSE.txt", "LICENSE", "license.txt") if (d / n).exists()), None)
                head = lic_f.read_text(encoding="utf-8", errors="ignore").splitlines() if lic_f else []
                lic = head[0].strip() if head else ""
                if not _allowed(lic):
                    self.skipped.append(f"{d.name} ({lic or 'no LICENSE.txt'})")
                    continue
                self.sets[d.name] = {"name": d.name, "license": lic, "author": head[1].strip() if len(head) > 1 else "",
                                     "palette": True, "brand": False, "data": None, "dir": d}
                for f in d.rglob("*.svg"):
                    self._add(d.name, str(f.relative_to(d))[:-4])
        # names that are brands somewhere ("apple", "slack"): in a non-tech lesson an icon with that
        # exact name in a general set is probably the logo too (mdi:apple is the Apple logo)
        self.brand_names = {" ".join(t) for p_, n_, t in self.items if self.sets[p_]["brand"]}
        if log:
            n = len(self.items)
            log(f"[icons] local sets: {n} icons in {len(self.sets)} sets"
                + (f"; left out (license): {', '.join(self.skipped)}" if self.skipped else ""))

    def _add(self, prefix, name):
        k = len(self.items)
        toks = _tokens(Path(name).name)
        self.items.append((prefix, name, toks))
        self.raw.append(re.sub(r"[_\-./\s]+", " ", Path(name).name.lower()).strip())
        for t in set(toks):
            self.index.setdefault(t, []).append(k)
            if len(t) >= 6:                                  # mitochondria ~ mitochondrion
                self.index.setdefault("~" + t[:6], []).append(k)

    def __len__(self):
        return len(self.items)

    def _candidates(self, q):
        seen = set()
        for t in q:
            for key in (t, "~" + t[:6]) if len(t) >= 6 else (t,):
                for k in self.index.get(key, ()):
                    if k not in seen:
                        seen.add(k)
                        yield k

    @staticmethod
    def _order(subject):
        s = str(subject or "").lower()
        for rx, prefs in SUBJECT_SETS:
            if re.search(rx, s):
                return prefs, bool(re.search(SUBJECT_SETS[1][0], s))
        return DEFAULT_SETS, False

    def best(self, concept, subject=None):
        q = _tokens(concept)
        if not q:
            return None
        prefs, tech = self._order(subject)
        best, best_s = None, 0.0
        for k in self._candidates(q):
            prefix, name, toks = self.items[k]
            st = self.sets[prefix]
            s = word_score(concept, " ".join(toks))
            if s < 0.6:
                continue
            extra = [t for t in toks if not any(_same(t, u) for u in q)]
            s -= 0.04 * sum(t in MODIFIERS for t in extra)       # "heart-off", "cell-phone-lock"
            if prefix in prefs:
                s += 0.05 - 0.005 * prefs.index(prefix)          # the subject's own sets first
            if not tech and (st["brand"] or " ".join(toks) in self.brand_names):
                s -= 0.12                                        # a logo only for tech lessons
            raw_q = re.sub(r"[_\-./\s]+", " ", concept.lower()).strip()
            if self.raw[k] == raw_q:
                s += 0.03                                        # the exact name beats a near one
            elif re.search(r"\d", self.raw[k]) and not re.search(r"\d", raw_q):
                s -= 0.06                                        # "cloud9" is not "cloud"
            if st["palette"]:
                s += 0.02                                        # colour reads better on video
            if s > best_s:
                best, best_s = k, s
        if best is None:
            return None
        prefix, name, _ = self.items[best]
        return prefix, name, min(best_s, 1.0)

    def svg(self, prefix, name, ink="#1e1e1e"):
        st = self.sets[prefix]
        if st.get("dir"):
            return (st["dir"] / f"{name}.svg").read_bytes()
        data = st["data"]
        icons, aliases = data.get("icons", {}), data.get("aliases") or {}
        ic = icons.get(name) or icons.get((aliases.get(name) or {}).get("parent", ""))
        if not ic:
            return None
        left, top = ic.get("left", data.get("left", 0)), ic.get("top", data.get("top", 0))
        w = ic.get("width", data.get("width", 16))
        h = ic.get("height", data.get("height", 16))
        body = ic["body"].replace("currentColor", ink)
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{left} {top} {w} {h}" '
                f'width="{w}" height="{h}">{body}</svg>').encode("utf-8")

    def credit(self, prefix, name):
        st = self.sets[prefix]
        who = f" by {st['author']}" if st["author"] else ""
        return f"{st['name']}{who} ({st['license']}): {name}" + (" - credit required" if NEEDS_CREDIT.match(st["license"]) else "")


# ---------------- optional embeddings ----------------

class _Embedder:
    def __init__(self, model="nomic-embed-text"):
        import numpy as np
        import ollama
        self.np, self.ollama, self.model = np, ollama, model

    def embed(self, texts):
        out = []
        for i in range(0, len(texts), 256):
            out += self.ollama.embed(model=self.model, input=texts[i:i + 256])["embeddings"]
        v = self.np.array(out, dtype="float32")
        return v / self.np.linalg.norm(v, axis=1, keepdims=True)


LIFE_SCIENCE = ("bio", "medic", "anatom", "physiol", "health", "life science", "ecolog",
                "genetic", "microbio", "immun", "zoolog", "botan", "nursing", "neuro", "cell")


def is_life_science(subject):
    if not subject:
        return True                      # unknown subject: allow everything
    s = str(subject).lower()
    return any(k in s for k in LIFE_SCIENCE)


# ---------------- the resolver ----------------

class IconResolver:
    def __init__(self, excalidraw_dir=None, bioicons_dir=None, use_iconify=True,
                 use_embeddings=False, prefer=PREFER, iconify_dir=None, extra_dir=None):
        self.prefer = prefer
        self.use_iconify = use_iconify
        self.sources = {"excalidraw": _load_library_items(excalidraw_dir) if excalidraw_dir else [],
                        "bioicons": _load_bioicons(bioicons_dir) if bioicons_dir else []}
        # installed Iconify sets: Engine/node_modules next to the excalidraw libraries, unless given
        base = Path(excalidraw_dir).resolve().parent if excalidraw_dir else Path.cwd()
        iconify_dir = iconify_dir or (base / "node_modules")
        extra_dir = extra_dir or (base / "icons_extra")
        try:
            self.local = LocalIcons(iconify_dir if Path(iconify_dir).exists() else None, extra_dir)
        except Exception as ex:                  # a broken set never stops a run
            print(f"[icons] local sets off ({type(ex).__name__}: {ex})")
            self.local = None
        self.emb = None
        self.vecs = {}
        if use_embeddings:
            try:
                self.emb = _Embedder()
                CACHE_DIR.mkdir(parents=True, exist_ok=True)
                for src, items in self.sources.items():
                    self.vecs[src] = self._cached_vectors(src, items)
            except Exception as ex:            # Ollama not running etc.
                print(f"[icons] embeddings off: {ex}")
                self.emb = None
        print("[icons] " + ", ".join(f"{k}: {len(v)}" for k, v in self.sources.items())
              + (f", local: {len(self.local)}" if self.local else ""))

    def _cached_vectors(self, src, items):
        np = self.emb.np
        path = CACHE_DIR / f"{src}_{len(items)}.npy"
        if path.exists():
            return np.load(path)
        v = self.emb.embed([self._search_text(src, it) for it in items])
        np.save(path, v)
        return v

    @staticmethod
    def _search_text(src, it):
        return it["name"] if src == "excalidraw" else f'{it["name"]} {it["category"]}'

    def _best_local(self, src, concept):
        items = self.sources.get(src) or []
        if not items:
            return None, 0.0
        scores = [word_score(concept, it["name"]) for it in items]
        if self.emb is not None and src in self.vecs:
            q = self.emb.embed([concept])[0]
            sem = self.vecs[src] @ q
            scores = [max(w, float(s)) for w, s in zip(scores, sem)]
        best = max(range(len(items)), key=scores.__getitem__)
        return items[best], scores[best]

    def _iconify(self, concept):
        q = urllib.parse.quote(concept)
        url = f"https://api.iconify.design/search?query={q}&limit=5&prefixes={ICONIFY_SETS}"
        try:
            with urllib.request.urlopen(url, timeout=8) as r:
                icons = json.load(r).get("icons", [])
            if not icons:
                return None
            prefix, name = icons[0].split(":", 1)
            with urllib.request.urlopen(f"https://api.iconify.design/{prefix}/{name}.svg?height=128",
                                        timeout=8) as r:
                svg = r.read()
            return IconHit("iconify", icons[0], 0.8, svg=svg, credit=f"Iconify: {icons[0]}")
        except Exception:
            return None

    def find(self, concept, subject=None):
        """Best icon for a concept, following PREFER order. None if nothing fits.
        Pass the lesson subject so life-science icons aren't used for, say, maths
        ("cone" would otherwise match a retina cone cell)."""
        if not concept:
            return None
        concept = str(concept).strip()
        self._skip = set() if is_life_science(subject) else {"bioicons"}
        self._subject = subject
        hit = self._find(concept)
        alias = ALIASES.get(concept.lower())
        if (hit is None or hit.source in ("iconify", "emoji")) and alias:
            better = self._find(alias)
            if better is not None and better.source not in ("iconify", "emoji"):
                return better
        return hit

    def _find(self, concept):
        for src in self.prefer:
            if src in getattr(self, "_skip", ()):
                continue
            if src in ("excalidraw", "bioicons"):
                it, score = self._best_local(src, concept)
                if it is None or score < MIN_SCORE[src]:
                    continue
                if src == "excalidraw":
                    return IconHit(src, it["name"], score, elements=it["elements"],
                                   credit=f'Excalidraw library "{it["library"]}" (MIT)')
                return IconHit(src, it["name"], score, svg=Path(it["path"]).read_bytes(),
                               credit=f'Bioicons: {it["name"]} by {it["author"]} ({it["license"]})')
            if src == "local" and getattr(self, "local", None):
                b = self.local.best(concept, getattr(self, "_subject", None))
                if b and b[2] >= MIN_SCORE["local"]:
                    svg = self.local.svg(b[0], b[1])
                    if svg:
                        return IconHit("local", f"{b[0]}:{b[1]}", b[2], svg=svg,
                                       credit=self.local.credit(b[0], b[1]))
                continue
            if src == "iconify" and self.use_iconify:
                hit = self._iconify(concept)
                if hit:
                    return hit
            if src == "emoji":
                for t in _tokens(concept):
                    if t in EMOJI:
                        return IconHit("emoji", t, 0.5, emoji=EMOJI[t])
        return None
