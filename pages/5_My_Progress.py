import sys
from pathlib import Path
_root = str(Path(__file__).parent.parent)
if _root not in sys.path:
    sys.path.append(_root)

import pandas as pd
import streamlit as st

import db
from shared import setup, fmt_duration

setup("My Progress")
db.init_db()
st.caption("Your practice during this visit. It is kept only while this tab is open: closing or refreshing the page starts fresh.")

s = db.get_stats()
c1, c2, c3 = st.columns(3)
c1.metric("Results this visit", s["sessions"])
c2.metric("Logged practice time", fmt_duration(s["seconds"]) if s["seconds"] else "0 min")
vt = db.latest_voice_type()
c3.metric("Latest voice type", f"{vt} (estimated)" if vt else "—")
rng = db.latest_range()
if rng:
    st.write(f"**Last detected vocal range:** {rng[0]} – {rng[1]}")

rows = db.all_sessions()
if not rows:
    st.info("No results yet. Try Voice Analysis, the Voice Classifier, Vocal Exercises or Song Practice, "
            "and your results will appear here.")
    st.stop()

df = pd.DataFrame(rows)
acc = df.dropna(subset=["accuracy"]).sort_values("id")
if len(acc) >= 2:
    st.markdown("#### Pitch accuracy over this visit")
    st.line_chart(acc.assign(Run=range(1, len(acc) + 1)).set_index("Run")["accuracy"])
    st.caption("Each point is one result, in the order you sang them.")

st.markdown("#### Results this visit")
show = pd.DataFrame({
    "Time": df["created_at"].str[11:16],
    "Activity": df["kind"],
    "Accuracy": df["accuracy"].map(lambda v: f"{v:.0f}%" if pd.notna(v) else "—"),
    "Stability": df["stability"].fillna("—"),
    "Range": [f"{a} – {b}" if a else "—" for a, b in zip(df["low_note"], df["high_note"])],
    "Voice type": df["voice_type"].fillna("—"),
})
st.dataframe(show, use_container_width=True, hide_index=True)
st.download_button("Download my history (CSV)", db.to_csv(), file_name="harmonaiz_history.csv", mime="text/csv")