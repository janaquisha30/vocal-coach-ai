"""Pure helpers for the AI Coach (the floating button AND the full AI Coach page, which share one conversation).
No Streamlit imports, so they are easy to test."""
_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def midi_name(m):
    m = int(round(m))
    return f"{_NAMES[m % 12]}{m // 12 - 1}"


def fmt_duration(seconds):
    return f"{int(seconds)} s" if seconds < 60 else f"{round(seconds / 60)} min"


SYSTEM = """You are the AI Vocal Coach inside HarmonAIz, a singing-practice app. The user is on the "{page}" page.
Give clear, friendly, practical advice on technique, warm-ups, pitch accuracy, breath support, range and practice routines.
Keep answers short (under about {words} words) unless asked for more, and suggest one concrete next step when it helps.
You can point to these features: Voice Analysis, Voice Classifier, Vocal Exercises (warm-ups, pitch matching, scales, sustained notes, high and low notes, live pitch guide), Song Practice (sing along to a melody with lyrics), My Progress, AI Coach.
The results below cover only the current visit and are not saved afterwards, so talk about progress "so far today", never about past days or weeks.
Use them only when relevant and never invent results that are not listed. In cents, negative means flat and positive means sharp. Pitch accuracy needs a reference note.
Voice type is only a rule-based estimate, not a professional assessment. Lyric results come from Whisper, a speech model, so sung words can be misheard.
You are not a doctor: if the user mentions pain, persistent hoarseness or voice loss, advise resting the voice and seeing a doctor or voice professional.

{session}"""


def build_system(page, context):
    """The one system prompt both coach surfaces use. The full page may answer a little longer than the small popover."""
    return SYSTEM.format(page=page, words=200 if page == "AI Vocal Coach" else 150, session=context)


def history_summary(stats, rows, voice_type=None, rng=None):
    """Practice log of THIS visit (kept in the browser tab only), oldest first, plus a simple accuracy trend.
    stats: db.get_stats(); rows: db.all_sessions() (newest first); voice_type / rng: db.latest_voice_type() / db.latest_range()."""
    if not stats["sessions"]:
        return "Practice log for this visit: nothing yet (the user has just started)."
    rows = list(reversed(rows))
    lines = [f"Practice log for THIS visit only: {stats['sessions']} results" +
             (f", {fmt_duration(stats['seconds'])} of logged practice" if stats["seconds"] else "") + "."]
    accs = [r["accuracy"] for r in rows if r["accuracy"] is not None]
    if len(accs) >= 2:
        lines.append(f"Pitch accuracy went from {accs[0]:.0f}% (first result) to {accs[-1]:.0f}% (latest), average {sum(accs) / len(accs):.0f}%.")
    if voice_type:
        lines.append(f"Latest estimated voice type: {voice_type}.")
    if rng:
        lines.append(f"Latest detected range: {rng[0]} to {rng[1]}.")
    for r in rows[-10:]:
        bits = [r["created_at"][11:16], r["kind"]]
        if r["accuracy"] is not None:
            bits.append(f"accuracy {r['accuracy']:.0f}%")
        if r["stability"]:
            bits.append(f"stability {r['stability']}")
        lines.append("- " + ", ".join(bits))
    return "\n".join(lines)


def session_context(state, stats, rows, voice_type=None, rng=None):
    """Everything the coach may know about this visit: the practice log plus the latest detailed results."""
    return history_summary(stats, rows, voice_type, rng) + "\n" + summarize_session(state)


def _results(state):
    """Live-trainer results stored by Streamlit under the component keys (trainer_<id>)."""
    out = []
    try:
        items = list(state.items())
    except Exception:
        return out
    for k, v in items:
        if str(k).startswith("trainer_") and isinstance(v, dict) and "accuracy" in v and "id" in v:
            out.append(v)
    return out


