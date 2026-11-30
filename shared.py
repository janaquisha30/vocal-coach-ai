import base64
import hashlib
import io
from datetime import datetime
from pathlib import Path

import streamlit as st
from PIL import Image

ASSETS = Path(__file__).parent / "assets"

# key -> (card background, pill background, pill text)
CARD_COLORS = {
    "voice_analysis":   ("#2a1f47", "#4a3589", "#e3d4ff"),
    "voice_classifier": ("#1d2150", "#35409a", "#d3dbff"),
    "vocal_exercises":  ("#1f3447", "#2d5679", "#cfe9ff"),
    "song_practice":    ("#3d2a27", "#7a3f2c", "#ffdcc9"),
    "my_progress":      ("#1f3a30", "#2d6b4d", "#d2f7e3"),
    "ai_coach":         ("#3a1f45", "#7a2f8f", "#f6d6ff"),
}

BASE_CSS = """
/* ---- Header size knobs ---- */
:root { --hdr-h: 104px; --logo-h: 76px; --logo-nudge: 0px; }
@media (max-width: 640px) { :root { --hdr-h: 84px; --logo-h: 56px; } }
/* No chain-link icon beside headings */
[data-testid="stHeaderActionElements"] { display: none !important; }
/* Hide Streamlit default header and toolbars */
header[data-testid="stHeader"] { display: none !important; }
#MainMenu, footer, [data-testid="stToolbar"] { display: none !important; }
[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"] { display: none !important; }

/* Reserve room for the fixed header so content never hides underneath it */
.block-container {
    max-width: 1200px;
    padding-top: calc(var(--hdr-h) + 2.25rem) !important;
    padding-bottom: 4rem;
}

/* The wrapper Streamlit puts around the header takes no space of its own */
[data-testid="stElementContainer"]:has(.custom-sticky-header) {
    height: 0 !important;
    margin: 0 !important;
    padding: 0 !important;
    min-height: 0 !important;
}

/* Fixed header: stays put on scroll. (position: sticky breaks inside Streamlit's nested containers.) */
.custom-sticky-header {
    position: fixed;
    top: 0;
    left: 0;
    right: 0;
    width: 100%;
    height: 84px;
    z-index: 999990;
    background: #1c1431;
    border-bottom: 1px solid #3a2d5c;
    box-shadow: 0 6px 24px rgba(0, 0, 0, 0.35);
    display: flex;
    align-items: center;
    box-sizing: border-box;
}

.header-inner {
    width: 100%;
    max-width: 1200px;
    margin: 0 auto;
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding: 0 24px;
    box-sizing: border-box;
}

/* Logo: sized to sit fully inside the header with clear space above and below.
   The PNG has its own dark box, so it is clipped with rounded corners to look like a deliberate badge. */
.brand {
    display: flex;
    align-items: center;
    flex-shrink: 0;
    line-height: 0;
    text-decoration: none;
}

.brand img {
    height: var(--logo-h);
    width: auto;
    display: block;
    margin: 0;
    transform: translateY(var(--logo-nudge));
    border-radius: 14px;
    clip-path: inset(1px round 14px);
}

.nav-links {
    display: flex;
    gap: 8px;
    align-items: center;
    flex-wrap: nowrap;
}

.nav-links a {
    color: #f4f0ff !important;
    text-decoration: none;
    font-weight: 600;
    font-size: 0.95rem;
    padding: 9px 16px;
    border-radius: 10px;
    transition: background 0.2s;
    white-space: nowrap;
}

.nav-links a:hover {
    background-color: #3a2d5c;
}

@media (max-width: 640px) {
    .nav-links a { padding: 8px 10px; font-size: 0.85rem; }
}

/* Page heading: a small "back" pill on top, the page title underneath (stacks the same way at every width) */
.st-key-backrow { margin-top: 4px; margin-bottom: 22px; gap: 14px !important; }
.st-key-backrow [data-testid="stElementContainer"] { width: auto !important; max-width: 100%; }
.st-key-backrow [data-testid="stElementContainer"]:has(.phead), .st-key-backrow [data-testid="stElementContainer"]:has(.ptitle) { width: 100% !important; }
.st-key-backrow a[data-testid="stPageLink-NavLink"] { display: inline-flex; align-items: center; gap: 6px; max-width: 100%;
    min-height: 36px; padding: 2px 16px 2px 8px; border-radius: 999px; white-space: nowrap;
    border: 1px solid rgba(196,161,255,.30); background: rgba(168,85,247,.12);
    transition: background .2s, border-color .2s, transform .2s; }
.st-key-backrow a[data-testid="stPageLink-NavLink"], .st-key-backrow a[data-testid="stPageLink-NavLink"] * {
    color: #d9ceff !important; font-weight: 600; font-size: .88rem; }
.st-key-backrow a[data-testid="stPageLink-NavLink"] [data-testid="stIconMaterial"] { transition: transform .2s; }
.st-key-backrow a[data-testid="stPageLink-NavLink"]:hover { background: rgba(168,85,247,.26); border-color: #c4a1ff; transform: translateX(-2px); }
.st-key-backrow a[data-testid="stPageLink-NavLink"]:hover [data-testid="stIconMaterial"] { transform: translateX(-3px); }
.st-key-backrow a[data-testid="stPageLink-NavLink"]:hover, .st-key-backrow a[data-testid="stPageLink-NavLink"]:hover * { color: #fff !important; }
.ptitle { font-size: clamp(1.7rem, 4.2vw, 2.4rem); font-weight: 700; line-height: 1.15; margin: 0; letter-spacing: -.01em;
    background: linear-gradient(90deg, #ffffff, #e6d9ff 55%, #f0abfc); -webkit-background-clip: text; background-clip: text;
    color: transparent; -webkit-text-fill-color: transparent; }
.pbar { width: 72px; height: 4px; border-radius: 3px; background: linear-gradient(90deg, #a855f7, #ec4899); margin-top: 10px; }

/* Big header for the five main features: icon badge, large title, one-line description, tinted in the feature's own colour */
.phead { position: relative; overflow: hidden; display: flex; align-items: center; gap: 24px; padding: 28px 32px; border-radius: 22px;
    border: 1px solid var(--ph-line); box-shadow: 0 14px 40px rgba(0,0,0,.28);
    background: radial-gradient(560px 220px at 100% 0%, var(--ph-glow), transparent 65%), linear-gradient(135deg, var(--ph-bg), #1c1431); }
.phead-icon { flex: 0 0 auto; width: 84px; height: 84px; border-radius: 24px; display: grid; place-items: center;
    background: linear-gradient(135deg, var(--ph-pill), var(--ph-bg)); border: 1px solid var(--ph-line); box-shadow: 0 0 30px var(--ph-glow); }
.phead-icon svg { width: 44px; height: 44px; fill: var(--ph-txt); }
.phead-text { min-width: 0; }
.phead .ptitle { font-size: clamp(2rem, 5.2vw, 3.1rem); line-height: 1.1; overflow-wrap: anywhere; }
.phead .pbar { width: 84px; height: 5px; margin-top: 12px; }
.phead-sub { margin-top: 12px; font-size: 1.08rem; line-height: 1.55; max-width: 680px; color: #d4c9f5; }
@media (max-width: 640px) {
    .phead { gap: 16px; padding: 20px 18px; border-radius: 18px; }
    .phead-icon { width: 58px; height: 58px; border-radius: 18px; }
    .phead-icon svg { width: 30px; height: 30px; }
    .phead-sub { font-size: .95rem; margin-top: 8px; } }
@media (max-width: 400px) { .phead-icon { display: none; } }

/* Decorative wave between the header and the hero */
.wave-strip { width: min(560px, 100%); height: 84px; margin: 6px auto 0;
    background-image: url("__WAVE__"); background-size: auto 100%; background-position: center; background-repeat: space;
    -webkit-mask-image: linear-gradient(90deg, transparent, #000 15%, #000 85%, transparent);
    mask-image: linear-gradient(90deg, transparent, #000 15%, #000 85%, transparent);
    filter: drop-shadow(0 0 10px rgba(168,85,247,.6)); animation: wave-glow 3.2s ease-in-out infinite; }
@keyframes wave-glow { 0%, 100% { opacity: .65; } 50% { opacity: 1; } }
@media (prefers-reduced-motion: reduce) { .wave-strip { animation: none; } }

/* Hero and text helpers */
.hero { position: relative; overflow: hidden; border: 1px solid #4b3a86; border-radius: 24px; padding: 56px 48px; margin: -20px 0 12px;
    background: radial-gradient(900px 320px at 88% -10%, rgba(168,85,247,.38), transparent 60%),
                radial-gradient(600px 320px at 0% 115%, rgba(236,72,153,.20), transparent 60%),
                linear-gradient(135deg, #2b1b52, #1c1431);
    box-shadow: 0 20px 60px rgba(124,58,237,.18); }
.hero > * { position: relative; z-index: 1; }
/* Decorative sound bars on the right of the hero, fading out toward the text */
.hero::after { content: ""; position: absolute; right: 4%; top: 50%; transform: translateY(-50%); width: min(46%, 520px); height: 80%;
    background: url("__WAVE__") center / contain no-repeat; opacity: .6; pointer-events: none; z-index: 0;
    -webkit-mask-image: linear-gradient(90deg, transparent 0%, #000 55%, #000 100%);
    mask-image: linear-gradient(90deg, transparent 0%, #000 55%, #000 100%);
    filter: drop-shadow(0 0 18px rgba(168,85,247,.55)); animation: wave-glow 3.2s ease-in-out infinite; }
@media (max-width: 800px) { .hero::after { width: 85%; right: -15%; opacity: .18; } }
@media (prefers-reduced-motion: reduce) { .hero::after { animation: none; } }
.hero p { margin: 0; }
.hero .eyebrow { display: inline-flex; align-items: center; gap: 9px; padding: 6px 14px; border-radius: 999px;
    background: rgba(168,85,247,.16); border: 1px solid rgba(196,161,255,.35); font-size: .72rem; }
.hero .eyebrow::before { content: ""; width: 8px; height: 8px; border-radius: 50%; background: #ec4899; box-shadow: 0 0 10px #ec4899; }
.hero h1 { font-size: clamp(2.2rem, 5vw, 3.6rem) !important; line-height: 1.1 !important; margin: 18px 0 14px !important; padding: 0 !important;
    color: #fff; letter-spacing: -.01em; }
.hero h1 .grad { background: linear-gradient(90deg, #c4a1ff, #f0abfc 60%, #ff8fc7); -webkit-background-clip: text; background-clip: text;
    color: transparent; -webkit-text-fill-color: transparent; }
.hero .hero-sub { font-size: 1.12rem; line-height: 1.6; max-width: 560px; color: #cfc3f2; }
@keyframes hero-in { from { opacity: 0; transform: translateY(12px); } to { opacity: 1; transform: none; } }
.hero > * { animation: hero-in .6s ease-out both; }
.hero > *:nth-child(3) { animation-delay: .08s; }
.hero > *:nth-child(4) { animation-delay: .16s; }
@media (prefers-reduced-motion: reduce) { .hero > * { animation: none; } }
@media (max-width: 800px) { .hero { padding: 36px 22px; } }
.eyebrow { font-size: .75rem; font-weight: 600; letter-spacing: .08em; text-transform: uppercase; color: #d2b8ff; }
.muted { color: #b9aedb; }
.tags { font-size: .78rem; color: #a99ccf; margin-top: 6px; }
.rangebar { position: relative; height: 14px; background: #3a2d5c; border-radius: 8px; margin: 8px 0 4px; }
.rangefill { position: absolute; top: 0; height: 14px; background: #c4a1ff; border-radius: 8px; }
.bigtype { font-size: 2.4rem; font-weight: 700; text-align: center; margin: 0; }

/* Same hint-overlap fix for the coach forms on the Voice Analysis and Voice Classifier pages */
[data-testid="stForm"] [data-testid="InputInstructions"] { display: none !important; }

/* AI Coach page intro */
.coach-intro { padding: 2px 0 18px; }
.coach-intro .lead { font-size: 1.2rem; line-height: 1.5; color: #e6dcff; margin: 0 0 16px; max-width: 640px; }
.coach-intro .chips { display: flex; flex-wrap: wrap; gap: 8px; }
.coach-intro .chips span { padding: 6px 14px; border-radius: 999px; font-size: .82rem; font-weight: 600; color: #d9ceff;
    background: rgba(168,85,247,.14); border: 1px solid rgba(196,161,255,.28); }
.st-key-coach_ctx { border: 1px solid #4b3a86; border-radius: 16px; padding: 14px 20px 12px; gap: .35rem !important;
    background: linear-gradient(135deg, #251a42, #1c1431); }
.fine-print { display: flex; align-items: center; gap: 10px; margin: 6px 0 22px; font-size: .82rem; line-height: 1.5; color: #a99ccf; }
.fine-print::before { content: "i"; flex: 0 0 auto; width: 18px; height: 18px; border-radius: 50%; border: 1px solid #6b55a3;
    display: inline-flex; align-items: center; justify-content: center; font-size: .7rem; font-weight: 700; color: #c4a1ff; }
.try-label { margin: 0 0 4px; font-size: .75rem; font-weight: 600; letter-spacing: .08em; text-transform: uppercase; color: #d2b8ff; }

/* Voice Analysis page */
.st-key-va_step1, .st-key-va_step2, .st-key-va_plot, .st-key-va_coach { border: 1px solid #4b3a86; border-radius: 18px; padding: 20px 24px;
    background: linear-gradient(135deg, #231a3a, #1c1431); }
.st-key-va_coach { border-color: #7a2f8f; background: linear-gradient(135deg, #2c1b4a, #1c1431); }
.step-label { display: flex; align-items: center; gap: 10px; margin: 0 0 6px; font-weight: 700; font-size: 1.05rem; color: #f4f0ff; }
.step-label span { width: 26px; height: 26px; border-radius: 50%; display: inline-flex; align-items: center; justify-content: center;
    font-size: .85rem; color: #fff; background: linear-gradient(135deg, #7c3aed, #ec4899); }
.res-title { font-size: 1.4rem; font-weight: 700; margin: 28px 0 4px !important; color: #f4f0ff; }
.stat-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 16px; }
@media (max-width: 700px) { .stat-grid { grid-template-columns: 1fr; } }
.stat { position: relative; overflow: hidden; border-radius: 18px; padding: 20px 22px 18px 26px; border: 1px solid #4b3a86;
    background: linear-gradient(135deg, #2b1b52, #1c1431); --accent: #a855f7; }
.stat::before { content: ""; position: absolute; left: 0; top: 0; bottom: 0; width: 5px; background: var(--accent); }
.stat.ok { --accent: #34d399; } .stat.mid { --accent: #fbbf24; } .stat.low { --accent: #f87171; } .stat.na { --accent: #6b55a3; }
.stat-label { font-size: .75rem; font-weight: 600; letter-spacing: .08em; text-transform: uppercase; color: #b9aedb; }
.stat-value { font-size: 2.1rem; font-weight: 700; line-height: 1.2; margin: 6px 0 2px; color: #fff; }
.stat-sub { font-size: .85rem; color: var(--accent); }
.stat.na .stat-sub, .stat.info .stat-sub { color: #a99ccf; }
.card-title { margin: 0 0 8px; font-weight: 700; font-size: 1.05rem; color: #f4f0ff; }
.card-sub { margin: 12px 0 8px; font-size: .75rem; font-weight: 600; letter-spacing: .08em; text-transform: uppercase; color: #d2b8ff; }
.note-chips { display: flex; flex-wrap: wrap; gap: 8px; }
.note-chips span { padding: 4px 12px; border-radius: 999px; font-size: .85rem; font-weight: 600; color: #e3d4ff;
    background: rgba(168,85,247,.16); border: 1px solid rgba(196,161,255,.3); }
.va-coach-head { display: flex; align-items: center; gap: 14px; margin-bottom: 14px; }
.va-coach-head img { width: 46px; height: 46px; border-radius: 50%; background: #f4f0ff; padding: 4px; }
.va-coach-head .t { font-weight: 700; font-size: 1.15rem; color: #fff; }
.va-coach-head .s { font-size: .88rem; color: #b9aedb; }
.quick { border-left: 3px solid #a855f7; background: rgba(168,85,247,.10); padding: 12px 16px; border-radius: 0 12px 12px 0;
    color: #e6dcff; line-height: 1.6; }
.quick b { display: block; margin-bottom: 4px; font-size: .75rem; letter-spacing: .08em; text-transform: uppercase; color: #d2b8ff; }

/* Voice Analysis results + coach card */
.note-chips { display: flex; flex-wrap: wrap; gap: 8px; margin: 2px 0 6px; }
.note-chips span { padding: 5px 13px; border-radius: 999px; font-size: .85rem; font-weight: 600; color: #e3d4ff;
    background: rgba(168,85,247,.16); border: 1px solid rgba(196,161,255,.3); }
.st-key-va_coach { border: 1px solid #4b3a86; border-radius: 18px; padding: 22px 26px 18px; gap: .75rem !important;
    background: radial-gradient(600px 220px at 100% 0%, rgba(168,85,247,.22), transparent 65%), linear-gradient(135deg, #251a42, #1c1431);
    box-shadow: 0 14px 40px rgba(124,58,237,.14); }
.coach-card-head { display: flex; align-items: center; gap: 14px; margin-bottom: 20px; }
.coach-card-head img { width: 46px; height: 46px; border-radius: 50%; background: #f4f0ff; padding: 4px; flex: 0 0 auto; }
.coach-card-head .t { font-weight: 700; font-size: 1.2rem; color: #fff; line-height: 1.2; }
.coach-card-head .s { font-size: .88rem; color: #b9aedb; margin-top: 2px; }

/* Selection cards */
[class*="st-key-card_"] { border-radius: 18px; overflow: hidden; gap: 0 !important; padding: 0 !important; border: 1px solid rgba(255,255,255,.08); }
[class*="st-key-card_"] [data-testid="stMarkdownContainer"] p { margin: 0; }
/* Picture: framed with the same space on all four sides, keeps its shape when the card gets narrower */
.vc-frame { padding: 14px 14px 0; }
.vc-img { display: block; width: 100%; aspect-ratio: 16 / 10; border-radius: 12px; background-color: rgba(255,255,255,.04);
    background-position: center; background-size: cover; background-repeat: no-repeat; }
.vc-body { padding: 16px 22px 12px; min-height: 125px; box-sizing: border-box; }
@media (min-width: 1001px) and (max-width: 1250px) { .vc-body { min-height: 150px; } }
.vc-title { font-size: 1.25rem; font-weight: 700; color: #fff; margin-bottom: 4px; }
.vc-desc { font-size: .92rem; color: #ddd4f5; line-height: 1.4; }
[class*="st-key-card_"] [data-testid="stPageLink"] { padding: 14px 22px 24px; }
[class*="st-key-card_"] a[data-testid="stPageLink-NavLink"] { display: inline-flex; border-radius: 999px; padding: 4px 18px; min-height: 40px; }

/* Footer */
.site-footer { margin-top: 72px; padding-top: 40px; text-align: center; position: relative; }
.site-footer::before { content: ""; position: absolute; top: 0; left: 0; right: 0; height: 2px; border-radius: 2px;
    background: linear-gradient(90deg, transparent, #a855f7, #ec4899, transparent); }
.footer-name { display: block; font-size: 1.6rem; font-weight: 700; letter-spacing: -.01em;
    background: linear-gradient(90deg, #c4a1ff, #f0abfc 60%, #ff8fc7); -webkit-background-clip: text; background-clip: text;
    color: transparent; -webkit-text-fill-color: transparent; }
.footer-tag { display: block; margin-top: 8px; font-size: .95rem; color: #b9aedb; }
.st-key-footer_links { max-width: 860px; margin: 8px auto 0; }
.st-key-footer_links [data-testid="stHorizontalBlock"] { gap: 8px !important; }
.footer-bottom { display: flex; justify-content: center; align-items: center; text-align: center; gap: 8px 24px; flex-wrap: wrap;
    margin-top: 28px; padding: 20px 0 8px; border-top: 1px solid #3a2d5c; font-size: .8rem; color: #a99ccf; line-height: 1.6; }

/* Card rows: every card has the same width at every screen size.
   3 per row on wide screens, 2 per row on medium screens, 1 per row on phones. A short last row stays centered. */
.st-key-row1, .st-key-row2 { --card-gap: 2rem; }
.st-key-row1 [data-testid="stHorizontalBlock"], .st-key-row2 [data-testid="stHorizontalBlock"] {
    flex-wrap: wrap !important; justify-content: center; gap: var(--card-gap) !important; }
.st-key-row1 [data-testid="stColumn"], .st-key-row1 [data-testid="column"],
.st-key-row2 [data-testid="stColumn"], .st-key-row2 [data-testid="column"] {
    flex: 0 0 calc((100% - 2 * var(--card-gap)) / 3) !important; width: calc((100% - 2 * var(--card-gap)) / 3) !important;
    min-width: 0 !important; }
.st-key-row1 { margin-bottom: var(--card-gap); }
@media (max-width: 1000px) {
    .st-key-row1 [data-testid="stColumn"], .st-key-row1 [data-testid="column"],
    .st-key-row2 [data-testid="stColumn"], .st-key-row2 [data-testid="column"] {
        flex: 0 0 calc((100% - var(--card-gap)) / 2) !important; width: calc((100% - var(--card-gap)) / 2) !important; } }
@media (max-width: 640px) {
    .st-key-row1, .st-key-row2 { --card-gap: 1.25rem; }
    .st-key-row1 [data-testid="stColumn"], .st-key-row1 [data-testid="column"],
    .st-key-row2 [data-testid="stColumn"], .st-key-row2 [data-testid="column"] {
        flex: 0 0 100% !important; width: 100% !important; } }
"""

