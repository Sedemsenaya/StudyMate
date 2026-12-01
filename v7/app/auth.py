"""
Sign in with Google, without keeping anyone's personal data.

Google tells the app who signed in (an account number, "sub", and the email). The app turns the account
number into a scrambled id with the server's secret and keeps only that. The email is looked at once, to
see if this is an admin (ADMIN_EMAILS), and then forgotten. Nothing else from Google is stored.

"Stay signed in": the browser keeps a random key; the server keeps only the key's hash (db.sessions).
"""
import hashlib
import hmac
import secrets
import time

from flet.auth import OAuthProvider

from app import config, db

KEY = "studymate.key"                            # where the browser keeps its "stay signed in" key


def account_id(provider, provider_id):
    """The scrambled id for an account. Same account -> same id; it can't be turned back into anything."""
    raw = hmac.new(config.secret().encode(), f"{provider}:{provider_id}".encode(), hashlib.sha256).hexdigest()
    return raw[:24]


def _is_admin(email):
    return bool(email) and email.strip().lower() in config.ADMIN_EMAILS


async def restore(st):
    """On every visit: is this browser already signed in?"""
    try:
        key = await st["prefs"].get(KEY)
    except Exception:
        key = None
    found = db.find_session(key) if isinstance(key, str) else None
    if found:
        st["uid"], st["admin"] = found
        st["key"] = key
        db.seen(st["uid"], visit=True)
        db.log(st["uid"], "visit")


async def _signed_in(st, uid, admin, how):
    key = secrets.token_urlsafe(32)
    db.new_session(key, uid, admin)
    try:
        await st["prefs"].set(KEY, key)
    except Exception:
        pass                                     # still signed in for this visit
    st.update(uid=uid, admin=admin, key=key, sign_in_error="")
    db.seen(uid, visit=True)
    db.log(uid, "sign_in", how=how)
    _redraw(st)


def _redraw(st):
    redraw = st.get("app_redraw")
    if redraw:
        redraw(time.time())


async def google(st):
    """The "Sign in with Google" button: opens Google's sign-in in a small window."""
    page = st["page"]
    if not (config.GOOGLE_CLIENT_ID and config.GOOGLE_CLIENT_SECRET):
        st["sign_in_error"] = "Google sign-in isn't set up on this server yet (GOOGLE_CLIENT_ID is empty)."
        _redraw(st)
        return

    async def on_login(e):
        if e.error:
            st["sign_in_error"] = "Sign-in was cancelled or failed. Please try again."
            _redraw(st)
            return
        user = page.auth.user if page.auth else None
        if not user or not user.id:
            st["sign_in_error"] = "Google didn't say who you are. Please try again."
            _redraw(st)
            return
        admin = _is_admin(user.get("email")) and user.get("email_verified", True)
        uid = account_id("google", user.id)
        page.logout()                            # drop Google's tokens; we only needed to know who it is
        await _signed_in(st, uid, admin, "google")

    page.on_login = on_login
    page.on_logout = lambda e: None
    # Only "openid email": Google's consent screen asks for the email address and nothing else
    # (no name, no photo). The email is only checked against ADMIN_EMAILS and never stored.
    provider = OAuthProvider(client_id=config.GOOGLE_CLIENT_ID, client_secret=config.GOOGLE_CLIENT_SECRET,
                             authorization_endpoint="https://accounts.google.com/o/oauth2/auth",
                             token_endpoint="https://oauth2.googleapis.com/token",
                             redirect_url=f"{config.PUBLIC_URL}/oauth_callback",
                             user_scopes=["openid", "email"],
                             user_endpoint="https://www.googleapis.com/oauth2/v3/userinfo",
                             user_id_fn=lambda u: u["sub"], group_scopes=[])
    st["sign_in_error"] = ""
    await page.login(provider)


async def dev(st):
    """AUTH_MODE=dev only: sign in without Google, for testing on your own PC. One account per browser.
    Test accounts are admins only if ADMIN_EMAILS contains the word dev."""
    if config.AUTH_MODE != "dev":
        return
    try:
        browser = await st["prefs"].get("studymate.dev_browser")
        if not browser:
            browser = secrets.token_hex(8)
            await st["prefs"].set("studymate.dev_browser", browser)
    except Exception:
        browser = secrets.token_hex(8)
    await _signed_in(st, account_id("dev", browser), "dev" in config.ADMIN_EMAILS, "dev")


async def sign_out(st):
    db.end_session(st.get("key"))
    try:
        await st["prefs"].remove(KEY)
    except Exception:
        pass
    st.update(uid=None, admin=False, key=None)
    _redraw(st)
