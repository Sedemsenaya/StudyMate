"""
Make a lesson: pick PDFs, choose where the AI runs, press Generate.

Desktop: the picked files have a real path, so they are copied into ~/StudyMate/uploads.
Web: the browser sends the files to the server first (upload), then they are ready.
"""
import shutil
import time
import uuid
from pathlib import Path

import flet as ft

import paths
from app import ai, job, session

VOICES = {"kokoro": "Natural voice", "piper": "Fast voice", "none": "No voice (captions only)"}
STYLES = {"pages": "Every page, in order", "lesson": "Short lesson"}


@ft.component
def LessonPage():
    _, redraw = ft.use_state(0.0)
    message, set_message = ft.use_state("")
    st = session.current()
    page, S, user = st["page"], st["settings"], st["user"]
    picked, ready = st["picked"], st["ready"]
    job.listen(user, "make", redraw)
    my_job = job.get(user)

    # ------------------------------------------------------------------ picking and uploading files
    def got_files(files):
        picked[:] = files or []
        ready.clear()
        for f in picked:                          # desktop: copy straight into the uploads folder
            if getattr(f, "path", None):
                dest = paths.UPLOADS / Path(f.path).name
                if Path(f.path).resolve() != dest.resolve():
                    shutil.copy2(f.path, dest)
                ready.append(str(dest))
        if picked and not ready:                  # web: send them to the server
            page.run_task(upload)
        set_message(f"{len(picked)} file(s) selected" if picked else "No files selected")
        redraw(time.time())

    async def upload():
        names = {f.name: f"{uuid.uuid4().hex[:8]}_{f.name}" for f in picked}
        st["names"] = names
        set_message("Uploading...")
        await st["picker"].upload(files=[
            ft.FilePickerUploadFile(id=f.id, name=f.name, upload_url=page.get_upload_url(names[f.name], 600))
            for f in picked])

    def upload_progress(e):
        if e.error:
            set_message(f"Upload of {e.file_name} failed: {e.error}")
        elif e.progress is not None and e.progress >= 1.0:
            saved = str(paths.UPLOADS / st["names"].get(e.file_name, e.file_name))
            if saved not in ready:
                ready.append(saved)
            set_message(f"Uploaded {len(ready)} of {len(picked)}")

    st["on_result"] = lambda e: got_files(e.files)
    st["on_upload"] = upload_progress

    async def browse_desktop(e):
        files = await st["picker"].pick_files(allow_multiple=True, allowed_extensions=["pdf"],
                                              file_type=ft.FilePickerFileType.CUSTOM)
        if files:
            got_files(files)

    if page.web:                                  # browsers only open the dialog inside the click itself
        browse = ft.Button("Browse PDFs", icon=ft.Icons.FOLDER_OPEN, action=ft.PickFiles(
            st["picker"], allow_multiple=True, allowed_extensions=["pdf"], file_type=ft.FilePickerFileType.CUSTOM))
    else:
        browse = ft.Button("Browse PDFs", icon=ft.Icons.FOLDER_OPEN, on_click=browse_desktop)

    # ------------------------------------------------------------------ settings
    def remember(key):
        async def on_change(e):
            await session.save(key, e.control.value or "")
            redraw(time.time())
        return on_change

    async def test_connection(e):
        st["test"] = (None, "Testing...")
        redraw(time.time())
        st["test"] = await ai.test(S["ai"], S["kaggle_url"])
        redraw(time.time())

    def toggle_details(e):
        st["details"] = bool(e.control.value)
        redraw(time.time())

    # ------------------------------------------------------------------ generate
    async def generate(e):
        if S["ai"] == "kaggle" and not ai.clean_url(S["kaggle_url"]):
            set_message("Paste the address from your Kaggle notebook first.")
            return
        options = ["--mode", S["style"], "--tts", S["voice"], *ai.engine_args(S["ai"], S["kaggle_url"])]
        if S["pages"].strip():
            options += ["--pages", S["pages"].strip()]
        for pdf in list(ready):                   # one lesson after another
            await job.run(user, pdf, options)
            if job.get(user)["stopping"]:         # Stop also cancels the PDFs still waiting
                break

    def stop(e):
        job.stop(user)

    # ------------------------------------------------------------------ the page
    ok, test_msg = st["test"] or (None, "")
    return ft.Column(spacing=16, scroll=ft.ScrollMode.AUTO, controls=[
        ft.Text("Make a lesson", size=28, weight=ft.FontWeight.BOLD),

        ft.Container(padding=24, border_radius=15, bgcolor=ft.Colors.SURFACE_CONTAINER, content=ft.Column(
            horizontal_alignment=ft.CrossAxisAlignment.CENTER, controls=[
                ft.Icon(ft.Icons.CLOUD_UPLOAD_OUTLINED, size=46),
                ft.Text("Select your PDF files", size=18, weight=ft.FontWeight.BOLD),
                browse])),
        *[ft.Row([ft.Icon(ft.Icons.PICTURE_AS_PDF), ft.Text(f.name, expand=True),
                  ft.Text(f"{(f.size or 0) / 1024:.0f} KB")]) for f in picked],
        ft.Text(message),

        ft.Text("Settings", size=18, weight=ft.FontWeight.BOLD),
        ft.Row(wrap=True, spacing=12, controls=[
            ft.Dropdown(label="Where the AI runs", value=S["ai"], width=380, on_select=remember("ai"),
                        options=[ft.DropdownOption(key=k, text=t) for k, t in ai.CHOICES.items()]),
            ft.TextField(label="Which pages", hint_text="All pages", helper="e.g. 13-16 or 5, 9",
                         value=S["pages"], width=200, on_change=remember("pages")),
            ft.Dropdown(label="Voice", value=S["voice"], width=240, on_select=remember("voice"),
                        options=[ft.DropdownOption(key=k, text=t) for k, t in VOICES.items()]),
            ft.Dropdown(label="Lesson style", value=S["style"], width=240, on_select=remember("style"),
                        options=[ft.DropdownOption(key=k, text=t) for k, t in STYLES.items()]),
        ]),
        *(_pc_help() if S["ai"] == "pc" else []),
        *(_kaggle_help(S, remember("kaggle_url")) if S["ai"] == "kaggle" else []),
        *([ft.Button("Test connection", icon=ft.Icons.WIFI_TETHERING, on_click=test_connection)]
          if S["ai"] != "off" else []),
        *([ft.Text(test_msg, color=ft.Colors.GREEN_700 if ok else ft.Colors.GREY_700 if ok is None
                   else ft.Colors.RED_700)] if test_msg and S["ai"] != "off" else []),

        ft.Row(spacing=12, controls=[
            ft.Button("Generate lesson video", icon=ft.Icons.MOVIE_CREATION_OUTLINED, on_click=generate,
                      disabled=not ready or my_job["running"]),
            *([ft.Button("Stop", icon=ft.Icons.STOP_CIRCLE_OUTLINED, on_click=stop,
                         disabled=my_job["stopping"],
                         style=ft.ButtonStyle(color=ft.Colors.RED_700))] if my_job["running"] else []),
        ]),

        *([ft.Text(f"{my_job['pdf']}: {my_job['stage']}", weight=ft.FontWeight.BOLD),
           ft.ProgressBar(value=my_job["progress"], width=500)] if my_job["pdf"] else []),
        *[ft.Text(n, color=ft.Colors.AMBER_900) for n in my_job["notes"]],
        *([ft.Text(my_job["error"], color=ft.Colors.RED)] if my_job["error"] else []),
        *([ft.Text("Your lesson is ready. Open 'My videos' to watch it.", color=ft.Colors.GREEN,
                   weight=ft.FontWeight.BOLD)] if my_job["video"] else []),
        *([ft.Switch(label="Show details", value=st["details"], on_change=toggle_details)]
          if my_job["lines"] else []),
        *([ft.Container(padding=10, border_radius=8, bgcolor=ft.Colors.BLACK, height=260, content=ft.Column(
            scroll=ft.ScrollMode.AUTO, auto_scroll=True,
            controls=[ft.Text(l, size=11, color=ft.Colors.GREEN_200, selectable=True)
                      for l in my_job["lines"][-80:]]))] if st["details"] and my_job["lines"] else []),
    ])


