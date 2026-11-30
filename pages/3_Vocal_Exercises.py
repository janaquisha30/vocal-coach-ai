import hashlib
import json
import sys
from pathlib import Path
_root = str(Path(__file__).parent.parent)
if _root not in sys.path:
    sys.path.append(_root)

import pandas as pd
import streamlit as st

import ai
import audio_utils as au
import db
from shared import setup, audio_source, b64
from trainer import pitch_trainer

setup("Vocal Exercises")
db.init_db()

EX = ["Vocal Warm-ups", "Pitch Matching", "Vocal Scales", "Sustained Notes", "High-Note Practice", "Low-Note Practice"]
TOL = {"Beginner": 75, "Intermediate": 50, "Advanced": 30}
COACH_LOGO = Path(__file__).parent.parent / "assets" / "coach_logo.png"
AVATAR = str(COACH_LOGO) if COACH_LOGO.exists() else None
EX_SYSTEM = """You are the AI Vocal Coach inside HarmonAIz. The user is on the Vocal Exercises page. Below are the exercise they
chose and, when available, the results of their latest run. Pitch is measured from the microphone with signal processing (not AI);
cents are relative to the target note (100 cents = one semitone), negative = flat, positive = sharp. "Accuracy" is the share of
singing within the tolerance of the target. Explain in plain, friendly language, stay under about 150 words unless asked for more,
never invent data, and suggest one concrete exercise or tip when it helps. Never push the voice: comfortable volume, no strain.
You are not a doctor: if the user mentions pain, persistent hoarseness or voice loss, advise rest and a voice professional.

Exercise and results:
{facts}"""
Q_RESULT = ["Explain my results", "How do I fix my weakest notes?", "How can I hold notes more steadily?", "What should I practice next?"]
Q_START = ["How do I do this exercise?", "How should I breathe while singing?", "What if I can't reach the note?", "How long should I practice?"]
Q_WARMUP = ["How do I do a lip trill?", "Why do I need to warm up?", "How long should I warm up?", "What should I avoid when warming up?"]

choice = st.selectbox("Exercise", EX)
level = st.select_slider("Difficulty", ["Beginner", "Intermediate", "Advanced"])


def stability_label(c):
    return "n/a" if c is None else "Excellent" if c < 25 else "Good" if c < 45 else "Fair" if c < 70 else "Needs practice"


def log_practice(kind, key):
    mins = st.number_input("Minutes practiced", 1, 60, 5, key=f"{key}_min")
    if st.button("Log this practice", key=f"{key}_log"):
        db.add_session(kind, mins * 60, None, None, None, None, None, {})
        st.success("Logged.")


def seq(items, gap=0.6, lead=3.0):
    t, out = lead, []
    for midi, dur, text in items:
        out.append({"start": round(t, 2), "dur": dur, "midi": midi, "text": text})
        t += dur + gap
    return out


def cents_text(v):
    return "n/a" if v is None else f"{v:+.0f} cents"


# ---------- Coach context ----------
def exercise_facts(notes=None, allow_oct=None, live=None, lab=None, fb=None):
    lines = [f"- Exercise: {choice} ({level}, tolerance ±{TOL[level]} cents)"]
    if notes:
        names = list(dict.fromkeys(au.note_name(n["midi"]) for n in notes))
        lines.append(f"- Target notes: {', '.join(names)}")
        lines.append(f"- Octave: {'any octave accepted' if allow_oct else 'exact octave required'}")
    vc = st.session_state.get("vc")
    if isinstance(vc, dict) and "type" in vc:
        lines.append(f"- Voice type estimate from the Voice Classifier: {vc['type']}")
    if live:
        stab = live.get("stability")
        lines.append(f"- Latest live run: accuracy {live['accuracy']:.0f}%, stability {lab}"
                     + (f" (about {stab:.0f} cents of wobble)" if stab is not None else "")
                     + f", singing detected {live['voicedPct']:.0f}% of the time, overall tendency {cents_text(live.get('bias'))}")
        per = [f"{n['note']}: {n['onPitch']}% on pitch, average {cents_text(n.get('avgCents'))}" for n in live["notes"]]
        if per:
            lines.append("- Per note: " + "; ".join(per))
    if fb:
        lines.append(f"- Latest recorded check: accuracy {fb['accuracy']:.0f}%, stability {fb['stability_label']}"
                     f" (about {fb['stability_cents']:.0f} cents of wobble), overall tendency {cents_text(fb.get('bias'))}")
    if not live and not fb:
        lines.append("- No result yet for this exercise.")
    return "\n".join(lines)


