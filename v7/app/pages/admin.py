"""Stats: only accounts listed in ADMIN_EMAILS see this page."""
import time

import flet as ft

from app import cleanup, config, db, job, session


def _tile(label, value, sub=""):
    return ft.Container(width=170, padding=14, border_radius=12, bgcolor=ft.Colors.SURFACE_CONTAINER,
                        content=ft.Column(spacing=2, controls=[
                            ft.Text(label, size=12, color=ft.Colors.GREY_700),
                            ft.Text(str(value), size=26, weight=ft.FontWeight.BOLD),
                            *([ft.Text(sub, size=11, color=ft.Colors.GREY_600)] if sub else [])]))


def _bars(days, key, color):
    top = max([d[key] for d in days] + [1])
    return ft.Row(spacing=4, vertical_alignment=ft.CrossAxisAlignment.END, controls=[
        ft.Column(spacing=2, horizontal_alignment=ft.CrossAxisAlignment.CENTER, controls=[
            ft.Text(str(d[key]) if d[key] else "", size=10),
            ft.Container(width=26, height=max(2, 110 * d[key] / top), bgcolor=color, border_radius=3,
                         tooltip=f"{d['day']}: {d[key]}"),
            ft.Text(d["day"].split()[1], size=10, color=ft.Colors.GREY_700)])
        for d in days])


@ft.component
def AdminPage():
    st = session.current()
    _, redraw = ft.use_state(0.0)
    if not st["admin"]:
        return ft.Text("Admins only.")
    s = db.stats()
    q = job.status()
    free, total = cleanup.disk()
    week, ever = s["last_7"], s["all_time"]
    made = ever.get("done", 0)
    tried = made + ever.get("fail", 0)

    def clean_now(e):
        removed = cleanup.clean_once()
        st["page"].show_dialog(ft.SnackBar(ft.Text(f"Cleaned up: {removed}")))
        redraw(time.time())

    return ft.Column(spacing=18, scroll=ft.ScrollMode.AUTO, controls=[
        ft.Row([ft.Text("Stats", size=28, weight=ft.FontWeight.BOLD, expand=True),
                ft.IconButton(ft.Icons.REFRESH, tooltip="Refresh", on_click=lambda e: redraw(time.time()))]),
        ft.Text("Users", size=18, weight=ft.FontWeight.BOLD),
        ft.Row(wrap=True, spacing=10, controls=[
            _tile("All accounts", s["users_total"]),
            _tile("New this week", s["users_new_7"], f"{s['users_new_30']} this month"),
            _tile("Active today", s["active_1"]),
            _tile("Active this week", s["active_7"], f"{s['active_30']} this month"),
            _tile("Came back", s["returning"], "visited more than once"),
            _tile("Made a lesson", s["makers"], "accounts"),
        ]),
        ft.Text("Lessons", size=18, weight=ft.FontWeight.BOLD),
        ft.Row(wrap=True, spacing=10, controls=[
            _tile("Videos made", made, f"{week.get('done', 0)} this week"),
            _tile("Success rate", f"{round(100 * made / tried)}%" if tried else "-", f"{ever.get('fail', 0)} failed"),
            _tile("Downloads", ever.get("download", 0), f"{week.get('download', 0)} this week"),
            _tile("Avg. time", f"{s['avg_minutes']} min", "per lesson, last 30 days"),
            _tile("Stopped", ever.get("stop", 0)),
            _tile("Hit a limit", ever.get("limit", 0) + ever.get("busy", 0), "daily limit or busy"),
        ]),
        ft.Text("Server now", size=18, weight=ft.FontWeight.BOLD),
        ft.Row(wrap=True, spacing=10, controls=[
            _tile("Making now", f"{q['making']} / {q['slots']}"),
            _tile("Waiting in line", q["waiting"]),
            _tile("Disk free", f"{free} GB", f"of {total} GB"),
            _tile("Open tabs", len(session.SESSIONS)),
        ]),
        ft.Text("Last 14 days: people", size=16, weight=ft.FontWeight.BOLD),
        _bars(s["days"], "users", ft.Colors.BLUE_400),
        ft.Text("Last 14 days: videos made", size=16, weight=ft.FontWeight.BOLD),
        _bars(s["days"], "videos", ft.Colors.GREEN_400),
        ft.Row(spacing=12, controls=[
            ft.OutlinedButton("Clean up old files now", icon=ft.Icons.CLEANING_SERVICES, on_click=clean_now)]),
        ft.Text(f"Limits: {config.MAX_JOBS} at a time, {config.DAILY_LIMIT}/day per account, "
                f"{config.MAX_PAGES} pages, {config.MAX_FILES} PDFs, {config.MAX_UPLOAD_MB} MB, "
                f"videos kept {config.KEEP_VIDEOS_DAYS} days. Change them in .env.",
                size=12, color=ft.Colors.GREY_700),
    ])
