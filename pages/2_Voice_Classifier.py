import sys
from pathlib import Path
sys.path.append(str(Path(__file__).parent.parent))

import hashlib

import streamlit as st

import ai
import audio_utils as au
import db
from shared import setup, audio_source, b64

setup("Voice Type Classifier")
db.init_db()
st.caption("Estimates your voice type (Soprano, Mezzo-soprano, Alto, Tenor, Baritone or Bass) from your comfortable singing range.")

COACH_LOGO = Path(__file__).parent.parent / "assets" / "coach_logo.png"
AVATAR = str(COACH_LOGO) if COACH_LOGO.exists() else None
MAX_SECONDS = 60      # longer recordings are cut here: pitch tracking is slow on long files
QUESTIONS = ["Explain my voice type", "Why did I get this result?",
             "What songs suit my voice type?", "How can I safely extend my range?"]
VC_SYSTEM = """You are the AI Vocal Coach inside HarmonAIz. The user just ran the Voice Classifier and the results are below.
The range was measured with signal processing (not AI) and the voice type is a rule-based estimate: the middle of the detected
range is compared with the typical range of each voice type. It is NOT a professional assessment. Explain in plain, friendly
language, stay under about 150 words unless asked for more, never invent data, and suggest one concrete exercise or song style
when it helps. Remind the user that voice type can change with training and age, that tessitura (where the voice is most
comfortable), register transitions and tone quality matter too, and that a voice teacher can confirm it.
You are not a doctor: if the user mentions pain, persistent hoarseness or voice loss, advise rest and a voice professional.

Voice Classifier results:
{facts}"""

GROUPS = {"Female voice (Soprano, Mezzo-soprano, Alto)": "Female",
          "Male voice (Tenor, Baritone, Bass)": "Male",
          "Not sure (compare all types)": None}


class _Bytes:
    """Lets au.load_audio read plain bytes (it only needs .getvalue())."""
    def __init__(self, data):
        self._data = data

    def getvalue(self):
        return self._data


@st.cache_data(show_spinner=False, max_entries=8)
def analyze_bytes(data):
    """Range analysis of one recording, cached on the audio bytes (pressing the button again is instant).
    Returns None when too little singing is found. Raises if the file cannot be read (errors are not cached)."""
    y, sr = au.load_audio(_Bytes(data))
    truncated = len(y) > MAX_SECONDS * sr
    if truncated:
        y = y[:int(MAX_SECONDS * sr)]
    res = au.analyze_recording(y, sr)
    if res is not None:
        res["duration"] = len(y) / sr
        res["truncated"] = truncated
    return res


def result_facts(r):
    lines = [f"- Compared against: {r['group_label']}",
             f"- Estimated voice type: {r['type']} ({r['confidence']} match)",
             f"- Detected range: {au.note_name(r['low'])} to {au.note_name(r['high'])} "
             f"({(r['high'] - r['low']):.0f} semitones, about {(r['high'] - r['low']) / 12:.1f} octaves)"]
    if r.get("runner_up"):
        lines.append(f"- Next closest type: {r['runner_up']}")
    if r.get("typical"):
        lines.append(f"- Typical {r['type']} range: {au.note_name(r['typical'][0])} to {au.note_name(r['typical'][1])}")
    lines += [f"- Why: {r['why']}",
              f"- Singing detected in {r['voiced_ratio'] * 100:.0f}% of the recording, length {r.get('duration', 0):.0f} s",
              f"- Pitch stability: {r['stability_label']}"]
    return "\n".join(lines)


st.markdown("**Guided test:** sing comfortably, never forcing your voice. Slide or step from your **lowest comfortable note** "
            "up through the middle to your **highest comfortable note** in one recording (about 10–20 seconds).")

choice = st.radio("Which voice should I compare you with?", list(GROUPS), horizontal=True,
                  help="Female and male voices cover different pitch ranges, so picking the closer group gives a more accurate "
                       "result. It only chooses which voice types to compare, nothing else. If you are unsure, pick "
                       "'Not sure' and all six types are compared.")
group = GROUPS[choice]

source = audio_source("vc", "Sing low → middle → high")
data = source.getvalue() if source is not None else None
if source is not None and not data:
    st.warning("That audio file is empty. Record again or choose another file.")
    data = None
sig = hashlib.md5(data).hexdigest() if data else None      # identifies "this recording", to spot a changed one

# Nothing recorded and nothing analyzed yet: wait. (An existing result stays visible if the recording is cleared.)
if sig is None and not st.session_state.get("vc"):
    st.info("Record or upload audio to begin.")
    st.stop()

