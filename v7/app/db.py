"""
The server's small database (SQLite, private/studymate.db). It keeps no personal data:

    users      a scrambled account id (not the email), first/last visit, number of visits
    sessions   "stay signed in" keys (only their hash is stored)
    events     what happened and when: visit, sign_in, start, done, fail, stop, download, limit, busy

The Stats page (admins only) is built from these tables.
"""
import hashlib
import json
import sqlite3
import threading
import time

from app import config

_LOCK = threading.Lock()
_CONN = None
DAY = 86400


def _conn():
    global _CONN
    if _CONN is None:
        config.PRIVATE.mkdir(parents=True, exist_ok=True)
        _CONN = sqlite3.connect(config.PRIVATE / "studymate.db", check_same_thread=False, isolation_level=None)
        _CONN.execute("PRAGMA journal_mode=WAL")
        _CONN.executescript("""
            CREATE TABLE IF NOT EXISTS users (uid TEXT PRIMARY KEY, first_seen REAL, last_seen REAL,
                                              visits INTEGER DEFAULT 0);
            CREATE TABLE IF NOT EXISTS sessions (key_hash TEXT PRIMARY KEY, uid TEXT, admin INTEGER,
                                                 expires REAL);
            CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY, ts REAL, uid TEXT, kind TEXT,
                                               detail TEXT);
            CREATE INDEX IF NOT EXISTS events_kind_ts ON events(kind, ts);
            CREATE INDEX IF NOT EXISTS events_uid_ts ON events(uid, ts);
        """)
    return _CONN


def _run(sql, args=()):
    with _LOCK:
        return _conn().execute(sql, args).fetchall()


def _hash(key):
    return hashlib.sha256(key.encode()).hexdigest()


# ---------------------------------------------------------------- users and sessions
def seen(uid, visit=False):
    now = time.time()
    _run("INSERT INTO users(uid, first_seen, last_seen, visits) VALUES(?,?,?,?) "
         "ON CONFLICT(uid) DO UPDATE SET last_seen=excluded.last_seen, visits=visits+?",
         (uid, now, now, int(visit), int(visit)))


def new_session(key, uid, admin):
    _run("INSERT OR REPLACE INTO sessions VALUES(?,?,?,?)",
         (_hash(key), uid, int(admin), time.time() + config.STAY_SIGNED_IN_DAYS * DAY))


def find_session(key):
    """(uid, admin) for a saved "stay signed in" key, or None."""
    if not key:
        return None
    rows = _run("SELECT uid, admin FROM sessions WHERE key_hash=? AND expires>?", (_hash(key), time.time()))
    return (rows[0][0], bool(rows[0][1])) if rows else None


def end_session(key):
    if key:
        _run("DELETE FROM sessions WHERE key_hash=?", (_hash(key),))


def expire_sessions():
    _run("DELETE FROM sessions WHERE expires<?", (time.time(),))


# ---------------------------------------------------------------- events
def log(uid, kind, **detail):
    _run("INSERT INTO events(ts, uid, kind, detail) VALUES(?,?,?,?)",
         (time.time(), uid, kind, json.dumps(detail) if detail else ""))


def started_today(uid):
    """Lessons this account started in the last 24 hours (for the daily limit)."""
    return _run("SELECT COUNT(*) FROM events WHERE uid=? AND kind='start' AND ts>?",
                (uid, time.time() - DAY))[0][0]


# ---------------------------------------------------------------- the Stats page
def stats():
    now = time.time()

    def one(sql, *args):
        return _run(sql, args)[0][0] or 0

    def kinds(since):
        return dict(_run("SELECT kind, COUNT(*) FROM events WHERE ts>? GROUP BY kind", (since,)))

    done_minutes = [json.loads(d).get("minutes", 0) for (d,) in
                    _run("SELECT detail FROM events WHERE kind='done' AND detail!='' AND ts>?", (now - 30 * DAY,))]
    days = []
    for i in range(13, -1, -1):                  # last 14 days, oldest first
        start = now - (i + 1) * DAY
        end = now - i * DAY
        days.append({
            "day": time.strftime("%b %d", time.localtime(end)),
            "users": one("SELECT COUNT(DISTINCT uid) FROM events WHERE ts>? AND ts<=?", start, end),
            "videos": one("SELECT COUNT(*) FROM events WHERE kind='done' AND ts>? AND ts<=?", start, end),
        })
    return {
        "users_total": one("SELECT COUNT(*) FROM users"),
        "users_new_7": one("SELECT COUNT(*) FROM users WHERE first_seen>?", now - 7 * DAY),
        "users_new_30": one("SELECT COUNT(*) FROM users WHERE first_seen>?", now - 30 * DAY),
        "active_1": one("SELECT COUNT(*) FROM users WHERE last_seen>?", now - DAY),
        "active_7": one("SELECT COUNT(*) FROM users WHERE last_seen>?", now - 7 * DAY),
        "active_30": one("SELECT COUNT(*) FROM users WHERE last_seen>?", now - 30 * DAY),
        "returning": one("SELECT COUNT(*) FROM users WHERE visits>1"),
        "makers": one("SELECT COUNT(DISTINCT uid) FROM events WHERE kind='start'"),
        "all_time": dict(_run("SELECT kind, COUNT(*) FROM events GROUP BY kind")),
        "last_7": kinds(now - 7 * DAY),
        "avg_minutes": round(sum(done_minutes) / len(done_minutes), 1) if done_minutes else 0,
        "days": days,
    }