TOPBAR_CSS = """
.st-key-topbar { position: fixed !important; top: 0; left: 0; right: 0; width: 100% !important; height: var(--hdr-h); z-index: 999990;
    background: #1c1431; border-bottom: 1px solid #3a2d5c; box-shadow: 0 6px 24px rgba(0,0,0,.35);
    display: flex !important; flex-direction: column; align-items: center; justify-content: center;
    padding: 0 24px !important; gap: 0 !important; box-sizing: border-box; }
.st-key-topbar > div { width: 100%; max-width: 1200px; }
.st-key-topbar [data-testid="stHorizontalBlock"] { flex-wrap: nowrap !important; align-items: center !important; gap: 10px !important; margin: 0 !important; }
.st-key-topbar [data-testid="stColumn"], .st-key-topbar [data-testid="column"] { min-width: 0 !important; width: auto !important; flex: 0 0 auto !important; }
.st-key-topbar [data-testid="stColumn"]:first-child, .st-key-topbar [data-testid="column"]:first-child { flex: 1 1 auto !important; }
.st-key-topbar [data-testid="stVerticalBlock"] { gap: 0 !important; justify-content: center; }
.st-key-topbar [data-testid="stElementContainer"], .st-key-topbar [data-testid="stMarkdownContainer"] { margin: 0 !important; padding: 0 !important; }
.st-key-topbar .brand { display: flex; align-items: center; }

/* Navigation pills: equal width, icon + label */
.st-key-topbar a[data-testid="stPageLink-NavLink"] { display: flex; align-items: center; justify-content: center; gap: 8px; width: auto;
    min-height: 44px; padding: 0 16px; border-radius: 999px; border: 1px solid transparent; white-space: nowrap;
    color: #d9ceff !important; font-weight: 600; font-size: .95rem; transition: background .2s, border-color .2s, transform .15s; }
.st-key-topbar a[data-testid="stPageLink-NavLink"] * { color: inherit !important; font-weight: inherit; }
.st-key-topbar a[data-testid="stPageLink-NavLink"]:hover { background: #2f2350; border-color: #4b3a86; color: #fff !important; transform: translateY(-1px); }
.st-key-topbar a[data-testid="stPageLink-NavLink"][aria-current="page"] { background: linear-gradient(135deg, #7c3aed, #a855f7);
    border-color: transparent; color: #fff !important; box-shadow: 0 4px 14px rgba(124,58,237,.45); }

.st-key-footer_links a[data-testid="stPageLink-NavLink"] { display: flex; justify-content: center; width: 100%; padding: 8px 12px;
    color: #d2b8ff !important; font-weight: 600; font-size: .92rem; border-radius: 999px; border: 1px solid transparent; transition: background .2s, border-color .2s; }
.st-key-footer_links a[data-testid="stPageLink-NavLink"] * { color: inherit !important; }
.st-key-footer_links a[data-testid="stPageLink-NavLink"]:hover { background: #2f2350; border-color: #4b3a86; }
@media (max-width: 640px) {
    .st-key-topbar { padding: 0 12px !important; }
    .st-key-topbar [data-testid="stHorizontalBlock"] { gap: 6px !important; }
    .st-key-topbar a[data-testid="stPageLink-NavLink"] { padding: 0 10px; min-height: 40px; font-size: .85rem; gap: 4px; } }
/* Under 560px the three links show just their icon (the name appears on hover/long-press), so the header never overflows */
@media (max-width: 560px) {
    .st-key-topbar a[data-testid="stPageLink-NavLink"] { min-width: 42px; padding: 0 8px; }
    .st-key-topbar a[data-testid="stPageLink-NavLink"] [data-testid="stMarkdownContainer"] { display: none !important; } }

/* ---- Equal spacing for the nav pills ---- */
.st-key-topbar [data-testid="stColumn"] > div,
.st-key-topbar [data-testid="stColumn"] [data-testid="stElementContainer"],
.st-key-topbar [data-testid="stColumn"] [data-testid="stPageLink"] { width: auto !important; min-width: 0 !important; }
.st-key-topbar [data-testid="stColumn"]:not(:first-child) { flex: 0 0 auto !important; }
.st-key-topbar [data-testid="stHorizontalBlock"] { gap: 10px !important; }
@media (min-width: 641px) {
    .st-key-topbar a[data-testid="stPageLink-NavLink"] { min-width: 150px; justify-content: center; box-sizing: border-box; }
}
"""