def coach_card(facts, sig, questions):
    """Same coach card as Voice Analysis. A new exercise or a new result starts a fresh conversation."""
    if st.session_state.get("ex_sig") != sig:
        st.session_state["ex_sig"] = sig
        st.session_state["ex_chat"] = []
    with st.container(key="va_coach"):
        st.markdown(f'<div class="coach-card-head"><img src="{b64("coach_logo.png")}" alt="">'
                    '<div class="t">Ask your AI Coach about this exercise</div></div>', unsafe_allow_html=True)
        if not ai.get_key():
            st.info(ai.missing_key_message())
            pasted = st.text_input(ai.key_label(), type="password", key="ex_key_input")
            if pasted:
                st.session_state["pasted_key"] = pasted
                st.rerun()
            return
        chat = st.session_state.setdefault("ex_chat", [])
        question = None
        for row in range(0, len(questions), 2):
            cols = st.columns(2)
            for col, i in zip(cols, range(row, row + 2)):
                if col.button(questions[i], key=f"ex_q{i}", use_container_width=True):
                    question = questions[i]

        box = st.container()
        with box:
            for m in chat:
                with st.chat_message(m["role"], avatar=AVATAR if m["role"] == "assistant" else None):
                    st.markdown(m["content"])

        with st.form("ex_form", clear_on_submit=True, border=False):
            f1, f2 = st.columns([5, 1.2], vertical_alignment="bottom")
            typed = f1.text_input("Your question", placeholder="Ask anything about this exercise…", label_visibility="collapsed")
            sent = f2.form_submit_button("Send", use_container_width=True)
        if sent and typed.strip():
            question = typed.strip()

        if question:
            chat.append({"role": "user", "content": question})
            msgs = chat[-20:]
            while msgs and msgs[0]["role"] != "user":
                msgs = msgs[1:]
            reply = None
            with box:
                with st.chat_message("user"):
                    st.markdown(question)
                with st.chat_message("assistant", avatar=AVATAR):
                    try:
                        reply = st.write_stream(ai.stream(EX_SYSTEM.format(facts=facts), msgs, max_tokens=600))
                    except Exception as e:  # network, rate limit, bad key...
                        if ai.is_auth_error(e):
                            st.error("The key was rejected. Check it and try again.")
                            st.session_state.pop("pasted_key", None)
                        else:
                            st.error(ai.friendly_error(e))
            if reply:
                chat.append({"role": "assistant", "content": reply})
            else:
                chat.pop()

        if chat and st.button("New chat", key="ex_clear"):
            st.session_state["ex_chat"] = []
            st.rerun()
        st.caption("AI can make mistakes and is not medical advice. Your messages are sent to an online AI service; "
                   "nothing is stored after your visit.")
    st.markdown('<div style="height:90px"></div>', unsafe_allow_html=True)   # keeps the floating coach button off the last controls


if choice == "Vocal Warm-ups":
    st.markdown("**5-minute warm-up** (comfortable volume, never strain):\n"
                "1. Relaxed breathing, 4 counts in / 6 counts out – 1 min\n"
                "2. Gentle humming on one note – 1 min\n"
                "3. Lip trills sliding up and down – 1 min\n"
                "4. Soft 'siren' on 'ng' from low to high and back – 1 min\n"
                "5. Easy 5-note scale on 'ah' – 1 min")
    log_practice("Vocal Warm-up", "wu")
    coach_card(f"- Exercise: Vocal Warm-ups (a 5-minute routine: relaxed breathing, humming, lip trills, 'ng' siren, easy 5-note scale)\n"
               "- No pitch result: warm-ups are not scored.", ("warmup",), Q_WARMUP)
    st.stop()

# ---------- Build the exercise ----------
if choice == "Vocal Scales":
    names = [au.note_name(m) for m in range(48, 73)]
    target = au.name_to_midi(st.selectbox("Starting note", names, index=names.index("C4")))
    steps, syl = [0, 2, 4, 5, 7, 5, 4, 2, 0], ["Do", "Re", "Mi", "Fa", "Sol", "Fa", "Mi", "Re", "Do"]
    notes = seq([(target + s, 1.4, f"{t}  ({au.note_name(target + s)})") for s, t in zip(steps, syl)], gap=0.2)
