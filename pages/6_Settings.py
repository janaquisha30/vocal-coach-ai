import sys
from pathlib import Path
sys.path.append(str(Path(__file__).parent.parent))

import streamlit as st

import db
from shared import setup

setup("Settings")
db.init_db()

st.subheader("Clear history")
st.write("Deletes all locally saved sessions. This cannot be undone.")
ok = st.checkbox("I understand")
if st.button("Clear History", disabled=not ok):
    db.clear_history()
    st.success("History cleared.")
