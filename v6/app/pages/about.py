import flet as ft


@ft.component
def AboutPage():
    return ft.Column(spacing=12, controls=[
        ft.Text("About StudyMate", size=30, weight=ft.FontWeight.BOLD),
        ft.Text("StudyMate was created by Collins and Louis.", size=20),
        ft.Text("Version 1.0.3", color=ft.Colors.GREY_700),
    ])
