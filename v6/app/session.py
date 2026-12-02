"""
What each open window / browser tab remembers: who the user is, their file picker and their settings.

Desktop app: the user is "me".
Web app: each browser gets a random id the first time and keeps it, so it sees only its own videos.
Settings are saved on the device (SharedPreferences), so they are still there next time.
"""
import secrets

import flet as ft

SESSIONS = {}                                    # id(page) -> this tab's state
SAVE = "studymate."                              # prefix of the saved settings
DEFAULTS = {"ai": "pc", "kaggle_url": "", "pages": "", "voice": "kokoro", "style": "pages", "lc_train": "", "lc_test": ""}


async def start(page, choices):
    """Called once per window/tab from main.py before anything is drawn."""
    prefs = ft.SharedPreferences()
    st = {"page": page, "prefs": prefs, "user": "me", "settings": dict(DEFAULTS),
          "picked": [], "ready": [], "details": False, "test": None,
          "on_result": None, "on_upload": None}
    # Flet only reports picker events whose handler exists when the picker is first sent,
    # so the handlers are set now and forward to whatever the Make page sets later.
    st["picker"] = ft.FilePicker(on_result=lambda e: st["on_result"] and st["on_result"](e),
                                 on_upload=lambda e: st["on_upload"] and st["on_upload"](e))
    page.services.extend([prefs, st["picker"]])
    try:
        if page.web:
            user = await prefs.get(SAVE + "user")
            if not user:
                user = secrets.token_hex(12)
                await prefs.set(SAVE + "user", user)
            st["user"] = user
        for key in DEFAULTS:
            value = await prefs.get(SAVE + key)
            if isinstance(value, str) and value:
                st["settings"][key] = value
    except Exception:
        pass                                     # nothing saved yet, or storage unavailable
    if st["settings"]["ai"] not in choices:
        st["settings"]["ai"] = next(iter(choices))
    SESSIONS[id(page)] = st


def current():
    """This tab's state (use inside a component)."""
    return SESSIONS[id(ft.context.page)]


async def save(key, value):
    st = current()
    st["settings"][key] = value
    try:
        await st["prefs"].set(SAVE + key, value)
    except Exception:
        pass