# page title -> (colour key, icon path from the Material icon set, one-line description)
PAGE_HEADERS = {
    "Voice Analysis": ("voice_analysis",
        "M12 14c1.66 0 3-1.34 3-3V5c0-1.66-1.34-3-3-3S9 3.34 9 5v6c0 1.66 1.34 3 3 3zm5.3-3c0 3-2.54 5.1-5.3 5.1S6.7 14 6.7 11H5c0 3.41 2.72 6.23 6 6.72V21h2v-3.28c3.28-.48 6-3.3 6-6.72h-1.7z",
        "Record or upload your singing and see your pitch, stability and vocal range."),
    "Voice Type Classifier": ("voice_classifier",
        "M10 20h4V4h-4v16zm-6 0h4v-8H4v8zM16 9v11h4V9h-4z",
        "Find out which voice type fits your range best, from Soprano to Bass."),
    "Vocal Exercises": ("vocal_exercises",
        "M7 18h2V6H7v12zm4 4h2V2h-2v20zm-8-8h2v-4H3v4zm12 4h2V6h-2v12zm4-8v4h2v-4h-2z",
        "Warm up and train your pitch with guided, real-time practice."),
    "Song Practice": ("song_practice",
        "M12 3v10.55c-.59-.34-1.27-.55-2-.55-2.21 0-4 1.79-4 4s1.79 4 4 4 4-1.79 4-4V7h4V3h-6z",
        "Sing along with scrolling notes and lyrics and see how close you stay to the melody."),
    "AI Vocal Coach": ("ai_coach",
        "M20 9V7c0-1.1-.9-2-2-2h-3c0-1.66-1.34-3-3-3S9 3.34 9 5H6c-1.1 0-2 .9-2 2v2c-1.66 0-3 1.34-3 3s1.34 3 3 3v4c0 1.1.9 2 2 2h12c1.1 0 2-.9 2-2v-4c1.66 0 3-1.34 3-3s-1.34-3-3-3zM7.5 11.5c0-.83.67-1.5 1.5-1.5s1.5.67 1.5 1.5S9.83 13 9 13s-1.5-.67-1.5-1.5zM16 17H8v-2h8v2zm-1-4c-.83 0-1.5-.67-1.5-1.5S14.17 10 15 10s1.5.67 1.5 1.5S15.83 13 15 13z",
        "Ask questions and get tips based on your own results."),
}


