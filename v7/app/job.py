"""
Runs the StudyMate engine (engine/run.py) in the background, fairly, for everyone on the server.

    - at most MAX_JOBS lessons are made at the same time (the free Oracle server has 2 cores);
      everyone else waits in line and sees their place ("You're #3 in line")
    - one lesson at a time per account, DAILY_LIMIT lessons per account per day (admins: no limit)
    - a line longer than MAX_QUEUE: "busy, try again later"
    - a lesson running longer than JOB_TIMEOUT_MIN is stopped
    - Stop works while waiting in line and while running

Each account's videos: <data>/users/<account id>/Output
"""
import asyncio
import contextvars
import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

from app import config, db

ROOT = Path(__file__).resolve().parent.parent    # the v7 folder
ENGINE = Path(os.environ.get("STUDYMATE_ENGINE", ROOT / "engine" / "run.py"))

SLOTS = None                                     # asyncio.Semaphore(MAX_JOBS), made on first use
LINE = []                                        # account ids waiting for a slot, first in line first
JOBS = {}                                        # account id -> that account's job
LISTENERS = {}                                   # account id -> {page name: redraw function}
WATCHERS = {}                                    # pages that show the line length -> redraw


def _slots():
    global SLOTS
    if SLOTS is None:
        SLOTS = asyncio.Semaphore(max(1, config.MAX_JOBS))
    return SLOTS


def output_dir(uid):
    return config.USERS / uid / "Output"


def get(uid):
    if uid not in JOBS:
        JOBS[uid] = {"running": False, "waiting": False, "pdf": "", "stage": "", "progress": 0.0, "lines": [],
                     "error": "", "notes": [], "video": "", "started": 0.0, "proc": None, "stopping": False}
    return JOBS[uid]


def listen(uid, name, redraw):
    """A page asks to be redrawn whenever this account's job changes. The page's session is remembered
    with it: a redraw must run in its own tab's session, not in whichever tab's lesson just moved on."""
    LISTENERS.setdefault(uid, {})[name] = (redraw, contextvars.copy_context())


def forget(redraws):
    """A tab closed: stop redrawing its pages."""
    for pages in LISTENERS.values():
        for name, (fn, _) in list(pages.items()):
            if fn in redraws:
                pages.pop(name, None)


def _changed(uid):
    for redraw, ctx in list(LISTENERS.get(uid, {}).values()):
        try:
            ctx.copy().run(redraw, time.time())
        except Exception:
            pass                                 # that page was closed


def _line_moved():
    for uid in list(LINE) + [u for u, j in JOBS.items() if j["running"]]:
        j = JOBS.get(uid)
        if j and j["waiting"]:
            j["stage"] = f"Waiting in line: you're #{place(uid)} ({ahead_minutes(uid)})"
        _changed(uid)


def place(uid):
    return LINE.index(uid) + 1 if uid in LINE else 0


def ahead_minutes(uid):
    """A rough wait: people ahead of you x the average lesson time, shared by the slots."""
    ahead = place(uid) - 1 + busy()
    if ahead < config.MAX_JOBS:
        return "starting soon"
    minutes = round(ahead / config.MAX_JOBS * AVERAGE_MINUTES[0])
    return f"about {max(1, minutes)} min"


AVERAGE_MINUTES = [8.0]                          # updated after each finished lesson


def busy():
    return sum(1 for j in JOBS.values() if j["running"] and not j["waiting"])


def status():
    """For the Stats page and the Make page: lessons being made now and people waiting."""
    return {"making": busy(), "waiting": len(LINE), "slots": config.MAX_JOBS}


