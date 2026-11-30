import sys
from pathlib import Path
_root = str(Path(__file__).parent.parent)
if _root not in sys.path:
    sys.path.append(_root)

import streamlit as st

import ai
import audio_utils as au
import db
from shared import setup, audio_source, b64

setup("Voice Analysis")
db.init_db()
st.caption("Record or upload your singing. HarmonAIz detects your pitch, stability and vocal range.")

COACH_LOGO = Path(__file__).parent.parent / "assets" / "coach_logo.png"
AVATAR = str(COACH_LOGO) if COACH_LOGO.exists() else None
QUESTIONS = ["Explain my results", "How can I sing more steadily?",
             "What does my vocal range mean?", "What should I practice next?"]
VA_SYSTEM = """You are the AI Vocal Coach inside HarmonAIz. The user just ran Voice Analysis and the results are below.
Pitch was measured with signal processing (not AI). Explain the results in plain, friendly language, stay under about 150 words
unless asked for more, never invent data, and suggest one concrete exercise when it helps.
Pitch stability is the average wobble (in cents, 100 = one semitone) inside held notes: lower is steadier.
In cents, negative means flat and positive means sharp. Accuracy only exists when a reference note was used.
You are not a doctor: if the user mentions pain, persistent hoarseness or voice loss, advise rest and a voice professional.

Voice Analysis results:
{facts}"""


def result_facts(r):
    mode = (f"matched a reference note ({au.note_name(r['ref_midi'])})" if r.get("ref_midi") is not None
            else "free singing (no reference note)")
    lines = [f"- Mode: {mode}",
             f"- Pitch accuracy: {'n/a' if r['accuracy'] is None else format(r['accuracy'], '.0f') + '%'}"]
    if r.get("bias") is not None:
        lines.append(f"- Overall tendency: {r['bias']:+.0f} cents")
    lines += [f"- Pitch stability: {r['stability_label']} (about {r['stability_cents']:.0f} cents of wobble in held notes)",
              f"- Vocal range detected: {au.note_name(r['low'])} to {au.note_name(r['high'])}",
              f"- Singing detected in {r['voiced_ratio'] * 100:.0f}% of the recording, length {r.get('duration', 0):.0f} s",
              f"- Notes detected: {', '.join(r['notes'][:24]) or 'none'}"]
    return "\n".join(lines)


with st.expander("How to record", expanded=False):
    st.markdown("1. Choose a mode below.\n2. Press the microphone and sing a short exercise or melody (5–15 seconds).\n"
                "3. Press stop, then **Analyze my singing**.")

mode = st.radio("What are you singing?", ["Free singing (no reference)", "Match a reference note"], horizontal=True)
ref_midi, ref_name, allow_oct = None, None, True
if mode.startswith("Match"):
    names = [au.note_name(m) for m in range(48, 85)]
    ref_name = st.selectbox("Reference note", names, index=names.index("C4"))
    ref_midi = au.name_to_midi(ref_name)
    st.audio(au.make_tone_wav(ref_midi), format="audio/wav")
    allow_oct = st.checkbox("Allow singing the note in a different octave", True)

source = audio_source("va", "Sing, then press stop")
if source is None:
    st.info("Record or upload audio to begin.")
    st.stop()

if st.button("Analyze my singing", type="primary"):
    with st.spinner("Analyzing your voice…"):
        try:
            y, sr = au.load_audio(source)
            res = au.analyze_recording(y, sr)
        except Exception as e:
            res = None
            st.error(f"Could not read this audio: {e}")
    if res is None:
        st.warning("I couldn't detect enough singing. Try again closer to the microphone in a quiet room.")
        st.session_state.pop("va", None)
    else:
        res["duration"] = len(y) / sr
        res["ref_midi"] = ref_midi
        res["accuracy"], res["bias"] = (au.accuracy_vs_reference(res["midi"], ref_midi, 50, allow_oct)
                                        if ref_midi is not None else (None, None))
        st.session_state["va"] = res
        db.add_session("Voice Analysis", res["duration"], res["accuracy"], res["stability_label"],
                       au.note_name(res["low"]), au.note_name(res["high"]))
        st.session_state["va_chat"] = []          # a new result starts a fresh conversation

res = st.session_state.get("va")
if res:
    low_n, high_n = au.note_name(res["low"]), au.note_name(res["high"])

    # ---------- Results ----------
    st.subheader("Your results")
    c1, c2, c3 = st.columns(3)
    c1.metric("Pitch accuracy", f"{res['accuracy']:.0f}%" if res["accuracy"] is not None else "N/A")
    c2.metric("Pitch stability", res["stability_label"])
    c3.metric("Vocal range", f"{low_n} – {high_n}")
    if res["accuracy"] is None:
        st.caption("Pitch accuracy needs a reference note. Free singing gives pitch, stability and range only.")

    if res["notes"]:
        chips = "".join(f"<span>{n}</span>" for n in res["notes"][:24])
        st.markdown(f'<p class="try-label">Detected notes</p><div class="note-chips">{chips}</div>', unsafe_allow_html=True)

    st.markdown('<p class="try-label" style="margin-top:14px">Pitch over time</p>', unsafe_allow_html=True)
    st.pyplot(au.plot_pitch(res["times"], res["midi"], res["ref_midi"]))

    with st.container(border=True):
        st.markdown("**Quick feedback**")
        st.write(au.feedback(res))

    # ---------- Ask the AI Coach about this result ----------
    with st.container(key="va_coach"):
        st.markdown(f'<div class="coach-card-head"><img src="{b64("coach_logo.png")}" alt="">'
                    '<div class="t">Ask your AI Coach about this result</div></div>',
                    unsafe_allow_html=True)

        if not ai.get_key():
            st.info(ai.missing_key_message())
            pasted = st.text_input(ai.key_label(), type="password", key="va_key_input")
            if pasted:
                st.session_state["pasted_key"] = pasted
                st.rerun()
        else:
            chat = st.session_state.setdefault("va_chat", [])
            question = None
            for row in range(0, len(QUESTIONS), 2):
                cols = st.columns(2)
                for col, i in zip(cols, range(row, row + 2)):
                    if col.button(QUESTIONS[i], key=f"va_q{i}", use_container_width=True):
                        question = QUESTIONS[i]

            box = st.container()
            with box:
                for m in chat:
                    with st.chat_message(m["role"], avatar=AVATAR if m["role"] == "assistant" else None):
                        st.markdown(m["content"])

            with st.form("va_form", clear_on_submit=True, border=False):
                f1, f2 = st.columns([5, 1.2], vertical_alignment="bottom")
                typed = f1.text_input("Your question", placeholder="Ask anything about this result…",
                                      label_visibility="collapsed")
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
                            reply = st.write_stream(
                                ai.stream(VA_SYSTEM.format(facts=result_facts(res)), msgs, max_tokens=600))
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

            if chat and st.button("New chat", key="va_clear"):
                st.session_state["va_chat"] = []
                st.rerun()
            st.caption("AI can make mistakes and is not medical advice. Your messages are sent to an online AI service; "
                       "nothing is stored after your visit.")

    st.markdown('<div style="height:90px"></div>', unsafe_allow_html=True)   # keeps the floating coach button off the last controls