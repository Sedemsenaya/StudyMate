"""
Keeps the server's disk from filling up. Runs every CLEAN_EVERY_MIN minutes:

    videos older than KEEP_VIDEOS_DAYS     deleted (the app tells people to download them)
    uploaded PDFs older than KEEP_UPLOADS_HOURS
    cache files older than KEEP_CACHE_DAYS
    expired "stay signed in" keys
"""
import asyncio
import shutil
import time

from app import config, db, job


def _old(path, seconds):
    try:
        return time.time() - path.stat().st_mtime > seconds
    except OSError:
        return False


def _busy_files():
    return {j.get("file") for j in job.JOBS.values() if j["running"]}


def clean_once():
    removed = {"videos": 0, "uploads": 0, "cache": 0}
    if config.USERS.exists():
        for f in config.USERS.glob("*/Output/**/*"):
            if f.is_file() and _old(f, config.KEEP_VIDEOS_DAYS * 86400):
                f.unlink(missing_ok=True)
                removed["videos"] += f.suffix == ".mp4"
        for d in sorted(config.USERS.glob("*/Output/**/"), key=lambda p: len(p.parts), reverse=True):
            if d.is_dir() and not any(d.iterdir()) and d.name != "Output":
                d.rmdir()
    uploads = config.DATA / "uploads"
    if uploads.exists():
        busy = _busy_files()
        for f in uploads.iterdir():
            if f.is_file() and f.name not in busy and _old(f, config.KEEP_UPLOADS_HOURS * 3600):
                f.unlink(missing_ok=True)
                removed["uploads"] += 1
    cache = config.DATA / "cache"
    if cache.exists():
        for f in cache.rglob("*"):
            if f.is_file() and _old(f, config.KEEP_CACHE_DAYS * 86400):
                f.unlink(missing_ok=True)
                removed["cache"] += 1
    db.expire_sessions()
    return removed


def disk():
    """Free and total disk space where the data lives, in GB."""
    config.DATA.mkdir(parents=True, exist_ok=True)
    u = shutil.disk_usage(config.DATA)
    return round(u.free / 1e9, 1), round(u.total / 1e9, 1)


async def forever():
    while True:
        try:
            removed = await asyncio.to_thread(clean_once)
            if any(removed.values()):
                print(f"[cleanup] removed {removed}", flush=True)
        except Exception as ex:
            print(f"[cleanup] failed: {ex}", flush=True)
        await asyncio.sleep(max(5, config.CLEAN_EVERY_MIN) * 60)
