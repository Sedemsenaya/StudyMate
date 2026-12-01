"""
Videos are not public files. The player and the Download button get a signed link that only works for
that account's own video and expires after a few hours:

    /media/<account id>/<file name>?exp=<time>&sig=<signature>          (add &dl=1 to download)
"""
import hashlib
import hmac
import re
import time
from pathlib import Path
from urllib.parse import quote

from fastapi import HTTPException, Request
from fastapi.responses import FileResponse, PlainTextResponse

from app import config, db

LINK_HOURS = 6


def _sign(uid, name, exp):
    msg = f"{uid}/{name}/{exp}".encode()
    return hmac.new(config.secret().encode(), msg, hashlib.sha256).hexdigest()[:32]


def video_dir(uid):
    return config.USERS / uid / "Output"


def link(uid, video, download=False):
    """A signed link to one of this account's videos (video = its full path)."""
    name = Path(video).name
    exp = int(time.time()) + LINK_HOURS * 3600
    url = f"/media/{uid}/{quote(name)}?exp={exp}&sig={_sign(uid, name, exp)}"
    return url + "&dl=1" if download else url


def add_routes(api):
    @api.get("/media/{uid}/{name}")
    async def media(uid: str, name: str, exp: int, sig: str, request: Request, dl: int = 0):
        if exp < time.time() or not hmac.compare_digest(sig, _sign(uid, name, exp)):
            raise HTTPException(403, "This link has expired. Open My videos again.")
        if "/" in name or "\\" in name or name.startswith("."):
            raise HTTPException(404)
        matches = list(video_dir(uid).rglob(name)) if video_dir(uid).exists() else []
        if not matches:
            raise HTTPException(404, "This video was deleted (videos are kept for a limited time).")
        if dl and not request.headers.get("range"):
            db.log(uid, "download")
        return FileResponse(matches[0], media_type="video/mp4",
                            filename=re.sub(r"^[0-9a-f]{8}_", "", name) if dl else None,
                            content_disposition_type="attachment" if dl else "inline",
                            headers={"Cross-Origin-Resource-Policy": "same-origin",
                                     "Cache-Control": "private, max-age=3600"})

    @api.get("/healthz")
    async def healthz():
        return PlainTextResponse("ok")
