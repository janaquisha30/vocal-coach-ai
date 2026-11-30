"""Pure helpers for the floating AI Coach. No Streamlit imports, so they are easy to test."""
_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def midi_name(m):
    m = int(round(m))
    return f"{_NAMES[m % 12]}{m // 12 - 1}"


SYSTEM = """You are the AI Vocal Coach inside HarmonAIz, a singing-practice app. The user is on the "{page}" page.
Give clear, friendly, practical advice on technique, warm-ups, pitch accuracy, breath support, range and practice routines.
Keep answers short (under about 150 words) unless asked for more, and suggest one concrete next step when it helps.
You can point to these features: Voice Analysis, Voice Classifier, Vocal Exercises (live pitch guide), Song Practice, AI Coach.
Use the results below only when relevant and never invent results. In cents, negative means flat and positive means sharp.
Voice type is only an estimate, not a professional assessment. You are not a doctor: if the user mentions pain,
persistent hoarseness or voice loss, advise resting the voice and seeing a doctor or voice professional.

{session}"""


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
