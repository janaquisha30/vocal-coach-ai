import streamlit as st
import numpy as np
import pandas as pd
import time

# --- Page Configuration ---
st.set_page_config(
    page_title="AI Vocal Coach",
    page_icon="🎙️",
    layout="wide",
    initial_sidebar_state="expanded"
)

# --- Initialize Session State ---
if "analysis_ready" not in st.session_state:
    st.session_state.analysis_ready = False

# --- Sidebar: Session Controls & Settings ---
with st.sidebar:
    st.title("🎵 Vocal Studio")
    st.markdown("Configure your vocal settings.")
    
    vocal_range = st.selectbox(
        "Your Vocal Range",
        ["Soprano", "Mezzo-Soprano", "Alto", "Tenor", "Baritone", "Bass"]
    )
    
    focus_area = st.selectbox(
        "Analysis Focus",
        ["Pitch Accuracy", "Breath Support & Control", "Tone & Resonance", "Rhythm & Timing"]
    )
    
    skill_level = st.radio(
        "Experience Level",
        ["Beginner", "Intermediate", "Advanced"],
        horizontal=True
    )
    
    st.divider()
    
    # Reference Pitch Generator (Placeholder UI)
    st.subheader("🎹 Reference Note")
    target_note = st.selectbox("Target Note", ["C4 (Middle C)", "D4", "E4", "F4", "G4", "A4 (440Hz)", "B4", "C5"])
    if st.button("Play Reference Tone", use_container_width=True):
        st.toast(f"Playing {target_note}...", icon="🎵")

    st.divider()
    if st.button("🗑️ Reset Session", use_container_width=True):
        st.session_state.analysis_ready = False
        st.rerun()

# --- Main Workspace ---
st.title("Vocal Pitch & Acoustic Analyzer")
st.caption(f"Current Profile: **{vocal_range}** | Focus: **{focus_area}** ({skill_level})")

st.subheader("1. Upload Vocal Track")

uploaded_audio = st.file_uploader("Upload a vocal track (.wav, .mp3, .m4a)", type=["wav", "mp3", "m4a"])

if uploaded_audio is not None:
    st.audio(uploaded_audio)
    
    if st.button("📊 Analyze Audio", type="primary", use_container_width=True):
        with st.spinner("Processing audio waveform and pitch contour..."):
            time.sleep(1.0)  # Simulate backend audio processing
            st.session_state.analysis_ready = True
            st.rerun()

# --- Performance Dashboard (Shows after analysis) ---
if st.session_state.analysis_ready:
    st.divider()
    st.subheader("2. Acoustic Breakdown")
    
    m1, m2, m3 = st.columns(3)
    m1.metric(label="Pitch Accuracy", value="92%", delta="+4%")
    m2.metric(label="Vocal Stability", value="88%", delta="+2%")
    m3.metric(label="Detected Range", value="G3 – E5")
    
    # Simulated Pitch Contour Chart
    st.markdown("**Pitch Contour (Hz over time)**")
    chart_data = pd.DataFrame(
        np.sin(np.linspace(0, 3 * np.pi, 50)) * 50 + 300 + np.random.normal(0, 5, 50),
        columns=["Frequency (Hz)"]
    )
    st.line_chart(chart_data, height=250)