else:
    if choice in ("Pitch Matching", "Sustained Notes"):
        pool = [60, 62, 64, 67] if level == "Beginner" else list(range(48, 73))
    elif choice == "High-Note Practice":
        pool = list(range(64, 85))
    else:
        pool = list(range(40, 60))
    names = [au.note_name(m) for m in pool]
    target = au.name_to_midi(st.selectbox("Target note", names))
    tn = au.note_name(target)
    if choice == "Pitch Matching":
        notes = seq([(target, 3.0, f"Sing {tn} on 'ah'")] * 3, gap=1.5)
    elif choice == "Sustained Notes":
        notes = seq([(target, 6.0 if level == "Beginner" else 10.0, f"Hold {tn} steady")])
    elif choice == "High-Note Practice":
        notes = seq([(target - 4, 2.0, "Warm up"), (target - 2, 2.0, "Reach up"), (target, 5.0, f"Hold the high {tn}")])
    else:
        notes = seq([(target + 4, 2.0, "Warm up"), (target + 2, 2.0, "Settle down"), (target, 5.0, f"Hold the low {tn}")])

allow_oct = st.checkbox("Allow singing in a different octave", True,
                        help="Most people sing a note an octave higher or lower. Leave on unless you want the exact octave.")
base = {"title": choice, "tolerance": TOL[level], "allowOctave": allow_oct, "lead": 3.0, "notes": notes}
digest = hashlib.md5(json.dumps(base, sort_keys=True).encode()).hexdigest()[:10]
cfg = {**base, "id": digest}

st.caption("Press play and allow the microphone. Follow the bars; the circle is your voice. "
           "Pop-ups tell you to go higher or lower in real time.")
res = pitch_trainer(cfg, key=f"trainer_{digest}")

# ---------- Results ----------
lab = None
if res:
    lab = stability_label(res.get("stability"))
    st.subheader("Your results")
    c1, c2, c3 = st.columns(3)
    c1.metric("Pitch accuracy", f"{res['accuracy']:.0f}%")
    c2.metric("Pitch stability", lab)
    c3.metric("Time singing", f"{res['voicedPct']:.0f}%")
    df = pd.DataFrame([{"Note": n["note"], "On pitch": f"{n['onPitch']}%", "Singing detected": f"{n['voiced']}%",
                        "Average error": "—" if n["avgCents"] is None else f"{n['avgCents']:+d} cents"} for n in res["notes"]])
    st.dataframe(df, use_container_width=True, hide_index=True)
    st.write(au.feedback({"accuracy": res["accuracy"], "bias": res["bias"], "stability_label": lab}))
    db.add_session(f"Vocal Exercises: {choice}", res.get("duration", 0), res["accuracy"], None if lab == "n/a" else lab,
                   key=res["id"])     # key: the live result stays on screen across reruns, save it once

# ---------- Fallback: record first, then check ----------
# The checked result is kept in session state, so it stays on screen while you chat with the coach.
fb = None
if choice != "Vocal Scales":
    with st.expander("Live mode not working? Record first, then check"):
        st.audio(au.make_tone_wav(target, 3.0), format="audio/wav")
        source = audio_source("ex", "Sing the note")
        if source is not None and st.button("Check my pitch", type="primary"):
            try:
                y, sr = au.load_audio(source)
                r2 = au.analyze_recording(y, sr)
            except Exception as e:
                r2 = None
                st.error(f"Could not read this audio: {e}")
            if r2 is None:
                st.warning("Not enough singing detected. Try again closer to the microphone in a quiet room.")
                st.session_state.pop("ex_fb", None)
            else:
                r2["accuracy"], r2["bias"] = au.accuracy_vs_reference(r2["midi"], target, TOL[level], allow_oct)
                st.session_state["ex_fb"] = {"choice": choice, "target": target, "n": st.session_state.get("ex_fb_n", 0) + 1, "res": r2}
                st.session_state["ex_fb_n"] = st.session_state["ex_fb"]["n"]
                db.add_session(f"Vocal Exercises: {choice} (recorded)", len(y) / sr, r2["accuracy"], r2["stability_label"],
                               au.note_name(r2["low"]), au.note_name(r2["high"]))
        saved = st.session_state.get("ex_fb")
        if saved and saved["choice"] == choice and saved["target"] == target:
            fb = saved["res"]
            m1, m2 = st.columns(2)
            m1.metric("Pitch accuracy", f"{fb['accuracy']:.0f}%")
            m2.metric("Pitch stability", fb["stability_label"])
            st.write(au.feedback(fb))
            st.pyplot(au.plot_pitch(fb["times"], fb["midi"], target))

# ---------- Ask the AI Coach about this exercise ----------
has_result = bool(res or fb)
coach_card(exercise_facts(notes, allow_oct, res, lab, fb),
           (choice, res["id"] if res else None, st.session_state.get("ex_fb", {}).get("n") if fb else None),
           Q_RESULT if has_result else Q_START)