def _pc_help():
    return [ft.Text("Uses this computer's graphics card (or its processor). Install Ollama from ollama.com, "
                    "then run once:  ollama pull qwen3:8b   and   ollama pull qwen2.5vl:7b",
                    size=12, color=ft.Colors.GREY_700, selectable=True)]


def _kaggle_help(S, on_url):
    def link(text, url):
        return ft.Text(spans=[ft.TextSpan(text, url=url, style=ft.TextStyle(
            color=ft.Colors.BLUE, decoration=ft.TextDecoration.UNDERLINE))])

    return [
        ft.Container(padding=14, border_radius=10, bgcolor=ft.Colors.BLUE_50, content=ft.Column(spacing=6, controls=[
            ft.Text("Use your free Kaggle GPU (about 30 hours a week)", weight=ft.FontWeight.BOLD),
            ft.Row(wrap=True, controls=[ft.Text("1. Sign in to Kaggle and verify your phone number once."),
                                        link("Open Kaggle", "https://www.kaggle.com/account/login")]),
            ft.Row(wrap=True, controls=[ft.Text("2. Open the StudyMate notebook and click Copy & Edit."),
                                        link("Open the notebook", ai.KAGGLE_NOTEBOOK)]),
            ft.Text("3. Right panel: Accelerator > GPU T4 x2, Internet > On."),
            ft.Text("4. Click Run All. After about 5 minutes it prints READY and an address."),
            ft.Text("5. Paste the address below and press Test connection."),
            ft.Text("6. When you finish, click Stop session to save your GPU hours.", color=ft.Colors.GREY_700),
        ])),
        ft.TextField(label="Address from the Kaggle notebook", value=S["kaggle_url"], width=460,
                     hint_text="https://something.trycloudflare.com", on_change=on_url),
    ]
