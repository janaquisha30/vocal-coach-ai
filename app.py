import streamlit as st

import db
from shared import setup, feature_card, footer

setup("Home", back=False)
db.init_db()

# ---------- Entrance animation (plays every time this page is opened) ----------
HOME_ANIM_CSS = """
<style>
@keyframes fade-up   { from { opacity: 0; transform: translateY(24px); } to { opacity: 1; transform: none; } }
@keyframes hero-pop  { from { opacity: 0; transform: translateY(18px) scale(.985); } to { opacity: 1; transform: none; } }
@keyframes text-shine { from { background-position: 0% 50%; } to { background-position: 100% 50%; } }
@keyframes orb-drift { from { transform: translate(0, 0) scale(1); } to { transform: translate(70px, 40px) scale(1.2); } }

/* Pull the welcome box closer to the header (home page only) */
.block-container { padding-top: calc(var(--hdr-h) + .5rem) !important; }

/* 1. Hero */
.hero { animation: hero-pop .8s cubic-bezier(.2,.7,.2,1) backwards; }
.hero::before { content: ""; position: absolute; left: -90px; top: -130px; width: 400px; height: 400px; z-index: 0;
    background: radial-gradient(circle, rgba(236,72,153,.26), transparent 65%); filter: blur(12px);
    pointer-events: none; animation: orb-drift 9s ease-in-out infinite alternate; }
.hero h1 .grad { background-size: 220% auto; animation: text-shine 6s ease-in-out infinite alternate; }

/* 2. Heading */
[data-testid="stHeading"] { animation: fade-up .6s cubic-bezier(.2,.7,.2,1) .3s backwards; }

/* 3. Cards: staggered entrance + hover lift */
[class*="st-key-card_"] { animation: fade-up .7s cubic-bezier(.2,.7,.2,1) backwards;
    transition: transform .25s ease, box-shadow .25s ease, border-color .25s ease; }
[class*="st-key-card_"]:hover { transform: translateY(-6px); border-color: rgba(196,161,255,.45);
    box-shadow: 0 18px 44px rgba(124,58,237,.35); }
.st-key-card_voice_analysis   { animation-delay: .45s; }
.st-key-card_voice_classifier { animation-delay: .57s; }
.st-key-card_vocal_exercises  { animation-delay: .69s; }
.st-key-card_song_practice    { animation-delay: .81s; }
.st-key-card_ai_coach         { animation-delay: .93s; }

/* 4. Footer */
.site-footer, .st-key-footer_links, .footer-bottom { animation: fade-up .8s ease-out 1.1s backwards; }

@media (prefers-reduced-motion: reduce) {
    .hero, .hero::before, .hero h1 .grad, [data-testid="stHeading"], [class*="st-key-card_"],
    .site-footer, .st-key-footer_links, .footer-bottom { animation: none !important; }
}
</style>
"""
st.markdown(HOME_ANIM_CSS, unsafe_allow_html=True)

# ---------- Welcome ----------
st.markdown("""<div class="hero">
<p class="eyebrow">Discover your voice. Master your pitch.</p>
<h1>Welcome to <span class="grad">HarmonAIz!</span></h1>
<p class="hero-sub">Discover your vocal potential and start improving your singing one note at a time.</p>
</div>""", unsafe_allow_html=True)

# ---------- Selection cards (all the same size) ----------
st.subheader("What would you like to do?")
with st.container(key="row1"):
    r1 = st.columns(3, gap="medium")
    with r1[0]:
        feature_card("voice_analysis", "Voice Analysis", "Record your voice and get AI feedback on pitch and stability.",
                     "Start recording", "pages/1_Voice_Analysis.py")
    with r1[1]:
        feature_card("voice_classifier", "Voice Classifier", "Estimate your vocal range and voice type: Soprano, Alto, Tenor or Bass.",
                     "Find my voice type", "pages/2_Voice_Classifier.py")
    with r1[2]:
        feature_card("vocal_exercises", "Vocal Exercises", "Improve your pitch and vocal control with guided practice.",
                     "Start exercises", "pages/3_Vocal_Exercises.py")
with st.container(key="row2"):
    r2 = st.columns(2, gap="medium")  # centered by CSS, same card width as the row above
    with r2[0]:
        feature_card("song_practice", "Song Practice", "Practice songs with a reference melody and lyrics.",
                     "Explore songs", "pages/4_Song_Practice.py")
    with r2[1]:
        feature_card("ai_coach", "AI Vocal Coach", "Ask questions and get tips based on your own results.",
                     "Chat with coach", "pages/8_AI_Coach.py")

# ---------- Footer ----------
footer()