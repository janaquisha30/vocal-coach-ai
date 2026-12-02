import sys
from pathlib import Path
_root = str(Path(__file__).parent.parent)
if _root not in sys.path:
    sys.path.append(_root)

import streamlit as st

import ai
import coach
import db
from shared import setup

setup("AI Vocal Coach")
db.init_db()
st.markdown("""<div class="coach-intro">
<p class="lead">Ask about technique, your results, or what to practice next.</p>
<div class="chips"><span>Warm-ups</span><span>Pitch accuracy</span><span>Breath support</span><span>Vocal range</span><span>Practice plans</span></div>
</div>""", unsafe_allow_html=True)

if not ai.get_key():
    st.info(ai.missing_key_message())
    pasted = st.text_input(ai.key_label(), type="password")
    if pasted:
        st.session_state["pasted_key"] = pasted
        st.rerun()
    st.stop()

with st.container(key="coach_ctx"):
    coach.share_toggle("Include my results from this visit as context", "coach_share_page")
    st.caption("A short summary of what you have practiced during this visit is shared with the AI so its advice fits you. "
               "Nothing is kept after you close the tab. This is the same conversation as the floating coach button on the other pages.")
st.markdown('<div class="fine-print">AI can make mistakes and is not medical advice. '
            'Your messages are sent to an online AI service to write replies.</div>', unsafe_allow_html=True)

coach.render_page()