def _rgba(hex_color, a):
    h = hex_color.lstrip("#")
    return f"rgba({int(h[0:2], 16)},{int(h[2:4], 16)},{int(h[4:6], 16)},{a})"


def _header_css():
    return "".join(f".ph-{k}{{--ph-bg:{bg};--ph-pill:{pill};--ph-txt:{txt};--ph-line:{_rgba(txt, .28)};--ph-glow:{_rgba(pill, .55)}}}"
                   for k, (bg, pill, txt) in CARD_COLORS.items())


def page_header(title):
    """HTML of the page heading: big feature header for the five main features, a simple title for the other pages."""
    info = PAGE_HEADERS.get(title)
    if not info:
        return f'<div class="ptitle">{title}</div><div class="pbar"></div>'
    key, icon, sub = info
    return (f'<div class="phead ph-{key}"><div class="phead-icon"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="{icon}"/></svg></div>'
            f'<div class="phead-text"><div class="ptitle">{title}</div><div class="pbar"></div>'
            f'<div class="phead-sub">{sub}</div></div></div>')


def _card_css():
    out = []
    for key, (bg, pill, txt) in CARD_COLORS.items():
        out.append(f".st-key-card_{key}{{background:{bg}}}"
                   f".st-key-card_{key} a[data-testid='stPageLink-NavLink']{{background:{pill}}}"
                   f".st-key-card_{key} a[data-testid='stPageLink-NavLink']:hover{{filter:brightness(1.25)}}"
                   f".st-key-card_{key} a, .st-key-card_{key} a *{{color:{txt}!important;font-weight:600}}")
    return "".join(out)


