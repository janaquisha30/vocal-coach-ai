import sys
from pathlib import Path
sys.path.append(str(Path(__file__).parent.parent))

import streamlit as st

from shared import setup

setup("Help / About")
st.subheader("How to use HarmonAIz")
st.markdown("1. Start with **Voice Analysis** to see your pitch, stability and vocal range.\n"
            "2. Use the **Voice Classifier** for an estimated voice type.\n"
            "3. Practice with **Vocal Exercises** (live pitch guide), then try **Song Practice**.\n"
            "4. Save results to see them in **My Progress**.\n"
            "5. Ask the **AI Vocal Coach** for tips, using your own results if you allow it.")
st.subheader("About")
st.markdown("HarmonAIz analyzes your singing with Python and librosa. Pitch detection is digital signal processing, "
            "not machine learning, and voice type is a **rule-based estimate**, not a professional assessment.\n\n"
            "There is no login. Results are stored only in a local SQLite file (`harmonaiz.db`) on this device.")
