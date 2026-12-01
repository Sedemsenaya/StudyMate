import flet as ft

from app import config, session


@ft.component
def HomePage():
    st = session.current()

    def go(i):
        return lambda e: st["go"](i)

    return ft.Column(spacing=20, scroll=ft.ScrollMode.AUTO, controls=[
        ft.Text("Welcome to StudyMate!", size=30, weight=ft.FontWeight.BOLD),
        ft.Text("Turn your PDFs into narrated, hand-drawn lesson videos.", size=18),
        ft.Container(padding=25, border_radius=15, bgcolor=ft.Colors.SURFACE_CONTAINER, content=ft.Column(
            spacing=10, controls=[
                ft.Icon(ft.Icons.AUTO_STORIES, size=50),
                ft.Text("How it works", size=22, weight=ft.FontWeight.BOLD),
                ft.Text("1. Open 'Make a lesson' and pick a PDF."),
                ft.Text("2. Choose where the AI runs: your free Kaggle GPU, or no AI (fastest)."),
                ft.Text("3. Press Generate. If others are making lessons, you wait in line for a few minutes."),
                ft.Text("4. Watch it under 'My videos' and press Download to keep it."),
                ft.Row(wrap=True, spacing=12, controls=[
                    ft.Button("Make a lesson", icon=ft.Icons.UPLOAD_FILE, on_click=go(1)),
                    ft.OutlinedButton("My videos", icon=ft.Icons.VIDEO_LIBRARY, on_click=go(2))]),
            ])),
        ft.Container(padding=16, border_radius=12, bgcolor=ft.Colors.AMBER_50, content=ft.Column(spacing=4, controls=[
            ft.Text("Fair use", weight=ft.FontWeight.BOLD),
            ft.Text(f"Up to {config.DAILY_LIMIT} lessons a day, {config.MAX_PAGES} pages each, "
                    f"{config.MAX_FILES} PDFs at a time. Videos are kept for {config.KEEP_VIDEOS_DAYS} days, "
                    "so download the ones you want to keep."),
        ])),
    ])