@st.cache_resource
def b64(name):
    mime = "image/png" if name.endswith(".png") else "image/jpeg"
    return f"data:{mime};base64," + base64.b64encode((ASSETS / name).read_bytes()).decode()


@st.cache_resource
def _page_css():
    """The full stylesheet, built once instead of on every rerun."""
    css = "\n".join(line for line in (BASE_CSS + TOPBAR_CSS + _card_css() + _header_css()).splitlines() if line.strip())
    return css.replace("__WAVE__", b64("wave.png"))


@st.cache_resource
def _favicon():
    return Image.open(ASSETS / "favicon.png")


def setup(title, back=True):
    """Call first on every page. Renders the true sticky header and the Back button."""
    st.set_page_config(page_title=f"{title} · HarmonAIz", page_icon=_favicon(), layout="wide")
    
    # CSS + header. The header uses st.page_link (not <a href>) so navigating never reloads the page,
    # which keeps the session (and the AI Coach chat) alive.
    logo_url = b64("logo.png")
    st.markdown(f"<style>{_page_css()}</style>", unsafe_allow_html=True)
    with st.container(key="topbar"):
        c1, c2, c3, c5, c4 = st.columns([5, 1.4, 1.4, 1.6, 1.4], vertical_alignment="center")
        c1.markdown(f'<div class="brand"><img src="{logo_url}" alt="HarmonAIz"></div>', unsafe_allow_html=True)
        with c2:
            st.page_link("app.py", label="Home", icon=":material/home:", help="Home")
        with c3:
            st.page_link("pages/8_AI_Coach.py", label="AI Coach", icon=":material/smart_toy:", help="AI Coach")
        with c5:
            st.page_link("pages/5_My_Progress.py", label="My Progress", icon=":material/show_chart:", help="My Progress")
        with c4:
            st.page_link("pages/6_Settings.py", label="Settings", icon=":material/settings:", help="Settings")

    if back:
        with st.container(key="backrow"):
            st.page_link("app.py", label="Back to main page", icon=":material/arrow_back:")
            st.markdown(page_header(title), unsafe_allow_html=True)

    # Floating AI Coach (round logo button, chat panel). Never breaks a page if it fails.
    try:
        import coach
        coach.render_fab(title)
    except Exception as e:
        print("[coach] could not render:", e)


