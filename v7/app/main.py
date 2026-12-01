"""
StudyMate v7 - the web version: sign in with Google, make lesson videos from PDFs, download them.

    python app/main.py            starts the web server: http://localhost:8550

Every setting comes from environment variables (see .env.example and app/config.py).
Built for one small server (Oracle Cloud Always Free, 2 cores / 12 GB) behind Cloudflare.
"""
import asyncio
import os
import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "engine"))         # so "import paths" finds engine/paths.py
sys.path.insert(0, str(ROOT))                    # so "from app import ..." works however it is started

from app import config                           # noqa: E402

os.environ.setdefault("STUDYMATE_HOME", str(config.DATA))   # the engine keeps uploads/cache in the same place

import flet as ft                                # noqa: E402
import flet_web.fastapi as flet_fastapi          # noqa: E402
import uvicorn                                   # noqa: E402

from app import ai, auth, cleanup, db, job, media, session   # noqa: E402
from app.pages.about import AboutPage            # noqa: E402
from app.pages.admin import AdminPage            # noqa: E402
from app.pages.home import HomePage              # noqa: E402
from app.pages.lesson import LessonPage          # noqa: E402
from app.pages.signin import SignInPage          # noqa: E402
from app.pages.videos import VideosPage          # noqa: E402

PAGES = [("Home", ft.Icons.HOME, HomePage),
         ("Make a lesson", ft.Icons.UPLOAD_FILE, LessonPage),
         ("My videos", ft.Icons.VIDEO_LIBRARY, VideosPage),
         ("About", ft.Icons.INFO, AboutPage)]
ADMIN_PAGE = ("Stats", ft.Icons.INSIGHTS, AdminPage)


@ft.component
def App():
    selected, set_selected = ft.use_state(0)
    _, redraw_app = ft.use_state(0.0)
    st = session.current()
    st["app_redraw"] = redraw_app                  # sign-in, sign-out and full-screen video redraw the app

    if not st["uid"]:
        return ft.View(padding=0, controls=[ft.SafeArea(expand=True, content=SignInPage())])

    pages = PAGES + ([ADMIN_PAGE] if st["admin"] else [])
    selected = min(selected, len(pages) - 1)
    st["go"] = lambda i: set_selected(i)           # Home's buttons jump to other pages
    title, _, Page = pages[selected]
    big = bool(st.get("big")) and Page is VideosPage   # full screen video: no title bar, no padding

    async def open_menu():
        await ft.context.page.show_drawer()

    async def go(e):
        set_selected(e.control.selected_index)
        await ft.context.page.close_drawer()

    async def sign_out(e):
        await ft.context.page.close_drawer()
        set_selected(0)
        await auth.sign_out(st)

    return ft.View(
        appbar=None if big else ft.AppBar(title=ft.Text(title), bgcolor=ft.Colors.SURFACE_CONTAINER_HIGHEST,
                                          leading=ft.IconButton(ft.Icons.MENU, on_click=open_menu)),
        drawer=ft.NavigationDrawer(
            selected_index=selected, on_change=go,
            controls=[ft.Container(height=12)] +
                     [ft.NavigationDrawerDestination(label=t, icon=i) for t, i, _ in pages] +
                     [ft.Divider(),
                      ft.Container(padding=ft.Padding.symmetric(horizontal=16), content=ft.TextButton(
                          "Sign out", icon=ft.Icons.LOGOUT, on_click=sign_out))]),
        padding=0,
        controls=[ft.SafeArea(expand=True, content=ft.Container(content=Page(), padding=0 if big else 20,
                                                                  expand=True))],
    )


async def main(page: ft.Page):
    page.title = "StudyMate"
    page.theme_mode = ft.ThemeMode.LIGHT
    page.padding = 0
    st = await session.start(page, ai.CHOICES)
    await auth.restore(st)

    def closed(e):
        job.forget({st.get("app_redraw"), *st.get("redraws", [])})
        session.end(page)

    page.on_close = closed
    page.render_views(App)


def build():
    """The web server: Flet's app at /, plus /media (signed video links) and /healthz."""
    for folder in (config.DATA, config.PRIVATE, config.USERS, config.DATA / "uploads"):
        folder.mkdir(parents=True, exist_ok=True)
    config.secret()
    db.stats()                                   # creates the database on first start

    async def startup():
        asyncio.get_running_loop().create_task(cleanup.forever())
        print(f"[studymate] v7 on {config.PUBLIC_URL}  sign-in: {config.AUTH_MODE}  "
              f"slots: {config.MAX_JOBS}  data: {config.DATA}", flush=True)
        if config.AUTH_MODE == "dev":
            print("[studymate] WARNING: AUTH_MODE=dev lets anyone in without Google. Testing only.", flush=True)

    api = flet_fastapi.FastAPI(on_startup=[startup], docs_url=None, redoc_url=None, openapi_url=None)
    media.add_routes(api)
    api.mount("/", flet_fastapi.app(
        main,
        upload_dir=str(config.DATA / "uploads"),
        max_upload_size=config.MAX_UPLOAD_MB * 1024 * 1024,
        secret_key=os.environ.get("FLET_SECRET_KEY") or secrets.token_hex(32),
        assets_dir=str(ROOT / "app" / "assets"),
        app_name="StudyMate", app_short_name="StudyMate",
        app_description="Turn your PDFs into narrated, hand-drawn lesson videos.",
        no_cdn=True))
    return api


if __name__ == "__main__":
    uvicorn.run(build(), host=config.HOST, port=config.PORT,
                proxy_headers=True, forwarded_allow_ips="*", log_level="warning")
