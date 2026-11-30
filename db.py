"""Practice history for the CURRENT VISIT only. No login, no file, no cloud.

Results live in st.session_state, so they belong to one browser tab: closing or refreshing the tab starts a fresh
history, nothing is written to the computer running the app, and two visitors never see each other's results.
The function names are the same as the old SQLite version, so the pages that import `db` keep working."""
import csv
import io
from datetime import datetime

import streamlit as st

_ROWS, _SEEN, _NEXT = "_hist_rows", "_hist_seen", "_hist_next"


def init_db():
    """Safe to call on every run."""
    st.session_state.setdefault(_ROWS, [])
    st.session_state.setdefault(_SEEN, set())
    st.session_state.setdefault(_NEXT, 1)


def add_session(kind, duration_s=0, accuracy=None, stability=None,
                low_note=None, high_note=None, voice_type=None, details=None, key=None):
    """Save one result. `key` stops the same result being saved twice when Streamlit reruns the page
    (pass the result's unique id). Returns True if a row was added."""
    init_db()
    ss = st.session_state
    if key is not None:
        if key in ss[_SEEN]:
            return False
        ss[_SEEN].add(key)
    ss[_ROWS].append({"id": ss[_NEXT], "kind": kind, "created_at": datetime.now().isoformat(timespec="seconds"),
                      "duration_s": float(duration_s or 0), "accuracy": accuracy, "stability": stability,
                      "low_note": low_note, "high_note": high_note, "voice_type": voice_type, "details": details or {}})
    ss[_NEXT] += 1
    return True


def _rows():
    init_db()
    return st.session_state[_ROWS]


def get_stats():
    rows = _rows()
    accs = [r["accuracy"] for r in rows if r["accuracy"] is not None]
    return {"sessions": len(rows), "seconds": sum(r["duration_s"] for r in rows),
            "avg_accuracy": sum(accs) / len(accs) if accs else None,
            "last": rows[-1]["created_at"] if rows else None}


def recent(limit=5):
    return [dict(r) for r in reversed(_rows())][:limit]


def all_sessions():
    """Newest first."""
    return [dict(r) for r in reversed(_rows())]


def latest_voice_type():
    return next((r["voice_type"] for r in reversed(_rows()) if r["voice_type"]), None)


def latest_range():
    return next(((r["low_note"], r["high_note"]) for r in reversed(_rows()) if r["low_note"]), None)


def set_last_voice_type(kind, voice_type):
    """Change the voice type of the newest row of this kind (the Voice Classifier result was re-read with another
    voice-group choice). Does nothing if there is no such row."""
    row = next((r for r in reversed(_rows()) if r["kind"] == kind), None)
    if row is not None:
        row["voice_type"] = voice_type


def clear_history():
    init_db()
    st.session_state[_ROWS] = []
    st.session_state[_SEEN] = set()       # so a result still on screen can be saved again after clearing


def to_csv():
    """The visit's history as CSV text, for the 'Download my history' button."""
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["Time", "Activity", "Accuracy (%)", "Stability", "Lowest note", "Highest note", "Voice type", "Seconds"])
    for r in _rows():
        w.writerow([r["created_at"], r["kind"], "" if r["accuracy"] is None else round(r["accuracy"], 1), r["stability"] or "",
                    r["low_note"] or "", r["high_note"] or "", r["voice_type"] or "", round(r["duration_s"])])
    return out.getvalue()