@st.cache_resource
def card_image(key):
    """Card picture for a feature: assets/<key>.png (or .jpg / .jpeg), as a data URI.
    Transparent borders around a PNG are cropped off so the picture fills its frame evenly."""
    for ext in (".png", ".jpg", ".jpeg"):
        path = ASSETS / (key + ext)
        if not path.exists():
            continue
        if ext == ".png":
            try:
                im = Image.open(path)
                if im.mode in ("RGBA", "LA", "P"):
                    im = im.convert("RGBA")
                    box = im.getchannel("A").point(lambda a: 255 if a > 24 else 0).getbbox()
                    if box and box != (0, 0, *im.size):
                        buf = io.BytesIO()
                        im.crop(box).save(buf, format="PNG")
                        return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
            except Exception:
                pass
        return b64(path.name)
    return ""   # no picture found: the card still shows its text


def feature_card(key, title, desc, button, target):
    with st.container(key=f"card_{key}"):
        st.markdown(f'<div class="vc-frame"><div class="vc-img" style="background-image:url(\'{card_image(key)}\')"></div></div>'
                    f'<div class="vc-body"><div class="vc-title">{title}</div><div class="vc-desc">{desc}</div></div>',
                    unsafe_allow_html=True)
        st.page_link(target, label=button)


def _file_id(f):
    """Stable identity of a recorded/uploaded file, so a new one can be told apart from the old one."""
    if f is None:
        return None
    fid = getattr(f, "file_id", None)
    return fid if fid is not None else hashlib.md5(f.getvalue()).hexdigest()