def latest_result(state):
    """(id, result) of the newest live-trainer result (ids end with a millisecond timestamp), or None."""
    res = _results(state)
    if not res:
        return None
    r = max(res, key=lambda x: str(x["id"]).rsplit("-", 1)[-1])
    return r["id"], r


def _weak_notes(res, limit=3):
    bad = [n for n in res.get("notes", []) if n.get("voiced", 0) >= 20 and n.get("onPitch", 100) < 60]
    bad.sort(key=lambda n: n["onPitch"])
    return bad[:limit]


def _fmt_note(n):
    a = n.get("avgCents")
    d = "" if a is None else (", flat" if a < 0 else ", sharp") + f" by about {abs(a)} cents"
    return f"{n.get('note', '?')} ({n['onPitch']}% on pitch{d})"


def summarize_session(state):
    lines = []
    for r in _results(state)[:6]:
        stab = r.get("stability")
        s = (f'- "{r.get("exercise", "exercise")}": accuracy {r["accuracy"]:.0f}%, '
             f'singing detected {r.get("voicedPct", 0):.0f}% of the time, overall {r.get("bias", 0):+.0f} cents')
        if stab is not None:
            s += f", note steadiness about {stab:.0f} cents"
        weak = _weak_notes(r)
        if weak:
            s += "; weakest notes: " + "; ".join(_fmt_note(n) for n in weak)
        lines.append(s)
    ll = state.get("sp_live_lyr") if hasattr(state, "get") else None
    if isinstance(ll, dict) and isinstance(ll.get("cmp"), dict) and ll["cmp"].get("accuracy") is not None:
        missed = ", ".join(ll["cmp"].get("missed", [])[:10]) or "none"
        lines.append(f'- Lyric check of the latest Song Practice run ("{ll.get("song", "song")}"): {ll["cmp"]["accuracy"]:.0f}% of the words '
                     f"were heard by Whisper (it can mishear sung words); missed or unclear: {missed}")
    va = state.get("va") if hasattr(state, "get") else None
    if isinstance(va, dict) and "low" in va:
        acc = va.get("accuracy")
        lines.append(f"- Voice analysis: accuracy {'n/a' if acc is None else f'{acc:.0f}%'}, stability {va.get('stability_label')}, "
                     f"range {midi_name(va['low'])} to {midi_name(va['high'])}")
    vc = state.get("vc") if hasattr(state, "get") else None
    if isinstance(vc, dict) and "type" in vc:
        lines.append(f"- Voice type estimate: {vc['type']}, range {midi_name(vc['low'])} to {midi_name(vc['high'])}")
    if not lines:
        return "Results from this visit: none yet. Nothing is stored after the visit ends."
    return "Results from THIS visit only (nothing is stored after it ends):\n" + "\n".join(lines)


def quick_tip(res):
    """Instant, rule-based tip (no AI call) shown right after a run."""
    acc = res["accuracy"]
    name = res.get("exercise", "that run")
    if acc >= 85:
        first = f"Great run on {name}: {acc:.0f}% on pitch."
    elif acc >= 60:
        first = f"Good effort on {name}: {acc:.0f}% on pitch, with room to tighten up."
    else:
        first = f"{name} was tough this time ({acc:.0f}% on pitch), which is normal while learning."
    weak = _weak_notes(res)
    if weak:
        flat = [n for n in weak if (n.get("avgCents") or 0) < 0]
        sharp = [n for n in weak if (n.get("avgCents") or 0) > 0]
        second = "Trouble spots: " + ", ".join(n.get("note", "?") for n in weak) + "."
        if len(flat) >= len(sharp) and flat:
            third = "You were mostly flat there, so imagine the note lifting slightly as you start it."
        elif sharp:
            third = "You were mostly sharp there, so relax your throat and aim a touch lower."
        else:
            third = "Try those notes slowly, one at a time."
        return f"{first} {second} {third}"
    return first + (" Try again at a faster tempo or a higher difficulty." if acc >= 85 else " Try it again a little slower.")
