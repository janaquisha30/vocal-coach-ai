import sys
from pathlib import Path
_root = str(Path(__file__).parent.parent)
if _root not in sys.path:
    sys.path.append(_root)

import streamlit as st

from shared import setup

setup("Help / About")
st.subheader("How to use HarmonAIz")
st.markdown("1. Start with **Voice Analysis** to see your pitch, stability and vocal range.\n"
            "2. Use the **Voice Classifier** for an estimated voice type.\n"
            "3. Practice with **Vocal Exercises** (live pitch guide), then try **Song Practice**.\n"
            "4. Your results are saved automatically while you practice. See them in **My Progress**.\n"
            "5. Ask the **AI Vocal Coach** for tips, using your own results if you allow it.")
st.subheader("About")
st.markdown("HarmonAIz analyzes your singing with Python and librosa. Pitch detection is digital signal processing, "
            "not machine learning, and voice type is a **rule-based estimate**, not a professional assessment.\n\n"
            "There is no login. Your results are kept only for this visit, in this browser tab: when you close or refresh the "
            "page they are gone, and nothing is saved on the computer. You can download them as a CSV from My Progress.")