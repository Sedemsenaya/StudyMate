"""
What each browser tab remembers: who is signed in, the file picker and the settings.

The signed-in account is st["uid"] (a scrambled id, see auth.py). Settings are saved in the browser
(SharedPreferences), so they are still there next time.
"""
import flet as ft

SESSIONS = {}                                    # id(page) -> this tab's state
SAVE = "studymate."                              # prefix of the saved settings
DEFAULTS = {"ai": "kaggle", "kaggle_url": "", "pages": "", "voice": "kokoro", "style": "pages"}


async def start(page, choices):
    """Called once per tab from main.py before anything is drawn."""
    prefs = ft.SharedPreferences()
    st = {"page": page, "prefs": prefs, "uid": None, "admin": False, "key": None, "sign_in_error": "",
          "settings": dict(DEFAULTS), "picked": [], "ready": [], "details": False, "test": None,
          "on_result": None, "on_upload": None}
    # Flet only reports picker events whose handler exists when the picker is first sent,
    # so the handlers are set now and forward to whatever the Make page sets later.
    st["picker"] = ft.FilePicker(on_result=lambda e: st["on_result"] and st["on_result"](e),
                                 on_upload=lambda e: st["on_upload"] and st["on_upload"](e))
    page.services.extend([prefs, st["picker"]])
    try:
        for key in DEFAULTS:
            value = await prefs.get(SAVE + key)
            if isinstance(value, str) and value:
                st["settings"][key] = value
    except Exception:
        pass                                     # nothing saved yet, or storage unavailable
    if st["settings"]["ai"] not in choices:
        st["settings"]["ai"] = next(iter(choices))
    SESSIONS[id(page)] = st
    return st


def end(page):
    SESSIONS.pop(id(page), None)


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
