"""
LeetCode math: pick a NeetCode 150 category or problem, read its math sheet, make the videos.

Step 1 (seconds): engine/leetcode.py reads your LeetCode parquet files and writes, per problem,
    a ready lesson (NNN_slug.lesson.json) and its math sheet (NNN_slug.md) into ~/StudyMate/leetcode.
Step 2 (minutes per problem): each lesson goes through the normal video engine, one after another;
    the videos appear in "My videos".
"""
import asyncio
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import flet as ft

import paths
from app import ai, job, session

ROOT = Path(__file__).resolve().parent.parent.parent
LEETCODE = ROOT / "engine" / "leetcode.py"
DEFAULT_DIR = Path.home() / "PycharmProjects" / "CodeSignalTicktok"
VOICES = {"kokoro": "Natural voice", "piper": "Fast voice", "none": "No voice (captions only)"}


def _problems():
    from neetcode150 import NEETCODE150
    from lc_notes import NOT_IN_DATASET, SUBSTITUTE
    return [(n, c, SUBSTITUTE.get(s, s)) for n, (c, s) in enumerate(NEETCODE150, 1) if s not in NOT_IN_DATASET]


def _name(slug):
    name = slug.replace("-", " ").title()
    for a, b in ((r"\bIi\b", "II"), (r"\bBst\b", "BST"), (r"\bLru\b", "LRU"), (r"^Powx N$", "Pow(x, n)"),
                 (r"\bOf\b", "of"), (r"\bA\b", "a"), (r"\bIn\b", "in"), (r"\bTo\b", "to"), (r"\bAnd\b", "and")):
        name = re.sub(a, b, name)
    return name


