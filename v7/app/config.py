"""
Every server setting in one place. All of them come from environment variables (see .env.example),
so the same code runs on your PC for testing and on the Oracle server.
"""
import os
import secrets
from pathlib import Path


def _int(name, default):
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


def _list(name):
    return [x.strip().lower() for x in os.environ.get(name, "").split(",") if x.strip()]


# ---------------------------------------------------------------- where things live
DATA = Path(os.environ.get("STUDYMATE_HOME", Path.home() / "StudyMate-web"))   # uploads, videos, cache
PRIVATE = DATA / "private"                       # the database and the server secret (never served)
USERS = DATA / "users"                           # users/<account id>/Output/*.mp4

# ---------------------------------------------------------------- web server
HOST = os.environ.get("HOST", "0.0.0.0")
PORT = _int("PORT", 8550)
PUBLIC_URL = os.environ.get("PUBLIC_URL", f"http://localhost:{PORT}").rstrip("/")   # https://studymate.example.com

# ---------------------------------------------------------------- sign-in
# AUTH_MODE=google  real Google sign-in (needs GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET)
# AUTH_MODE=dev     a "Continue (test mode)" button, no Google. Only for testing on your own PC.
AUTH_MODE = os.environ.get("AUTH_MODE", "google" if os.environ.get("GOOGLE_CLIENT_ID") else "dev").lower()
GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.environ.get("GOOGLE_CLIENT_SECRET", "")
ADMIN_EMAILS = _list("ADMIN_EMAILS")             # these Google accounts see the Stats page
STAY_SIGNED_IN_DAYS = _int("STAY_SIGNED_IN_DAYS", 30)

# ---------------------------------------------------------------- fair use (the free server has 2 cores)
MAX_JOBS = _int("MAX_JOBS", 2)                   # lessons made at the same time; everyone else waits in line
MAX_QUEUE = _int("MAX_QUEUE", 30)                # line longer than this: "busy, try again later"
DAILY_LIMIT = _int("DAILY_LIMIT", 5)             # lessons per account per 24 hours (admins: no limit)
MAX_FILES = _int("MAX_FILES", 3)                 # PDFs per Generate
MAX_PAGES = _int("MAX_PAGES", 20)                # pages per lesson
MAX_UPLOAD_MB = _int("MAX_UPLOAD_MB", 50)        # size of one PDF
JOB_TIMEOUT_MIN = _int("JOB_TIMEOUT_MIN", 60)    # a lesson that runs longer is stopped
# each lesson gets one core's worth of helpers, so MAX_JOBS lessons share the server fairly
ENGINE_ARGS = os.environ.get("ENGINE_ARGS", "--workers 1 --tts-workers 1 --render-workers 1").split()

# ---------------------------------------------------------------- clean-up
KEEP_VIDEOS_DAYS = _int("KEEP_VIDEOS_DAYS", 7)   # videos are deleted after this (people download them)
KEEP_UPLOADS_HOURS = _int("KEEP_UPLOADS_HOURS", 24)
KEEP_CACHE_DAYS = _int("KEEP_CACHE_DAYS", 14)
CLEAN_EVERY_MIN = _int("CLEAN_EVERY_MIN", 60)


def secret():
    """One random secret per server, kept in private/secret. Signs video links and scrambles account ids."""
    path = PRIVATE / "secret"
    if not path.exists():
        PRIVATE.mkdir(parents=True, exist_ok=True)
        path.write_text(secrets.token_hex(32))
        try:
            path.chmod(0o600)
        except OSError:
            pass
    return path.read_text().strip()
