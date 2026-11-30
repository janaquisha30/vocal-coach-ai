import sys
from pathlib import Path
_root = str(Path(__file__).parent.parent)
if _root not in sys.path:
    sys.path.append(_root)

import streamlit as st

import ai
import coach_logic as cl
import db
from shared import setup, fmt_duration

setup("AI Vocal Coach")
db.init_db()
st.markdown("""<div class="coach-intro">
<p class="lead">Ask about technique, your results, or what to practice next.</p>
<div class="chips"><span>Warm-ups</span><span>Pitch accuracy</span><span>Breath support</span><span>Vocal range</span><span>Practice plans</span></div>
</div>""", unsafe_allow_html=True)

SYSTEM = """You are the AI Vocal Coach inside HarmonAIz, a singing-practice app.
Give clear, friendly, practical advice on singing technique, warm-ups, pitch accuracy, breath support, range and practice routines.
Keep answers short (under about 200 words) unless the user asks for more, and suggest one concrete next exercise when it helps.
HarmonAIz features you can point to: Voice Analysis, Voice Classifier, Vocal Exercises (warm-ups, pitch matching, scales, sustained notes, high/low notes), Song Practice, My Progress.
History only covers the current visit (it is not saved afterwards), so talk about progress "so far today", never about past days or weeks.
Use the user's results from this visit (listed below) only when relevant, and never invent results that are not listed. Pitch accuracy needs a reference note; the voice type is only a rule-based estimate, not a professional assessment.
You are not a doctor. If the user mentions pain, persistent hoarseness or voice loss, advise resting the voice and seeing a doctor or voice professional.

{history}"""


def history_context():
    """Practice log of THIS visit (kept in the browser tab only), oldest first, plus a simple accuracy trend."""
    s = db.get_stats()
    if not s["sessions"]:
        return "Practice log for this visit: nothing yet (the user has just started)."
    rows = list(reversed(db.all_sessions()))
    lines = [f"Practice log for THIS visit only: {s['sessions']} results" +
             (f", {fmt_duration(s['seconds'])} of logged practice" if s["seconds"] else "") + "."]
    accs = [r["accuracy"] for r in rows if r["accuracy"] is not None]
    if len(accs) >= 2:
        lines.append(f"Pitch accuracy went from {accs[0]:.0f}% (first result) to {accs[-1]:.0f}% (latest), average {sum(accs) / len(accs):.0f}%.")
    vt, rng = db.latest_voice_type(), db.latest_range()
    if vt:
        lines.append(f"Latest estimated voice type: {vt}.")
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


if not ai.get_key():
    st.info(ai.missing_key_message())
    pasted = st.text_input(ai.key_label(), type="password")
    if pasted:
        st.session_state["pasted_key"] = pasted
        st.rerun()
    st.stop()

with st.container(key="coach_ctx"):
    use_history = st.toggle("Include my results from this visit as context", value=True)
    st.caption("A short summary of what you have practiced during this visit is shared with the AI so its advice fits you. Nothing is kept after you close the tab.")
st.markdown('<div class="fine-print">AI can make mistakes and is not medical advice. '
            'Your messages are sent to an online AI service to write replies.</div>', unsafe_allow_html=True)

if "chat" not in st.session_state:
    st.session_state.chat = []


def stream_reply(messages):
    ctx = (history_context() + "\n" + cl.summarize_session(st.session_state)) if use_history else "Results: not shared by the user."
    system = SYSTEM.format(history=ctx)
    yield from ai.stream(system, messages, max_tokens=700)


for m in st.session_state.chat:
    with st.chat_message(m["role"]):
        st.markdown(m["content"])

if not st.session_state.chat:
    st.markdown('<p class="try-label">Try asking</p>', unsafe_allow_html=True)
    cols = st.columns(3)
    for col, q in zip(cols, ["How should I warm up my voice?", "Why do I sing flat?", "What should I practice next?"]):
        if col.button(q, use_container_width=True):
            st.session_state["pending"] = q
            st.rerun()

prompt = st.chat_input("Ask your vocal coach")
if prompt is None:
    prompt = st.session_state.pop("pending", None)

if prompt:
    st.session_state.chat.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)
    msgs = st.session_state.chat[-20:]
    while msgs and msgs[0]["role"] != "user":
        msgs = msgs[1:]
    reply = None
    with st.chat_message("assistant"):
        ph = st.empty()
        ph.caption("Thinking…")
        try:
            reply = st.write_stream(ai.with_placeholder(stream_reply(msgs), ph))
        except Exception as e:
            if ai.is_auth_error(e):
                st.error("The key was rejected. Check it and try again.")
                st.session_state.pop("pasted_key", None)
            else:
                st.error(ai.friendly_error(e))
    if reply:
        st.session_state.chat.append({"role": "assistant", "content": reply})
    else:
        st.session_state.chat.pop()

if st.session_state.chat and st.button("Clear chat"):
    st.session_state.chat = []
    st.rerun()