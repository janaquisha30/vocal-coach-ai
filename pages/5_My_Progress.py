import sys
from pathlib import Path
sys.path.append(str(Path(__file__).parent.parent))

import pandas as pd
import streamlit as st

import db
from shared import setup, fmt_duration, fmt_date

setup("My Progress")
db.init_db()
st.caption("Local Practice History · stored on this application installation")

s = db.get_stats()
c1, c2, c3 = st.columns(3)
c1.metric("Total sessions", s["sessions"])
c2.metric("Practice duration", fmt_duration(s["seconds"]) if s["sessions"] else "0 min")
vt = db.latest_voice_type()
c3.metric("Latest voice type", f"{vt} (estimated)" if vt else "—")
rng = db.latest_range()
if rng:
    st.write(f"**Last detected vocal range:** {rng[0]} – {rng[1]}")

rows = db.all_sessions()
if not rows:
    st.info("No saved sessions yet. Save a result from any feature to see it here.")
    st.stop()

df = pd.DataFrame(rows)
acc = df.dropna(subset=["accuracy"]).sort_values("created_at")
if len(acc) >= 2:
    st.markdown("#### Pitch accuracy over time")
    st.line_chart(acc.set_index("created_at")["accuracy"])
st.markdown("#### Recent sessions")
show = pd.DataFrame({
    "Activity": df["kind"],
    "Date": df["created_at"].map(fmt_date),
    "Accuracy": df["accuracy"].map(lambda v: f"{v:.0f}%" if pd.notna(v) else "—"),
    "Stability": df["stability"].fillna("—"),
    "Voice type": df["voice_type"].fillna("—"),
})
st.dataframe(show, use_container_width=True, hide_index=True)
