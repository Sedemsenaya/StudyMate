"""
Runs the StudyMate engine (engine/run.py) in the background and keeps its progress for the pages.

Each user has their own job and their own videos folder:
    desktop app   ~/StudyMate/Output
    web app       ~/StudyMate/users/<browser id>/Output     (so people never see each other's lessons)
The server makes one lesson at a time; anyone else waits in line.
"""
import asyncio
import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

import paths                                   # engine/paths.py: every folder in one place

ROOT = Path(__file__).resolve().parent.parent  # the v6 folder
ENGINE = ROOT / "engine" / "run.py"
LINE_UP = asyncio.Lock()                       # one engine at a time on this computer

JOBS = {}                                      # user id -> that user's job
LISTENERS = {}                                 # user id -> {page name: redraw function}


def output_dir(user):
    return paths.OUTPUT if user == "me" else paths.HOME / "users" / user / "Output"


def get(user):
    if user not in JOBS:
        JOBS[user] = {"running": False, "pdf": "", "stage": "", "progress": 0.0, "lines": [],
                      "error": "", "notes": [], "video": "", "started": 0.0, "proc": None, "stopping": False}
    return JOBS[user]


def listen(user, name, redraw):
    """A page asks to be redrawn whenever this user's job changes."""
    LISTENERS.setdefault(user, {})[name] = redraw


def _changed(user):
    for redraw in list(LISTENERS.get(user, {}).values()):
        try:
            redraw(time.time())
        except Exception:
            pass                               # that page was closed


def videos(user):
    """This user's lesson videos, newest first."""
    out = output_dir(user)
    if not out.exists():
        return []
    return sorted(out.rglob("*_StudyMate.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)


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
        if "is not pulled" in line:
            note = "The AI model isn't downloaded. Run:  ollama pull qwen3:8b   (made in simple mode this time)."
        else:
            note = ("The AI couldn't be reached, so this lesson was made in simple mode. Check Ollama is "
                    "running, or that your Kaggle notebook still says READY.")
    elif "picture model" in line and "not pulled" in line:
        note = "Pictures were read from their text only (the picture model isn't downloaded)."
    if note and note not in job["notes"]:
        job["notes"].append(note)


async def run(user, pdf, options):
    """Make one lesson video from one PDF. options = extra engine arguments (pages, AI, voice...)."""
    job = get(user)
    if job["running"]:
        return
    job.update(running=True, pdf=re.sub(r"^[0-9a-f]{8}_", "", Path(pdf).name), stage="Waiting for another lesson to finish",
               progress=0.0, lines=[], error="", notes=[], video="", started=time.time(), proc=None, stopping=False)
    _changed(user)
    python = sys.executable
    if os.name == "nt" and Path(python).name.lower() == "pythonw.exe":
        # the installed app runs windowless (pythonw); run the engine with python.exe in a hidden console
        # so its ffmpeg and Chromium don't flash black windows
        python = str(Path(python).with_name("python.exe"))
    cmd = [python, str(ENGINE), str(pdf), "--out", str(output_dir(user)), *options]
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    try:
        async with LINE_UP:
            if job["stopping"]:                # stopped while waiting in line
                job["stage"], job["progress"] = "Stopped", 0.0
                return
            job["stage"] = "Starting"
            _changed(user)
            # its own process group, so Stop can end the engine together with its Chromium and ffmpeg
            group = ({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW}
                     if os.name == "nt"
                     else {"start_new_session": True})
            proc = await asyncio.create_subprocess_exec(*cmd, cwd=str(ROOT), env=env,
                                                        stdout=asyncio.subprocess.PIPE,
                                                        stderr=asyncio.subprocess.STDOUT, **group)
            job["proc"] = proc
            while True:
                raw = await proc.stdout.readline()
                if not raw:
                    break
                line = raw.decode("utf-8", errors="replace").rstrip()
                if line:
                    job["lines"] = (job["lines"] + [line])[-200:]
                    _read_progress(job, line)
                    _changed(user)
            code = await proc.wait()
        if job["stopping"]:
            job["stage"], job["progress"] = "Stopped", 0.0
            job["notes"].append("You stopped this lesson. Nothing was saved for it; your earlier videos are untouched.")
        elif code != 0:
            job["error"] = f"Something went wrong (exit code {code}). Turn on 'Show details' to see why."
        else:
            new = [v for v in videos(user) if v.stat().st_mtime >= job["started"] - 5]
            job["video"] = str(new[0]) if new else ""
            job["stage"], job["progress"] = ("Done" if new else "Done (no video was made)"), 1.0
    except Exception as ex:
        job["error"] = f"Could not start the engine: {type(ex).__name__}: {ex}"
    finally:
        job["running"], job["proc"] = False, None
        _changed(user)


def stop(user):
    """Stop this user's lesson now: the engine and everything it started (Chromium, ffmpeg)."""
    job = get(user)
    if not job["running"]:
        return
    job["stopping"] = True
    job["stage"] = "Stopping..."
    _changed(user)
    proc = job.get("proc")
    if proc is None or proc.returncode is not None:
        return                                 # still waiting in line: run() sees "stopping" and exits
    try:
        if os.name == "nt":                    # /T = the whole tree, /F = now
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass
