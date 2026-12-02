"""
StudyMate v6 - turn PDFs into narrated, animated lesson videos.

    python app/main.py           desktop app (a window on this computer)
    python app/main.py --web     web app: open http://localhost:8550 (phones on the same Wi-Fi too)

Web settings come from the environment: PORT (default 8550), HOST (default 0.0.0.0),
STUDYMATE_HOME (where uploads and videos are kept, default ~/StudyMate).
"""
import os
import secrets
import sys
from pathlib import Path

import flet as ft

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "engine"))         # so "import paths" finds engine/paths.py
sys.path.insert(0, str(ROOT))                    # so "from app import ..." works however it is started
if (ROOT / "python").is_dir():                   # installed copy (StudyMate-Setup.exe): Chromium is in the
    _browsers = ROOT / "browsers"                # bundle's browsers\ folder, not in the user's AppData
    os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(_browsers) if _browsers.is_dir() else "0")

import paths                                     # noqa: E402
from app import ai, session                      # noqa: E402
from app.pages.about import AboutPage            # noqa: E402
from app.pages.home import HomePage              # noqa: E402
from app.pages.labcheck import LabCheckPage      # noqa: E402
from app.pages.leetcode import LeetCodePage      # noqa: E402
from app.pages.lesson import LessonPage              # noqa: E402
from app.pages.videos import VideosPage          # noqa: E402

PAGES = [("Home", ft.Icons.HOME, HomePage),
         ("Make a lesson", ft.Icons.UPLOAD_FILE, LessonPage),
         ("My videos", ft.Icons.VIDEO_LIBRARY, VideosPage),
         ("LeetCode math", ft.Icons.FUNCTIONS, LeetCodePage),
         ("Check my lab", ft.Icons.FACT_CHECK, LabCheckPage),
         ("About", ft.Icons.INFO, AboutPage)]


@ft.component
def App():
    selected, set_selected = ft.use_state(0)
    _, redraw_app = ft.use_state(0.0)
    title, _, Page = PAGES[selected]
    st = session.current()
    st["app_redraw"] = redraw_app                  # My videos asks for a redraw to go full screen
    big = bool(st.get("big")) and Page is VideosPage   # full screen video: no title bar, no padding

    async def open_menu():
        await ft.context.page.show_drawer()

    async def go(e):
        set_selected(e.control.selected_index)
        await ft.context.page.close_drawer()

    return ft.View(
        appbar=None if big else ft.AppBar(title=ft.Text(title), bgcolor=ft.Colors.SURFACE_CONTAINER_HIGHEST,
                                          leading=ft.IconButton(ft.Icons.MENU, on_click=open_menu)),
        drawer=ft.NavigationDrawer(
            selected_index=selected, on_change=go,
            controls=[ft.Container(height=12)] +
                     [ft.NavigationDrawerDestination(label=t, icon=i) for t, i, _ in PAGES]),
        padding=0,
        controls=[ft.SafeArea(expand=True, content=ft.Container(content=Page(), padding=0 if big else 20,
                                                                  expand=True))],
    )


async def main(page: ft.Page):
    page.title = "StudyMate"
    page.theme_mode = ft.ThemeMode.LIGHT
    page.padding = 0
    if not page.web:                               # desktop window: our icon instead of Flet's
        page.window.icon = str(Path(__file__).resolve().parent / "assets" / "icon.ico")
    await session.start(page, ai.CHOICES)
    page.render_views(App)


if __name__ == "__main__":
    for folder in (paths.HOME, paths.UPLOADS, paths.OUTPUT):
        folder.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("FLET_SECRET_KEY", secrets.token_hex(32))     # needed for browser uploads
    web = "--web" in sys.argv
    ft.run(main,
           view=ft.AppView.WEB_BROWSER if web else ft.AppView.FLET_APP,
           host=os.environ.get("HOST", "0.0.0.0") if web else None,
           port=int(os.environ.get("PORT", 8550)) if web else 0,
           assets_dir=str(paths.HOME),               # the web app plays videos from here
           upload_dir=str(paths.UPLOADS),            # browser uploads land here
           no_cdn=True)                              # serve Flutter files itself (works offline / behind firewalls)
