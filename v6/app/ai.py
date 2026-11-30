"""
Where the AI runs. StudyMate v6 has exactly two places, and both are just an Ollama server:

    "pc"      Ollama on this computer            -> address http://localhost:11434
    "kaggle"  Ollama on your own Kaggle notebook -> address https://....trycloudflare.com
    "off"     no AI: the engine's drawings and the page's own words (fastest)
"""
import asyncio
import json
import os
import re
import urllib.request

CHOICES = {
    "pc": "My PC (Ollama, free and private)",
    "kaggle": "Kaggle GPU (free, your own Kaggle account)",
    "off": "No AI (simple mode, fastest)",
}

# On a public web server with no GPU, set STUDYMATE_LOCAL_AI=0 so people only see Kaggle and No AI.
if os.environ.get("STUDYMATE_LOCAL_AI", "1") == "0":
    CHOICES.pop("pc")

LOCAL_OLLAMA = os.environ.get("OLLAMA_HOST_URL", "http://localhost:11434")
MODELS = ("qwen3:8b", "qwen2.5vl:7b")          # text model, picture model (the Kaggle notebook pulls both)

# Your public Kaggle notebook. Every user opens it, clicks "Copy & Edit" and runs it on their own account.
KAGGLE_NOTEBOOK = os.environ.get("STUDYMATE_KAGGLE_NOTEBOOK",
                                 "https://www.kaggle.com/code/collinssed/studymate-kaggle-ollama")


def clean_url(url):
    """Fix what people paste: spaces, quotes, a missing https://, a trailing slash or /api/... part."""
    url = (url or "").strip().strip('"').strip("'")
    if not url:
        return ""
    if not re.match(r"https?://", url):
        url = "https://" + url
    return re.sub(r"/(api(/.*)?)?$", "", url.rstrip("/"))


def _get(url, path):
    req = urllib.request.Request(url + path, headers={"User-Agent": "StudyMate"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode())


async def test(where, kaggle_url=""):
    """Ask the Ollama server what models it has. Returns (ok, a sentence for the user)."""
    url = LOCAL_OLLAMA if where == "pc" else clean_url(kaggle_url)
    if not url:
        return False, "Paste the address from the Kaggle notebook first."
    try:
        tags = await asyncio.to_thread(_get, url, "/api/tags")
    except Exception:
        if where == "pc":
            return False, "Ollama isn't running on this computer. Install it from ollama.com and start it."
        return False, ("Can't reach that address. Check the Kaggle notebook still says READY and copy its "
                       "newest address (it changes every time you press Run All).")
    names = [m.get("model") or m.get("name") or "" for m in tags.get("models", [])]
    if not names:
        return False, "Connected, but no models are downloaded yet."
    missing = [m for m in MODELS if not any(n.split(":")[0] == m.split(":")[0] for n in names)]
    if missing:
        tip = "  Run:  " + "  and  ".join(f"ollama pull {m}" for m in missing) if where == "pc" else \
              "  Wait for READY in the notebook."
        return True, f"Connected, but missing {', '.join(missing)}. Lessons still work.{tip}"
    return True, "Connected. Both models are ready, you can make lessons now."


def engine_args(where, kaggle_url=""):
    """The engine command-line options for this choice."""
    if where == "off":
        return ["--ai", "off", "--vision", "off"]
    if where == "kaggle":
        return ["--ai", "auto", "--ollama-host", clean_url(kaggle_url)]
    return ["--ai", "auto", "--ollama-host", LOCAL_OLLAMA]      # pc: Ollama on this computer
