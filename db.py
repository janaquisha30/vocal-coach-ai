"""Local practice history (SQLite). No login, no cloud: one file next to the app.
NOTE: if you deploy online, every visitor would share this file. Add per-session
separation before deploying publicly."""
import json
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

DB_PATH = Path(__file__).parent / "harmonaiz.db"


def _run(sql, params=(), fetch=False):
    with closing(sqlite3.connect(DB_PATH)) as con:
        con.row_factory = sqlite3.Row
        cur = con.execute(sql, params)
        rows = cur.fetchall() if fetch else None
        con.commit()
        return rows


def init_db():
    _run("""CREATE TABLE IF NOT EXISTS sessions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        kind TEXT NOT NULL,
        created_at TEXT NOT NULL,
        duration_s REAL DEFAULT 0,
        accuracy REAL,
        stability TEXT,
        low_note TEXT,
        high_note TEXT,
        voice_type TEXT,
        details TEXT)""")


def add_session(kind, duration_s=0, accuracy=None, stability=None,
                low_note=None, high_note=None, voice_type=None, details=None):
    _run("INSERT INTO sessions (kind, created_at, duration_s, accuracy, stability,"
         " low_note, high_note, voice_type, details) VALUES (?,?,?,?,?,?,?,?,?)",
         (kind, datetime.now().isoformat(timespec="seconds"), float(duration_s or 0),
          accuracy, stability, low_note, high_note, voice_type,
          json.dumps(details or {})))


def get_stats():
    r = _run("SELECT COUNT(*) n, COALESCE(SUM(duration_s),0) t, AVG(accuracy) a,"
             " MAX(created_at) last FROM sessions", fetch=True)[0]
    return {"sessions": r["n"], "seconds": r["t"], "avg_accuracy": r["a"], "last": r["last"]}


def recent(limit=5):
    return [dict(r) for r in _run("SELECT * FROM sessions ORDER BY id DESC LIMIT ?", (limit,), fetch=True)]


def all_sessions():
    return [dict(r) for r in _run("SELECT * FROM sessions ORDER BY id DESC", fetch=True)]


def latest_voice_type():
    r = _run("SELECT voice_type FROM sessions WHERE voice_type IS NOT NULL ORDER BY id DESC LIMIT 1", fetch=True)
    return r[0]["voice_type"] if r else None


def latest_range():
    r = _run("SELECT low_note, high_note FROM sessions WHERE low_note IS NOT NULL ORDER BY id DESC LIMIT 1", fetch=True)
    return (r[0]["low_note"], r[0]["high_note"]) if r else None


def clear_history():
    _run("DELETE FROM sessions")