def audio_source(key, label="Record your voice"):
    """Record tab + Upload tab. Returns the input the user used LAST: a new recording or a newly chosen file.
    Streamlit cannot tell which tab is open, so this watches which input changed most recently. Removing that input
    (the x on the recorder or on the uploaded file) hands over to the other one, if it still has audio."""
    t1, t2 = st.tabs(["Record", "Upload"])
    with t1:
        rec = st.audio_input(label, key=f"{key}_rec")
    with t2:
        up = st.file_uploader("Upload an audio file", type=["wav", "mp3", "flac", "ogg"], key=f"{key}_up")

    seen = st.session_state.setdefault(f"_{key}_src", {"rec": None, "up": None, "last": None})
    for name, f in (("rec", rec), ("up", up)):
        fid = _file_id(f)
        if fid != seen[name]:
            seen[name] = fid
            if fid is not None:
                seen["last"] = name           # something new arrived here, so this is the input in use now
    if rec is None and up is None:
        seen["last"] = None
        return None
    if rec is None:
        return up
    if up is None:
        return rec
    use_rec = seen["last"] == "rec"
    st.caption(f"Using your {'recording' if use_rec else 'uploaded file'}. "
               f"Remove it to use the {'uploaded file' if use_rec else 'recording'} instead.")
    return rec if use_rec else up


