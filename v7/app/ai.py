"""
Where the AI runs. The web server has no GPU, so there are two choices:

    "kaggle"  Ollama on the user's own free Kaggle notebook -> address https://....trycloudflare.com
    "off"     no AI: the engine's drawings and the page's own words (fastest)

Set STUDYMATE_SERVER_OLLAMA=http://host:11434 to also offer an Ollama server you run yourself.
"""
import asyncio
import ipaddress
import json
import os
import re
import socket
import urllib.parse
import urllib.request

SERVER_OLLAMA = os.environ.get("STUDYMATE_SERVER_OLLAMA", "").rstrip("/")

CHOICES = {
    "kaggle": "Kaggle GPU (free, your own Kaggle account)",
    "off": "No AI (simple mode, fastest)",
}
if SERVER_OLLAMA:
    CHOICES = {"server": "StudyMate's AI server", **CHOICES}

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


def is_public(url):
    """People paste addresses into a public server: only allow public https addresses, never the server's
    own network (localhost, 10.x, 169.254.x cloud metadata...)."""
    try:
        parts = urllib.parse.urlparse(url)
        if parts.scheme != "https" or not parts.hostname:
            return False
        for info in socket.getaddrinfo(parts.hostname, parts.port or 443):
            ip = ipaddress.ip_address(info[4][0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
                return False
        return True
    except Exception:
        return False


def _get(url, path):
    req = urllib.request.Request(url + path, headers={"User-Agent": "StudyMate"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read(2_000_000).decode())


async def test(where, kaggle_url=""):
    """Ask the Ollama server what models it has. Returns (ok, a sentence for the user)."""
    url = SERVER_OLLAMA if where == "server" else clean_url(kaggle_url)
    if not url:
        return False, "Paste the address from the Kaggle notebook first."
    if where == "kaggle" and not await asyncio.to_thread(is_public, url):
        return False, "That doesn't look like the notebook's address. It starts with https:// and ends in .trycloudflare.com."
    try:
        tags = await asyncio.to_thread(_get, url, "/api/tags")
    except Exception:
        return False, ("Can't reach that address. Check the Kaggle notebook still says READY and copy its "
                       "newest address (it changes every time you press Run All).")
    names = [m.get("model") or m.get("name") or "" for m in tags.get("models", [])]
    if not names:
        return False, "Connected, but no models are downloaded yet."
    missing = [m for m in MODELS if not any(n.split(":")[0] == m.split(":")[0] for n in names)]
    if missing:
        return True, f"Connected, but missing {', '.join(missing)}. Lessons still work.  Wait for READY in the notebook."
    return True, "Connected. Both models are ready, you can make lessons now."


def engine_args(where, kaggle_url=""):
    """The engine command-line options for this choice."""
    if where == "kaggle":
        return ["--ai", "auto", "--ollama-host", clean_url(kaggle_url)]
    if where == "server" and SERVER_OLLAMA:
        return ["--ai", "auto", "--ollama-host", SERVER_OLLAMA]
    return ["--ai", "off", "--vision", "off"]