@ft.component
def LeetCodePage():
    _, redraw = ft.use_state(0.0)
    st = session.current()
    page, S, user = st["page"], st["settings"], st["user"]
    lc = st.setdefault("lc", {"train": S.get("lc_train") or str(DEFAULT_DIR / "LeetCode_train.parquet"),
                              "test": S.get("lc_test") or str(DEFAULT_DIR / "LeetCode_test.parquet"),
                              "category": "", "problem": "", "use_ai": False, "busy": False,
                              "message": "", "sheet": "", "made": []})
    job.listen(user, "leetcode", redraw)
    my_job = job.get(user)
    out = paths.HOME / "leetcode"
    problems = _problems()
    cats = list(dict.fromkeys(c for _, c, _ in problems))
    shown = [p for p in problems if not lc["category"] or p[1] == lc["category"]]
    chosen = [p for p in shown if not lc["problem"] or p[2] == lc["problem"]]

    def say(msg):
        lc["message"] = msg
        redraw(time.time())

    def sheet_for(n, slug):
        f = out / f"{n:03d}_{slug}.md"
        return f.read_text(encoding="utf-8") if f.exists() else ""

    def pick(key):
        async def on_change(e):
            lc[key] = (e.control.value or "").strip().strip('"').strip("'") if key in ("train", "test") \
                else e.control.value or ""
            if key == "category":
                lc["problem"] = ""
            lc["sheet"] = sheet_for(*[(n, s) for n, _, s in problems if s == lc["problem"]][0]) \
                if lc["problem"] else ""
            if key in ("train", "test"):
                await session.save("lc_" + key, lc[key])
            redraw(time.time())
        return on_change

    async def browse(e):
        files = await st["picker"].pick_files(allow_multiple=True, allowed_extensions=["parquet"],
                                              file_type=ft.FilePickerFileType.CUSTOM)
        for f in files or []:
            key = "test" if "test" in f.name.lower() else "train"
            lc[key] = f.path
            await session.save("lc_" + key, f.path)
        redraw(time.time())

    # ------------------------------------------------------------------ step 1: lessons + math sheets
    async def make_sheets():
        files = [p for p in (lc["train"], lc["test"]) if p.strip()]
        missing = [p for p in files if not Path(p).exists()]
        if not files or missing:
            say("Can't find: " + ", ".join(missing or ["the parquet files"]) + ". Check the paths above.")
            return False
        cmd = [_python(), str(LEETCODE), "--out", str(out)]
        for p in files:
            cmd += ["--parquet", p]
        if lc["problem"]:
            cmd += ["--only", lc["problem"]]
        elif lc["category"]:
            cmd += ["--category", lc["category"]]
        if lc["use_ai"] and S["ai"] != "off":
            cmd += ["--ai", ai.MODELS[0], "--ollama-host",
                    ai.LOCAL_OLLAMA if S["ai"] == "pc" else ai.clean_url(S["kaggle_url"])]
        lc["busy"] = True
        say("Reading the problems and working out the examples...")
        env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
        flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
        made, last = [], ""
        try:
            proc = await asyncio.create_subprocess_exec(*cmd, cwd=str(ROOT), env=env, stdout=asyncio.subprocess.PIPE,
                                                        stderr=asyncio.subprocess.STDOUT, **flags)
            while True:
                raw = await proc.stdout.readline()
                if not raw:
                    break
                line = raw.decode("utf-8", errors="replace").rstrip()
                last = line or last
                m = re.match(r"\[leetcode\] (\d{3}_[\w-]+): ", line)
                if m:
                    made.append(m.group(1))
                    say(f"Worked out {len(made)} of {len(chosen)}: {_name(m.group(1)[4:])}")
            code = await proc.wait()
        finally:
            lc["busy"] = False
        if code != 0:
            say(f"That didn't work: {last[-300:]}")
            return False
        lc["made"] = made
        if lc["problem"]:
            lc["sheet"] = sheet_for(*[(n, s) for n, _, s in problems if s == lc["problem"]][0])
        say(f"{len(made)} math sheet(s) ready in {out}" +
            (". Pick one problem to read its sheet here." if len(made) > 1 and not lc["problem"] else "."))
        return True

    async def sheets_click(e):
        await make_sheets()

    # ------------------------------------------------------------------ step 2: videos
    async def videos_click(e):
        if not await make_sheets():
            return
        lessons = [out / f"{m}.lesson.json" for m in lc["made"]]
        options = ["--tts", S["voice"], "--ai", "off", "--vision", "off"]
        for f in lessons:
            if f.exists():
                await job.run(user, str(f), options)
                if job.get(user)["stopping"]:
                    break

    async def save_voice(e):
        await session.save("voice", e.control.value or "kokoro")
        redraw(time.time())

    def open_folder(e):
        out.mkdir(parents=True, exist_ok=True)
        if os.name == "nt":
            os.startfile(str(out))
        else:
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(out)])

    # ------------------------------------------------------------------ the page
    n_chosen = len(chosen)
    return ft.Column(spacing=16, scroll=ft.ScrollMode.AUTO, controls=[
        ft.Text("LeetCode math", size=28, weight=ft.FontWeight.BOLD),
        ft.Text("NeetCode 150: each problem is solved with plain numbers (the condition, the example worked "
                "step by step, the check, how fast it is). No code.", color=ft.Colors.GREY_700),

        ft.Text("Your LeetCode files", size=18, weight=ft.FontWeight.BOLD),
        ft.Row(wrap=True, spacing=12, controls=[
            ft.TextField(label="LeetCode_train.parquet", value=lc["train"], width=520, on_change=pick("train")),
            ft.TextField(label="LeetCode_test.parquet", value=lc["test"], width=520, on_change=pick("test")),
            *([] if page.web else [ft.Button("Browse", icon=ft.Icons.FOLDER_OPEN, on_click=browse)]),
        ]),

        ft.Text("What to study", size=18, weight=ft.FontWeight.BOLD),
        ft.Row(wrap=True, spacing=12, controls=[
            ft.Dropdown(label="Category", value=lc["category"], width=300, on_select=pick("category"),
                        options=[ft.DropdownOption(key="", text="All of the NeetCode 150")] +
                                [ft.DropdownOption(key=c, text=c) for c in cats]),
            ft.Dropdown(label="Problem", value=lc["problem"], width=420, on_select=pick("problem"),
                        options=[ft.DropdownOption(key="", text=f"Every problem here ({len(shown)})")] +
                                [ft.DropdownOption(key=s, text=f"{n}. {_name(s)}") for n, _, s in shown]),
            ft.Dropdown(label="Voice", value=S["voice"], width=240,
                        on_select=save_voice,
                        options=[ft.DropdownOption(key=k, text=t) for k, t in VOICES.items()]),
        ]),
        ft.Checkbox(label=f"Let the AI write the worked steps for problems without a hand-written walkthrough "
                          f"(uses '{ai.CHOICES.get(S['ai'], 'No AI')}' from Make a lesson; kept only if it reaches "
                          "the right answer)", value=lc["use_ai"], disabled=S["ai"] == "off",
                    on_change=lambda e: (lc.__setitem__("use_ai", bool(e.control.value)), redraw(time.time()))),

        ft.Row(wrap=True, spacing=12, controls=[
            ft.Button("Math sheet only", icon=ft.Icons.FUNCTIONS, on_click=sheets_click,
                      disabled=lc["busy"] or my_job["running"]),
            ft.Button(f"Generate {n_chosen} video{'s' if n_chosen != 1 else ''}",
                      icon=ft.Icons.MOVIE_CREATION_OUTLINED, on_click=videos_click,
                      disabled=lc["busy"] or my_job["running"]),
            *([ft.Button("Stop", icon=ft.Icons.STOP_CIRCLE_OUTLINED, on_click=lambda e: job.stop(user),
                         disabled=my_job["stopping"], style=ft.ButtonStyle(color=ft.Colors.RED_700))]
              if my_job["running"] else []),
            *([] if page.web else [ft.TextButton("Open the folder", icon=ft.Icons.FOLDER, on_click=open_folder)]),
        ]),
        *([ft.Text(f"About 1 to 3 minutes per video; {n_chosen} videos is a long run. You can stop any time.",
                   color=ft.Colors.AMBER_900)] if n_chosen > 10 else []),
        *([ft.Text(lc["message"])] if lc["message"] else []),
        *([ft.Text(f"{my_job['pdf']}: {my_job['stage']}", weight=ft.FontWeight.BOLD),
           ft.ProgressBar(value=my_job["progress"], width=500)] if my_job["pdf"] else []),
        *([ft.Text(my_job["error"], color=ft.Colors.RED)] if my_job["error"] else []),
        *([ft.Text("Video ready. Open 'My videos' to watch it.", color=ft.Colors.GREEN,
                   weight=ft.FontWeight.BOLD)] if my_job["video"] and my_job["pdf"].endswith(".lesson.json")
          else []),

        *([ft.Container(padding=20, border_radius=12, bgcolor=ft.Colors.SURFACE_CONTAINER,
                        content=ft.Markdown(lc["sheet"], selectable=True,
                                            extension_set=ft.MarkdownExtensionSet.GITHUB_WEB))]
          if lc["sheet"] else []),
    ])


def _python():
    python = sys.executable
    if os.name == "nt" and Path(python).name.lower() == "pythonw.exe":
        python = str(Path(python).with_name("python.exe"))
    return python