def fmt_duration(seconds):
    return f"{int(seconds)} s" if seconds < 60 else f"{round(seconds / 60)} min"


def fmt_date(iso):
    d = datetime.fromisoformat(iso)
    return f"{d:%B} {d.day}"


def footer():
    """Site footer. Links use st.page_link so the session (and the Coach chat) is kept."""
    year = datetime.now().year
    st.markdown('<div class="site-footer"><span class="footer-name">HarmonAIz</span>'
                '<span class="footer-tag">Discover your voice. Master your pitch.</span></div>', unsafe_allow_html=True)
    with st.container(key="footer_links"):
        cols = st.columns(5)
        for col, (label, page) in zip(cols, [("Voice Analysis", "pages/1_Voice_Analysis.py"),
                                             ("Voice Classifier", "pages/2_Voice_Classifier.py"),
                                             ("Vocal Exercises", "pages/3_Vocal_Exercises.py"),
                                             ("Song Practice", "pages/4_Song_Practice.py"),
                                             ("AI Vocal Coach", "pages/8_AI_Coach.py")]):
            with col:
                st.page_link(page, label=label)
    st.markdown('<div class="footer-bottom"><span>Pitch detection uses digital signal processing. Voice type is a rule-based '
                f'estimate, not a professional assessment.</span><span>&copy; {year} HarmonAIz</span></div>', unsafe_allow_html=True)