def videos(uid):
    """This account's lesson videos, newest first."""
    out = output_dir(uid)
    if not out.exists():
        return []
    return sorted(out.rglob("*_StudyMate.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)


# ---------------------------------------------------------------- limits, checked before a lesson is queued
def page_count(pdf):
    try:
        import pypdfium2
        doc = pypdfium2.PdfDocument(str(pdf))
        try:
            return len(doc)
        finally:
            doc.close()
    except Exception:
        return 0


def chosen_pages(spec, total):
    """How many pages "13-16, 20" picks (None or "" = all of them)."""
    if not spec or not spec.strip():
        return total
    count = 0
    for part in re.split(r"[,\s]+", spec.strip()):
        m = re.fullmatch(r"(\d+)-(\d+)", part)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            count += max(0, min(b, total or b) - a + 1)
        elif part.isdigit():
            count += 1
    return count


def check(uid, admin, pdfs, pages_spec):
    """Why this lesson can't be made right now, or "" if it can."""
    if not admin:
        left = config.DAILY_LIMIT - db.started_today(uid)
        if left <= 0:
            db.log(uid, "limit", why="daily")
            return (f"You've made {config.DAILY_LIMIT} lessons in the last 24 hours, the most for one account. "
                    "Please come back tomorrow.")
        if len(pdfs) > left:
            return f"You can make {left} more lesson(s) today. Pick {left} PDF(s) or fewer."
    if len(pdfs) > config.MAX_FILES:
        return f"Pick at most {config.MAX_FILES} PDFs at a time."
    if len(LINE) >= config.MAX_QUEUE:
        db.log(uid, "busy")
        return "StudyMate is very busy right now. Please try again in a little while."
    return ""


def pages_for(pdf, spec, admin):
    """The --pages value to use, and a note if the lesson had to be shortened to MAX_PAGES."""
    total = page_count(pdf)
    wanted = chosen_pages(spec, total)
    if admin or not total or wanted <= config.MAX_PAGES:
        return (spec.strip() if spec and spec.strip() else None), ""
    if spec and spec.strip():                    # their own range is too long: keep its start
        m = re.match(r"\s*(\d+)", spec)
        first = int(m.group(1)) if m else 1
    else:
        first = 1
    last = min(total, first + config.MAX_PAGES - 1)
    return f"{first}-{last}", (f"Lessons are limited to {config.MAX_PAGES} pages, so this one covers pages "
                               f"{first}-{last}. Make another lesson for the next pages.")


# ---------------------------------------------------------------- making a lesson
def _read_progress(job, line):
    """Turn the engine's log lines into a stage name, a progress bar value and plain notes."""
    m = re.search(r"\[pages\] (\d+)/(\d+)", line)
    if m:
        job["stage"] = f"Teaching item {m.group(1)} of {m.group(2)}"
        job["progress"] = 0.5 * int(m.group(1)) / max(1, int(m.group(2)))
    m = re.search(r"\[render\] (\d+)/(\d+) scenes", line)
    if m:
        job["stage"] = f"Drawing scene {m.group(1)} of {m.group(2)}"
        job["progress"] = 0.5 + 0.5 * int(m.group(1)) / max(1, int(m.group(2)))
    if "[ai] model loaded" in line:
        job["stage"] = "AI ready"
    note = None
    if "[ai] off (" in line:
        note = ("The AI couldn't be reached, so this lesson was made in simple mode. Check your Kaggle "
                "notebook still says READY and that you pasted its newest address.")
    elif "picture model" in line and "not pulled" in line:
        note = "Pictures were read from their text only (the picture model isn't downloaded)."
    if note and note not in job["notes"]:
        job["notes"].append(note)


def _kill(proc):
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


async def run(uid, pdf, options, note=""):
    """Make one lesson video from one PDF. options = extra engine arguments (pages, AI, voice...)."""
    job = get(uid)
    if job["running"]:
        return
    name = re.sub(r"^[0-9a-f]{8}_", "", Path(pdf).name)
    job.update(running=True, waiting=True, pdf=name, file=Path(pdf).name, progress=0.0, lines=[], error="",
               notes=[note] if note else [], video="", started=time.time(), proc=None, waiter=None,
               stopping=False)
    LINE.append(uid)
    job["stage"] = f"Waiting in line: you're #{place(uid)} ({ahead_minutes(uid)})"
    _line_moved()
    out = output_dir(uid)
    out.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, str(ENGINE), str(pdf), "--out", str(out), *config.ENGINE_ARGS, *options]
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    began = 0.0
    try:
        waiter = asyncio.ensure_future(_slots().acquire())
        job["waiter"] = waiter
        try:
            await waiter                         # wait for a free slot (Stop cancels this)
        except asyncio.CancelledError:
            job["stage"], job["progress"] = "Stopped", 0.0
            job["notes"].append("You left the line. Nothing was made.")
            db.log(uid, "stop", where="line")
            return
        job["waiter"] = None
        try:
            if uid in LINE:
                LINE.remove(uid)
            job["waiting"] = False
            _line_moved()
            if job["stopping"]:                  # Stop pressed just as the slot came free
                job["stage"], job["progress"] = "Stopped", 0.0
                db.log(uid, "stop", where="line")
                return
            began = time.time()
            db.log(uid, "start", pages=options[options.index("--pages") + 1] if "--pages" in options else "all",
                   ai=options[options.index("--ai") + 1] if "--ai" in options else "")
            job["stage"] = "Starting"
            _changed(uid)
            proc = await asyncio.create_subprocess_exec(*cmd, cwd=str(ROOT), env=env,
                                                        stdout=asyncio.subprocess.PIPE,
                                                        stderr=asyncio.subprocess.STDOUT,
                                                        start_new_session=os.name != "nt")
            job["proc"] = proc

            async def read():
                while True:
                    raw = await proc.stdout.readline()
                    if not raw:
                        break
                    line = raw.decode("utf-8", errors="replace").rstrip()
                    if line:
                        job["lines"] = (job["lines"] + [line])[-200:]
                        _read_progress(job, line)
                        _changed(uid)

            timed_out = False
            try:
                await asyncio.wait_for(read(), timeout=config.JOB_TIMEOUT_MIN * 60)
            except asyncio.TimeoutError:
                timed_out = True
                _kill(proc)
            code = await proc.wait()
        finally:
            _slots().release()
        minutes = round((time.time() - began) / 60, 1)
        if timed_out:
            job["error"] = (f"This lesson took longer than {config.JOB_TIMEOUT_MIN} minutes and was stopped. "
                            "Try fewer pages.")
            db.log(uid, "fail", why="timeout", minutes=minutes)
        elif job["stopping"]:
            job["stage"], job["progress"] = "Stopped", 0.0
            job["notes"].append("You stopped this lesson. Your earlier videos are untouched.")
            db.log(uid, "stop", where="running", minutes=minutes)
        elif code != 0:
            job["error"] = f"Something went wrong (exit code {code}). Turn on 'Show details' to see why."
            db.log(uid, "fail", why=f"exit {code}", minutes=minutes)
        else:
            new = [v for v in videos(uid) if v.stat().st_mtime >= job["started"] - 5]
            job["video"] = str(new[0]) if new else ""
            job["stage"], job["progress"] = ("Done" if new else "Done (no video was made)"), 1.0
            db.log(uid, "done" if new else "fail", minutes=minutes, **({} if new else {"why": "no video"}))
            if new:
                AVERAGE_MINUTES[0] = round(0.8 * AVERAGE_MINUTES[0] + 0.2 * max(1.0, minutes), 1)
    except Exception as ex:
        job["error"] = f"Could not start the engine: {type(ex).__name__}: {ex}"
        db.log(uid, "fail", why=type(ex).__name__)
    finally:
        if uid in LINE:
            LINE.remove(uid)
        job.update(running=False, waiting=False, proc=None, waiter=None)
        _line_moved()
        _changed(uid)


def stop(uid):
    """Stop this account's lesson now: leave the line, or end the engine with its Chromium and ffmpeg."""
    job = get(uid)
    if not job["running"]:
        return
    job["stopping"] = True
    job["stage"] = "Stopping..."
    _changed(uid)
    waiter = job.get("waiter")
    if waiter is not None and not waiter.done():
        waiter.cancel()                          # still in line: just leave it
        return
    proc = job.get("proc")
    if proc is not None and proc.returncode is None:
        _kill(proc)