if st.button("Estimate my voice type", type="primary", disabled=sig is None):
    try:
        with st.spinner("Analyzing…"):
            res = analyze_bytes(data)
    except Exception as e:
        st.session_state.pop("vc", None)
        st.error(f"Could not read this audio ({e}). Try a WAV file, or record again.")
    else:
        if res is None:
            st.session_state.pop("vc", None)
            st.warning("Not enough singing detected. Try again closer to the microphone in a quiet room.")
        else:
            res = dict(res)                       # the cached copy must not be modified
            res["sig"] = sig
            st.session_state["vc"] = res
            vt = au.classify_voice(res["low"], res["high"], group)
            # key: pressing the button twice on the same recording saves one history row, not two
            db.add_session("Voice Classifier", res["duration"], None, res["stability_label"], au.note_name(res["low"]),
                           au.note_name(res["high"]), vt["type"] if vt["confidence"] != "low" else None,
                           key=f"vc-{sig}")
            st.session_state["vc_chat"] = []      # a new result starts a fresh conversation

res = st.session_state.get("vc")
if res:
    # The type is recomputed from the saved range, so changing the choice above updates the result without re-recording.
    res.update(au.classify_voice(res["low"], res["high"], group))
    res["group_label"] = choice
    # Keep My Progress in step when the choice above changes the type without re-recording.
    db.set_last_voice_type("Voice Classifier", res["type"] if res["confidence"] != "low" else None)
    if st.session_state.get("vc_sig") != (group, res["type"]):
        st.session_state["vc_sig"] = (group, res["type"])
        st.session_state["vc_chat"] = []
    low_n, high_n = au.note_name(res["low"]), au.note_name(res["high"])

    # ---------- Results ----------
    if sig is not None and res.get("sig") != sig:
        st.warning("You changed the recording since this analysis. Press **Estimate my voice type** to update the result.")
    if res.get("truncated"):
        st.caption(f"Only the first {MAX_SECONDS} seconds of this recording were analyzed.")
    with st.container(border=True):
        st.markdown("<p class='muted' style='text-align:center'>Your estimated voice type</p>", unsafe_allow_html=True)
        st.markdown(f"<p class='bigtype'>{res['type']}</p>", unsafe_allow_html=True)
        st.caption(res["why"])
        st.markdown(f"#### Estimated vocal range: {low_n} – {high_n}")
        left = max(0, (res["low"] - 36) / 48 * 100)
        width = max(1, min(100 - left, (res["high"] - res["low"]) / 48 * 100))
        typical = ""
        if res["typical"]:
            tl, th = res["typical"]
            typical = (f'<div class="rangebar" style="height:8px;margin-top:2px"><div class="rangefill" style="height:8px;'
                       f'background:#34d399;left:{(tl - 36) / 48 * 100:.1f}%;width:{(th - tl) / 48 * 100:.1f}%"></div></div>')
        st.markdown(f'<div class="rangebar"><div class="rangefill" style="left:{left:.1f}%;width:{width:.1f}%"></div></div>{typical}'
                    '<div style="display:flex;justify-content:space-between" class="tags"><span>C2</span><span>C6</span></div>',
                    unsafe_allow_html=True)
        if res["typical"]:
            st.caption(f"Purple: your detected range. Green: a typical {res['type']} range "
                       f"({au.note_name(res['typical'][0])} – {au.note_name(res['typical'][1])}).")
        st.markdown("**Recommended exercises**\n- Comfortable mid-range scales\n- Sustained-note exercises\n- Gentle range-extension exercises")
        st.caption("An estimated classification is not a professional voice assessment. Voice type also depends on "
                   "tessitura, register transitions and tone quality.")
    st.pyplot(au.plot_pitch(res["times"], res["midi"]))

    # ---------- Ask the AI Coach about this result ----------
    with st.container(key="va_coach"):
        st.markdown(f'<div class="coach-card-head"><img src="{b64("coach_logo.png")}" alt="">'
                    '<div class="t">Ask your AI Coach about your voice type</div></div>',
                    unsafe_allow_html=True)

        if not ai.get_key():
            st.info(ai.missing_key_message())
            pasted = st.text_input(ai.key_label(), type="password", key="vc_key_input")
            if pasted:
                st.session_state["pasted_key"] = pasted
                st.rerun()
        else:
            chat = st.session_state.setdefault("vc_chat", [])
            question = None
            for row in range(0, len(QUESTIONS), 2):
                cols = st.columns(2)
                for col, i in zip(cols, range(row, row + 2)):
                    if col.button(QUESTIONS[i], key=f"vc_q{i}", use_container_width=True):
                        question = QUESTIONS[i]

            box = st.container()
            with box:
                for m in chat:
                    with st.chat_message(m["role"], avatar=AVATAR if m["role"] == "assistant" else None):
                        st.markdown(m["content"])

            with st.form("vc_form", clear_on_submit=True, border=False):
                f1, f2 = st.columns([5, 1.2], vertical_alignment="bottom")
                typed = f1.text_input("Your question", placeholder="Ask anything about your voice type…",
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
                                ai.stream(VC_SYSTEM.format(facts=result_facts(res)), msgs, max_tokens=600))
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

            if chat and st.button("New chat", key="vc_clear"):
                st.session_state["vc_chat"] = []
                st.rerun()
            st.caption("AI can make mistakes and is not medical advice. Your messages are sent to an online AI service; "
                       "nothing is stored after your visit.")

    st.markdown('<div style="height:90px"></div>', unsafe_allow_html=True)   # keeps the floating coach button off the last controls