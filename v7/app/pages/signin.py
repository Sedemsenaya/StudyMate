import flet as ft

from app import auth, config, session


@ft.component
def SignInPage():
    st = session.current()
    busy, set_busy = ft.use_state(False)

    async def google(e):
        set_busy(True)
        await auth.google(st)
        set_busy(False)

    async def dev(e):
        await auth.dev(st)

    if config.AUTH_MODE == "dev":
        button = ft.Button("Continue (test mode)", icon=ft.Icons.LOGIN, on_click=dev, height=48)
        note = ft.Text("Test mode: no Google account needed. Don't use this on a public server.",
                       size=12, color=ft.Colors.AMBER_900, text_align=ft.TextAlign.CENTER)
    else:
        button = ft.Button("Sign in with Google", icon=ft.Icons.ACCOUNT_CIRCLE, on_click=google, height=48,
                           disabled=busy)
        note = ft.Text("A Google window opens. Allow pop-ups if nothing happens.", size=12,
                       color=ft.Colors.GREY_700, text_align=ft.TextAlign.CENTER)

    return ft.Container(expand=True, alignment=ft.Alignment.CENTER, padding=20, content=ft.Container(
        width=440, padding=32, border_radius=20, bgcolor=ft.Colors.SURFACE_CONTAINER,
        content=ft.Column(tight=True, spacing=16, horizontal_alignment=ft.CrossAxisAlignment.CENTER, controls=[
            ft.Icon(ft.Icons.AUTO_STORIES, size=56, color=ft.Colors.BLUE_700),
            ft.Text("StudyMate", size=32, weight=ft.FontWeight.BOLD),
            ft.Text("Turn your PDFs into narrated, hand-drawn lesson videos.", size=16,
                    text_align=ft.TextAlign.CENTER),
            button,
            note,
            *([ft.Text(st["sign_in_error"], color=ft.Colors.RED_700, text_align=ft.TextAlign.CENTER)]
              if st["sign_in_error"] else []),
            ft.Divider(),
            ft.Text("We don't keep your name or email. Your account is only used to keep your videos "
                    f"separate from everyone else's. Videos are deleted after {config.KEEP_VIDEOS_DAYS} days, "
                    "so download the ones you want to keep.",
                    size=12, color=ft.Colors.GREY_700, text_align=ft.TextAlign.CENTER),
        ])))
