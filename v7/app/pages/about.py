import flet as ft

from app import config


@ft.component
def AboutPage():
    return ft.Column(spacing=12, scroll=ft.ScrollMode.AUTO, controls=[
        ft.Text("About StudyMate", size=30, weight=ft.FontWeight.BOLD),
        ft.Text("StudyMate was created by Collins and Louis.", size=20),
        ft.Text("Version 7 (web)", color=ft.Colors.GREY_700),
        ft.Text("Privacy", size=18, weight=ft.FontWeight.BOLD),
        ft.Text("Signing in with Google only tells StudyMate which account is yours. We don't store your name, "
                "email or photo: the account is kept as a scrambled number. We count visits and lessons made "
                "(no content, no location) to see how StudyMate is used."),
        ft.Text(f"Uploaded PDFs are deleted within {config.KEEP_UPLOADS_HOURS} hours and videos after "
                f"{config.KEEP_VIDEOS_DAYS} days."),
    ])
