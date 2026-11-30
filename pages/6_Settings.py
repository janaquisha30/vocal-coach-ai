import sys
from pathlib import Path
_root = str(Path(__file__).parent.parent)
if _root not in sys.path:
    sys.path.append(_root)

import streamlit as st

import db
from shared import setup

setup("Settings")
db.init_db()

st.subheader("Clear this visit's history")
st.write("Removes the results saved during this visit from My Progress and from what the AI Coach can see. "
         "Nothing is stored after you close the tab anyway. This cannot be undone.")
ok = st.checkbox("I understand")
cleared = st.button("Clear history", disabled=not ok)
if cleared:
    db.clear_history()
    st.success("History cleared.")
st.caption(f"Results saved this visit: {db.get_stats()['sessions']}")