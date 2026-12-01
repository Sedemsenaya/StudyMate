"""
Make a lesson: pick PDFs, choose where the AI runs, press Generate.

The browser sends the files to the server first (upload), then they are ready. Generate checks the
fair-use limits (job.check), then each PDF waits in the server's line for a free slot.
"""
import asyncio
import time
import uuid

import flet as ft

from app import ai, config, job, session

VOICES = {"kokoro": "Natural voice", "piper": "Fast voice", "none": "No voice (captions only)"}
STYLES = {"pages": "Every page, in order", "lesson": "Short lesson"}


@ft.component
def LessonPage():
    _, redraw = ft.use_state(0.0)
    message, set_message = ft.use_state("")
    st = session.current()
    page, S, user = st["page"], st["settings"], st["uid"]
    picked, ready = st["picked"], st["ready"]
    job.listen(user, "make", redraw)
    st.setdefault("redraws", set()).add(redraw)
    my_job = job.get(user)
    line = job.status()

    # ------------------------------------------------------------------ picking and uploading files
    def got_files(files):
        files = files or []
        too_big = [f.name for f in files if (f.size or 0) > config.MAX_UPLOAD_MB * 1024 * 1024]
        picked[:] = [f for f in files if f.name not in too_big][:config.MAX_FILES]
        ready.clear()
        if picked:                                # send them to the server
            page.run_task(upload)
        notes = []
        if too_big:
            notes.append(f"Skipped (bigger than {config.MAX_UPLOAD_MB} MB): {', '.join(too_big)}.")
        if len(files) - len(too_big) > config.MAX_FILES:
            notes.append(f"Only the first {config.MAX_FILES} PDFs were kept.")
        set_message(" ".join([f"{len(picked)} file(s) selected" if picked else "No files selected", *notes]))
        redraw(time.time())

    async def upload():
        names = {f.name: f"{uuid.uuid4().hex[:8]}_{f.name}" for f in picked}
        st["names"] = names
        set_message("Uploading...")
        await st["picker"].upload(files=[
            ft.FilePickerUploadFile(id=f.id, name=f.name, upload_url=page.get_upload_url(names[f.name], 900))
            for f in picked])

    def upload_progress(e):
        if e.error:
            set_message(f"Upload of {e.file_name} failed: {e.error}")
        elif e.progress is not None and e.progress >= 1.0:
            saved = str(config.DATA / "uploads" / st["names"].get(e.file_name, e.file_name))
            if saved not in ready:
                ready.append(saved)
            set_message(f"Uploaded {len(ready)} of {len(picked)}")

    st["on_result"] = lambda e: got_files(e.files)
    st["on_upload"] = upload_progress

    # browsers only open the file dialog inside the click itself
    browse = ft.Button("Browse PDFs", icon=ft.Icons.FOLDER_OPEN, action=ft.PickFiles(
        st["picker"], allow_multiple=True, allowed_extensions=["pdf"], file_type=ft.FilePickerFileType.CUSTOM))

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
        if S["ai"] == "kaggle" and not await asyncio.to_thread(ai.is_public, ai.clean_url(S["kaggle_url"])):
            set_message("That doesn't look like the notebook's address (https://....trycloudflare.com).")
            return
        problem = job.check(user, st["admin"], ready, S["pages"])
        if problem:
            set_message(problem)
            return
        set_message("")
        base = ["--mode", S["style"], "--tts", S["voice"], *ai.engine_args(S["ai"], S["kaggle_url"])]
        for pdf in list(ready):                   # one lesson after another, each waits in line
            pages, note = job.pages_for(pdf, S["pages"], st["admin"])
            await job.run(user, pdf, base + (["--pages", pages] if pages else []), note)
            if job.get(user)["stopping"]:         # Stop also cancels the PDFs still waiting
                break

    def stop(e):
        job.stop(user)

    # ------------------------------------------------------------------ the page
    ok, test_msg = st["test"] or (None, "")
    return ft.Column(spacing=16, scroll=ft.ScrollMode.AUTO, controls=[
        ft.Text("Make a lesson", key="title", size=28, weight=ft.FontWeight.BOLD),

        ft.Container(key="picker", padding=24, border_radius=15, bgcolor=ft.Colors.SURFACE_CONTAINER, content=ft.Column(
            horizontal_alignment=ft.CrossAxisAlignment.CENTER, controls=[
                ft.Icon(ft.Icons.CLOUD_UPLOAD_OUTLINED, size=46),
                ft.Text("Select your PDF files", size=18, weight=ft.FontWeight.BOLD),
                browse])),
        *[ft.Row(key=f"file-{i}", controls=[ft.Icon(ft.Icons.PICTURE_AS_PDF), ft.Text(f.name, expand=True),
                  ft.Text(f"{(f.size or 0) / 1024:.0f} KB")]) for i, f in enumerate(picked)],
        ft.Text(message, key="message"),

        ft.Text("Settings", key="settings-title", size=18, weight=ft.FontWeight.BOLD),
        ft.Row(key="settings", wrap=True, spacing=12, controls=[
            ft.Dropdown(label="Where the AI runs", value=S["ai"], width=380, on_select=remember("ai"),
                        options=[ft.DropdownOption(key=k, text=t) for k, t in ai.CHOICES.items()]),
            ft.TextField(label="Which pages", hint_text="All pages", helper=f"e.g. 13-16 (up to {config.MAX_PAGES})",
                         value=S["pages"], width=200, on_change=remember("pages")),
            ft.Dropdown(label="Voice", value=S["voice"], width=240, on_select=remember("voice"),
                        options=[ft.DropdownOption(key=k, text=t) for k, t in VOICES.items()]),
            ft.Dropdown(label="Lesson style", value=S["style"], width=240, on_select=remember("style"),
                        options=[ft.DropdownOption(key=k, text=t) for k, t in STYLES.items()]),
        ]),
        *(_kaggle_help(S, remember("kaggle_url")) if S["ai"] == "kaggle" else []),
        *([ft.Button("Test connection", key="test", icon=ft.Icons.WIFI_TETHERING, on_click=test_connection)]
          if S["ai"] != "off" else []),
        *([ft.Text(test_msg, key="test-msg", color=ft.Colors.GREEN_700 if ok else ft.Colors.GREY_700 if ok is None
                   else ft.Colors.RED_700)] if test_msg and S["ai"] != "off" else []),

        ft.Row(key="buttons", spacing=12, controls=[
            ft.Button("Generate lesson video", key="generate", icon=ft.Icons.MOVIE_CREATION_OUTLINED, on_click=generate,
                      disabled=not ready or len(ready) < len(picked) or my_job["running"]),
            *([ft.Button("Leave the line" if my_job["waiting"] else "Stop", key="stop", icon=ft.Icons.STOP_CIRCLE_OUTLINED,
                         on_click=stop, disabled=my_job["stopping"],
                         style=ft.ButtonStyle(color=ft.Colors.RED_700))] if my_job["running"] else []),
        ]),
        ft.Text(key="server", value=f"Server: {line['making']} of {line['slots']} lessons being made, {line['waiting']} waiting.",
                size=12, color=ft.Colors.GREY_700),

        *([ft.Text(f"{my_job['pdf']}: {my_job['stage']}", key="stage", weight=ft.FontWeight.BOLD),
           ft.ProgressBar(key="progress", value=my_job["progress"], width=500)] if my_job["pdf"] else []),
        *[ft.Text(n, key=f"note-{i}", color=ft.Colors.AMBER_900) for i, n in enumerate(my_job["notes"])],
        *([ft.Text(my_job["error"], key="error", color=ft.Colors.RED)] if my_job["error"] else []),
        *([ft.Text(key="ready", value="Your lesson is ready. Open 'My videos' to watch or download it.", color=ft.Colors.GREEN,
                   weight=ft.FontWeight.BOLD)] if my_job["video"] else []),
        *([ft.Switch(key="details", label="Show details", value=st["details"], on_change=toggle_details)]
          if my_job["lines"] else []),
        *([ft.Container(key="log", padding=10, border_radius=8, bgcolor=ft.Colors.BLACK, height=260, content=ft.Column(
            scroll=ft.ScrollMode.AUTO, auto_scroll=True,
            controls=[ft.Text(l, size=11, color=ft.Colors.GREEN_200, selectable=True)
                      for l in my_job["lines"][-80:]]))] if st["details"] and my_job["lines"] else []),
    ])


def _kaggle_help(S, on_url):
    def link(text, url):
        return ft.Text(spans=[ft.TextSpan(text, url=url, style=ft.TextStyle(
            color=ft.Colors.BLUE, decoration=ft.TextDecoration.UNDERLINE))])

    return [
        ft.Container(key="kaggle-help", padding=14, border_radius=10, bgcolor=ft.Colors.BLUE_50, content=ft.Column(spacing=6, controls=[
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
        ft.TextField(key="kaggle-url", label="Address from the Kaggle notebook", value=S["kaggle_url"], width=460,
                     hint_text="https://something.trycloudflare.com", on_change=on_url),
    ]
