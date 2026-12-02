"""
Check my lab (CCNA): pick the lab PDF, paste a device's "show running-config", see what is done,
what is missing, and the commands that fix it. Uses engine/ccna.py (plain rules, no AI).
"""
import asyncio
import time
import uuid

import flet as ft

import paths
from app import session


def _read_lab(path):
    import ccna_check
    return ccna_check.lab_text(path)


@ft.component
def LabCheckPage():
    _, redraw = ft.use_state(0.0)
    st = session.current()
    page = st["page"]
    lab = st.setdefault("lab", {"path": "", "name": "", "text": "", "devices": [], "config": "", "device": "",
                                "results": None, "message": ""})

    def say(msg):
        lab["message"] = msg
        redraw(time.time())

    async def load(path, name):
        try:
            text = await asyncio.to_thread(_read_lab, path)
        except Exception as ex:
            say(f"Couldn't read {name}: {type(ex).__name__}")
            return
        import ccna
        rows = ccna.addressing_table(text.split("\n"))
        lab.update(path=path, name=name, text=text, results=None,
                   devices=list(dict.fromkeys(r["device"] for r in rows)))
        say(f"Lab loaded: {name}" + (f". Devices in its Addressing Table: {', '.join(lab['devices'])}"
                                     if lab["devices"] else ". No Addressing Table found, so only the lab's "
                                                            "commands and wording are checked."))

    # ------------------------------------------------------------------ picking the lab PDF
    def got_files(e):
        files = e.files or []
        if not files:
            return
        f = files[0]
        if getattr(f, "path", None):              # desktop: a real path
            page.run_task(load, f.path, f.name)
        else:                                     # web: send it to the server first
            lab["upload_name"] = f"{uuid.uuid4().hex[:8]}_{f.name}"
            say("Uploading the lab...")

            async def send():
                await st["picker"].upload(files=[ft.FilePickerUploadFile(
                    id=f.id, name=f.name, upload_url=page.get_upload_url(lab["upload_name"], 600))])
            page.run_task(send)

    def uploaded(e):
        if e.error:
            say(f"Upload failed: {e.error}")
        elif e.progress is not None and e.progress >= 1.0:
            page.run_task(load, str(paths.UPLOADS / lab["upload_name"]), e.file_name)

    st["on_result"] = got_files
    st["on_upload"] = uploaded

    async def browse_desktop(e):
        files = await st["picker"].pick_files(allowed_extensions=["pdf", "txt"],
                                              file_type=ft.FilePickerFileType.CUSTOM)
        if files:
            got_files(type("E", (), {"files": files})())

    if page.web:                                  # browsers only open the dialog inside the click itself
        browse = ft.Button("Choose the lab PDF", icon=ft.Icons.FOLDER_OPEN, action=ft.PickFiles(
            st["picker"], allowed_extensions=["pdf", "txt"], file_type=ft.FilePickerFileType.CUSTOM))
    else:
        browse = ft.Button("Choose the lab PDF", icon=ft.Icons.FOLDER_OPEN, on_click=browse_desktop)

    # ------------------------------------------------------------------ checking
    def check(e):
        if not lab["text"]:
            say("Choose the lab PDF first.")
            return
        if not lab["config"].strip():
            say("Paste the device's show running-config first.")
            return
        import ccna
        lab["results"] = ccna.check_config(lab["text"], lab["config"], lab["device"].strip() or None)
        host = lab["device"].strip() or next((l.split()[1] for l in lab["config"].split("\n")
                                              if l.lower().startswith("hostname ")), "")
        lab["checked_as"] = host
        bad = [c for c in lab["results"] if not c["ok"]]
        say(("No goals found for this device. Is its name in the lab's Addressing Table? Type it in "
             "'Device name'.") if not lab["results"] else
            f"{len(lab['results']) - len(bad)} of {len(lab['results'])} goals done on {host or 'this device'}.")

    def set_config(e):
        lab["config"] = e.control.value or ""

    def set_device(e):
        lab["device"] = e.control.value or ""

    def clear(e):
        lab.update(config="", results=None, device="")
        say("Cleared. Paste the next device's config.")

    results = lab["results"] or []
    rows = []
    for c in results:
        rows.append(ft.Container(
            padding=12, border_radius=10, bgcolor=ft.Colors.GREEN_50 if c["ok"] else ft.Colors.RED_50,
            content=ft.Column(spacing=6, controls=[
                ft.Row([ft.Icon(ft.Icons.CHECK_CIRCLE if c["ok"] else ft.Icons.CANCEL,
                                color=ft.Colors.GREEN_700 if c["ok"] else ft.Colors.RED_700),
                        ft.Text(c["goal"], expand=True, weight=ft.FontWeight.W_500)]),
                *([ft.Text(c["why"], color=ft.Colors.RED_800, size=13)] if not c["ok"] and c.get("why") else []),
                *([ft.Container(padding=10, border_radius=8, bgcolor=ft.Colors.BLACK, content=ft.Text(
                    c["fix"], font_family="monospace", color=ft.Colors.GREEN_ACCENT_200, selectable=True))]
                  if not c["ok"] and c.get("fix") else []),
            ])))

    return ft.Column(spacing=16, scroll=ft.ScrollMode.AUTO, controls=[
        ft.Text("Check my lab (CCNA)", size=28, weight=ft.FontWeight.BOLD),
        ft.Text("1. Choose the lab PDF.  2. On the device run  show running-config  and paste the output.  "
                "3. Press Check. You'll see what's done, what's missing, and the commands that fix it."),
        ft.Row(wrap=True, spacing=12, controls=[browse, ft.Text(lab["name"] or "No lab chosen yet",
                                                                 color=ft.Colors.GREY_700)]),
        ft.Row([ft.TextField(label="Paste show running-config here", value=lab["config"], multiline=True,
                             min_lines=8, max_lines=18, expand=True,
                             text_style=ft.TextStyle(font_family="monospace", size=13), on_change=set_config)]),
        ft.Row(wrap=True, spacing=12, controls=[
            ft.TextField(label="Device name (optional)", hint_text="R1", value=lab["device"], width=220,
                         on_change=set_device,
                         helper=("In this lab: " + ", ".join(lab["devices"][:8])) if lab["devices"] else None),
            ft.Button("Check", icon=ft.Icons.FACT_CHECK, on_click=check),
            ft.OutlinedButton("Clear", icon=ft.Icons.CLEAR, on_click=clear),
        ]),
        ft.Text(lab["message"], weight=ft.FontWeight.BOLD if results else None),
        *rows,
    ])
