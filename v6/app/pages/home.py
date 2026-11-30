import flet as ft


@ft.component
def HomePage():
    return ft.Column(spacing=20, scroll=ft.ScrollMode.AUTO, controls=[
        ft.Text("Welcome to StudyMate!", size=30, weight=ft.FontWeight.BOLD),
        ft.Text("Turn your PDFs into narrated, hand-drawn lesson videos.", size=18),
        ft.Container(padding=25, border_radius=15, bgcolor=ft.Colors.SURFACE_CONTAINER, content=ft.Column(
            spacing=10, controls=[
                ft.Icon(ft.Icons.AUTO_STORIES, size=50),
                ft.Text("How it works", size=22, weight=ft.FontWeight.BOLD),
                ft.Text("1. Open 'Make a lesson' and pick a PDF."),
                ft.Text("2. Choose where the AI runs: your own PC, your free Kaggle GPU, or no AI."),
                ft.Text("3. Press Generate. Your video appears under 'My videos'."),
            ])),
    ])
