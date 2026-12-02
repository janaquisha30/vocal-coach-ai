import base64
import hashlib
import json
import sys
from pathlib import Path
_root = str(Path(__file__).parent.parent)
if _root not in sys.path:
    sys.path.append(_root)

import pandas as pd
import streamlit as st

import ai
import audio_utils as au
import db
import lyrics_utils as lu
import songs
from shared import setup, audio_source, b64
from trainer import pitch_trainer

setup("Song Practice")
db.init_db()

# how close (in cents, 100 = one semitone) you must be to the note: songs move fast, so this is more forgiving than exercises
TOL = {"Beginner": 100, "Intermediate": 70, "Advanced": 45}
LEAD = 3.0
MAX_SECONDS = 180     # a recorded song is cut here: pitch tracking is slow on long files


COACH_LOGO = Path(__file__).parent.parent / "assets" / "coach_logo.png"
AVATAR = str(COACH_LOGO) if COACH_LOGO.exists() else None
SP_SYSTEM = """You are the AI Vocal Coach inside HarmonAIz. The user is on the Song Practice page, singing along with a melody
(scrolling notes and lyrics). Below are the song settings and, when available, their latest results. Pitch is measured from the
microphone with signal processing (not AI); cents are relative to the target note (100 cents = one semitone), negative = flat,
positive = sharp. "Accuracy" is the share of singing within the tolerance of the target note; "in-key score" is the share of
singing close to ANY note used in the melody. Lyric accuracy comes from Whisper, a speech model, so sung words can be misheard.
When a line has both a pitch result and a lyric result, use them together (for example, a line that is flat AND loses words is
probably being sung too fast or too high). Never treat a missed word as certain: it may only have been misheard.
Explain in plain, friendly language, stay under about 150 words unless asked for more, never invent data, and suggest one concrete
tip when it helps. Never push the voice: comfortable volume, no strain. If the user asks why the pitch circle moves when they are
not singing, the cause is almost always the guide tone or speaker sound being picked up by the microphone: use headphones.
You are not a doctor: if the user mentions pain, persistent hoarseness or voice loss, advise rest and a voice professional.

Song and results:
{facts}"""
Q_RESULT = ["Explain my results", "Which lines should I work on?", "Why do I go off pitch in some lines?", "What should I practice next?"]
Q_START = ["How should I practice this song?", "How do I pick the right key shift?", "Why do I need headphones?", "How do I stay on pitch while reading lyrics?"]


@st.cache_data(show_spinner=False, max_entries=8)
def preview(notes, lead):
    """The synthesized melody, computed once per song / key shift instead of on every rerun."""
    return songs.preview_wav(notes, lead)


@st.cache_data(show_spinner=False, max_entries=4)
def read_tracks(data):
    """Melody candidates of a MIDI file, parsed once per file instead of on every rerun (errors are not cached)."""
    return songs.midi_tracks(data)


@st.cache_data(show_spinner=False, max_entries=8)
def build_midi_cached(data, idx, start_s, length_s, shift, lead, lrc_text, offset):
    return songs.build_midi(data, idx, start_s, length_s, shift, lead, lrc_text, offset)


def stability_label(c):
    return "n/a" if c is None else "Excellent" if c < 25 else "Good" if c < 45 else "Fair" if c < 70 else "Needs practice"


st.caption("Sing along with the scrolling notes and lyrics. Only use songs, MIDI files and lyrics you have permission to use.")

# ---------- Settings ----------
source_kind = st.radio("Song source", ["Song library", "Upload a MIDI file"], horizontal=True)
s1, s2, s3 = st.columns([1, 2, 2], vertical_alignment="bottom")
level = s1.selectbox("Difficulty", list(TOL),
                     help="Only changes how close you must be to each note: Beginner ±100 cents (a full semitone), "
                          "Intermediate ±70, Advanced ±45.")
shift = s2.select_slider("Key shift (semitones)", options=list(range(-7, 8)), value=0,
                         format_func=lambda v: f"{v:+d}", help="Move the whole song up or down to fit your voice.")
allow_oct = s3.checkbox("Allow singing in a different octave", True,
                        help="Most people sing along an octave higher or lower. Leave on unless you want the exact octave.")
guide_on = st.checkbox("I'm wearing headphones (play a soft guide tone on each note)", False, key="sp_headphones",
                       help="The guide tone helps you find each note, but through speakers the microphone hears it and the "
                            "pitch circle follows the guide instead of your voice. Only turn this on with headphones.")

# ---------- Pick the song ----------
if source_kind == "Song library":
    title = st.selectbox("Song", list(songs.LIBRARY))
    built = songs.build_library(songs.LIBRARY[title], shift, LEAD)
else:
    up = st.file_uploader("MIDI file", type=["mid", "midi"], key="sp_midi")
    if not songs.MIDI_OK:
        st.error(f"MIDI support is not installed. Run `pip install pretty_midi` and restart the app. ({songs.MIDI_ERR})")
        st.stop()
    if up is None:
        st.info("Upload a .mid file and I'll turn its melody into notes you can sing along to.")
        st.stop()
    data = up.getvalue()
    try:
        tracks = read_tracks(data)
    except Exception as e:
        st.error(f"Could not read this MIDI file: {e}")
        st.stop()
    if not tracks:
        st.warning("I couldn't find a melody track in this file.")
        st.stop()
    best = max(range(len(tracks)), key=lambda i: tracks[i]["score"])
    pick = st.selectbox("Melody track", range(len(tracks)), index=best, format_func=lambda i: tracks[i]["label"],
                        help="Pick the track that carries the vocal melody. The best guess is pre-selected.")
    total = float(tracks[pick]["end"])
    m1, m2 = st.columns(2)
    start_s = m1.number_input("Start at (seconds)", 0.0, max(1.0, total), 0.0, step=5.0)
    length_s = m2.number_input("Practice length (seconds)", 10.0, 120.0, 40.0, step=5.0)
    title = Path(up.name).stem

    lrc, offset = "", 0.0
    with st.expander("Add synced lyrics (from LRCLIB, free)", expanded=True):
        fid = f"{up.name}-{up.size}"
        if st.session_state.get("sp_lrc_fid") != fid:     # a different file: lyrics found for the old one do not apply
            st.session_state["sp_lrc_fid"] = fid
            st.session_state["sp_lrc"] = []
        q1, q2 = st.columns(2)
        t_in = q1.text_input("Song title", value=title, key=f"sp_lrc_title_{fid}")
        a_in = q2.text_input("Artist (optional)", key=f"sp_lrc_artist_{fid}")
        if st.button("Find lyrics", key="sp_lrc_find", disabled=not t_in.strip()):
            try:
                with st.spinner("Searching LRCLIB…"):
                    st.session_state["sp_lrc"] = songs.lrclib_search(t_in, a_in)
                if not st.session_state["sp_lrc"]:
                    st.warning("No synced lyrics found. Try the exact title and artist.")
            except Exception as e:
                st.session_state["sp_lrc"] = []
                st.error(f"Could not reach LRCLIB: {e}")
        found = st.session_state.get("sp_lrc") or []
        if found:
            k = st.selectbox("Lyrics version", range(len(found)), format_func=lambda i: found[i]["label"],
                             key=f"sp_lrc_pick_{fid}_{len(found)}")
            lrc = found[k]["synced"]
            offset = st.slider("Lyrics timing offset (seconds)", -10.0, 10.0, 0.0, 0.5,
                               help="If the lyrics come too early or too late compared to the notes, shift them here.")
        else:
            st.caption("Without lyrics you'll still get the notes, labelled with note names.")
    try:
        built = build_midi_cached(data, tracks[pick]["idx"], start_s, length_s, shift, LEAD, lrc, offset)
    except Exception as e:
        st.error(f"Could not build the melody from this MIDI file: {e}")
        st.stop()

notes = built["notes"]
if not notes:
    st.warning("No notes in this section. Try a different start time or track.")
    st.stop()

# ---------- Listen first ----------
with st.expander("Listen to the melody first"):
    st.audio(preview(notes, LEAD), format="audio/wav")
    st.caption("A simple synthesized melody so you know how it goes.")

# ---------- Lyric check options (used by the live run and by the record-the-whole-song fallback) ----------
plain = built["plain"]
lyr_on, lyr_size = False, "base"
if plain.strip() and lu.WHISPER_OK and lu.ffmpeg_ok():
    o1, o2 = st.columns([4, 1], vertical_alignment="center")
    lyr_on = o1.checkbox("Also check my lyrics after the run (Whisper)", value=True, key="sp_lyr_on",
                         help="Your voice is recorded in the browser during the run, and Whisper checks it on this computer when you "
                              "finish. Nothing is sent to an online service and the recording is not saved.")
    lyr_size = o2.selectbox("Whisper model", ["tiny", "base", "small"], index=1, label_visibility="collapsed",
                            key="sp_lyr_size", help="tiny = fastest, small = most accurate but slower.")
elif plain.strip():
    st.caption("Lyric check is off: install `openai-whisper` and `ffmpeg` to turn it on (see setup notes).")
if lyr_on:
    lu.prewarm(lyr_size)      # load the Whisper model in the background while the user sings, not after the run


def live_lyrics(r):
    """Whisper check of the audio recorded during a live run. Done once per run and kept in session state,
    so coach chats and other reruns never repeat it. Returns None (check off), {"error": ...} or {"cmp", "heard", ...}."""
    if not (lyr_on and r):
        return None
    cached = st.session_state.get("sp_live_lyr")
    if cached and cached.get("id") == r["id"]:
        return cached
    if not r.get("audio"):
        out = {"id": r["id"], "error": "Your browser could not record audio for the lyric check (Chrome or Edge work best), "
                                       "so only the pitch was scored."}
    else:
        try:
            with st.spinner("Checking your lyrics… (the very first time this also downloads the Whisper model, which can take a minute)"):
                heard = lu.transcribe_bytes(base64.b64decode(r["audio"]), lu.suffix_for(r.get("audioType")), lyr_size)
            out = {"id": r["id"], "song": title, "heard": heard, "cmp": lu.compare(plain, heard["text"])}
        except Exception as e:
            out = {"id": r["id"], "error": f"Lyric check failed: {e}"}
    st.session_state["sp_live_lyr"] = out
    return out


# ---------- Live karaoke trainer ----------
base = {"title": title, "tolerance": TOL[level], "allowOctave": allow_oct, "lead": LEAD, "grace": 0.4, "latency": 0.15, "guideOn": guide_on, "guideGain": 0.16,
        "recordAudio": bool(lyr_on), "notes": notes, "lines": built["lines"]}
digest = hashlib.md5(json.dumps(base, sort_keys=True).encode()).hexdigest()[:10]
st.caption("Press play and allow the microphone. Follow the bars; the circle is your voice. "
           "Pop-ups tell you to go higher or lower in real time. "
           + ("The pitch guide is on, so **keep your headphones on**: through speakers the mic hears the guide instead of you. "
              if guide_on else
              "The pitch guide is off, so the circle only moves when you sing. Tick the headphones box above for a guide tone. ")
           + "Use the 0.5x / 0.75x speed to practice slowly. "
           "Changing the difficulty, key shift or any setting above starts a fresh run (your earlier results stay in My Progress).")
res = pitch_trainer({**base, "id": digest}, key=f"trainer_{digest}")

# ---------- Results ----------
lyr_live = None
if res:
    lab = stability_label(res.get("stability"))
    st.subheader("Your results")
    line_rows = []
    m_cols = st.columns(4 if lyr_on else 3)
    m_cols[0].metric("Pitch accuracy", f"{res['accuracy']:.0f}%")
    m_cols[1].metric("Pitch stability", lab)
    m_cols[2].metric("Time singing", f"{res['voicedPct']:.0f}%")
    lyr_live = live_lyrics(res)       # Whisper runs here, once per run; the pitch numbers above are already on screen
    if lyr_on:
        la = lyr_live["cmp"]["accuracy"] if lyr_live and "cmp" in lyr_live else None
        m_cols[3].metric("Lyric accuracy", f"{la:.0f}%" if la is not None else "N/A")

    def tendency(avg):
        return "—" if avg is None else "On target" if abs(avg) < 20 else f"{'Sharp' if avg > 0 else 'Flat'} by {abs(avg):.0f} cents"

    # one lyric result per lyric line, in the same order as the lines of the song
    scores = lu.line_scores(lyr_live["cmp"]) if lyr_live and "cmp" in lyr_live else None
    if scores is not None and len(scores) != len(built["lines"]):
        scores = None

    per = res["notes"]
    if built["lines"]:
        for li, L in enumerate(built["lines"]):
            idx = [i for i, x in enumerate(built["note_line"]) if x == li and i < len(per)]
            if not idx:
                continue
            cents = [per[i]["avgCents"] for i in idx if per[i]["avgCents"] is not None]
            row = {"Line": L["text"], "On pitch": f"{sum(per[i]['onPitch'] for i in idx) / len(idx):.0f}%",
                   "Tendency": tendency(sum(cents) / len(cents) if cents else None)}
            if scores is not None:
                pct, missed = scores[li]
                row["Lyrics"] = ("—" if pct is None else "All words heard" if not missed else
                                 f"{pct:.0f}% (missed: {', '.join(missed[:4])}{'…' if len(missed) > 4 else ''})")
            line_rows.append(row)
        if line_rows:
            st.dataframe(pd.DataFrame(line_rows), use_container_width=True, hide_index=True)
    if lyr_live and "error" in lyr_live:
        st.warning(lyr_live["error"])
    elif lyr_live and "cmp" in lyr_live:
        with st.expander("Lyrics: what was heard", expanded=True):
            st.markdown(lu.render_html(lyr_live["cmp"]["lines"]), unsafe_allow_html=True)
            st.caption("Underlined words were missed or unclear. Whisper is built for speech, so sung words can be "
                       "misheard even when you sang them correctly.")
            st.write("**What Whisper heard:** " + (lyr_live["heard"]["text"] or "No words detected."))
            st.caption(f"Average confidence: {lyr_live['heard']['confidence'] * 100:.0f}%")
    with st.expander("Note by note"):
        st.dataframe(pd.DataFrame([{"Note": n["note"], "On pitch": f"{n['onPitch']}%", "Singing detected": f"{n['voiced']}%",
                                    "Average error": "—" if n["avgCents"] is None else f"{n['avgCents']:+d} cents"} for n in per]),
                     use_container_width=True, hide_index=True)
    st.write(au.feedback({"accuracy": res["accuracy"], "bias": res["bias"], "stability_label": lab}))
    db.add_session(f"Song Practice: {title}", res.get("duration", 0), res["accuracy"], None if lab == "n/a" else lab,
                   key=res["id"])     # key: the live result stays on screen across reruns, save it once

# ---------- Fallback: record the whole song instead (also checks the lyrics) ----------
with st.expander("Live mode not working? Record the whole song instead"):
    if not plain.strip():
        st.caption("Lyric check needs lyrics for this song.")
    elif lyr_on:
        st.caption("Your lyrics will be checked too (see the option above the player).")

    st.audio(preview(notes, LEAD), format="audio/wav")
    source = audio_source("sp", "Sing the song")
    src_bytes = source.getvalue() if source is not None else None
    if source is not None and not src_bytes:
        st.warning("That audio file is empty. Record again or choose another file.")
    if source is None:
        st.caption("Record or upload your singing, then press Analyze.")
    if st.button("Analyze my performance", type="primary", key="sp_rec_analyze", disabled=not src_bytes):
        try:
            y, sr = au.load_audio(source)
            truncated = len(y) > MAX_SECONDS * sr
            if truncated:
                y = y[:int(MAX_SECONDS * sr)]
            ms = [n["midi"] for n in notes]       # only look for pitches near the song's range, and drop short blips
            rec = au.analyze_recording(y, sr, lo_midi=min(ms) - 14, hi_midi=max(ms) + 14, despike_runs=3)
        except Exception as e:
            st.session_state.pop("sp", None)
            st.session_state.pop("sp_lyrics", None)
            st.error(f"Could not read this audio ({e}). Try a WAV file, or record again.")
        else:
            if rec is None:
                st.session_state.pop("sp", None)
                st.session_state.pop("sp_lyrics", None)
                st.warning("Not enough singing detected. Try again closer to the microphone in a quiet room.")
            else:
                rec["duration"] = len(y) / sr
                rec["truncated"] = truncated
                rec["accuracy"] = au.in_key_score(rec["midi"], [n["midi"] for n in notes])
                rec["song"] = title
                rec["n"] = st.session_state.get("sp_n", 0) + 1
                st.session_state["sp_n"] = rec["n"]
                st.session_state["sp"] = rec
                db.add_session(f"Song Practice: {title} (recorded)", rec["duration"], rec["accuracy"], rec["stability_label"],
                               au.note_name(rec["low"]), au.note_name(rec["high"]))
                st.session_state.pop("sp_lyrics", None)
                if lyr_on:
                    with st.spinner("Checking your lyrics…"):
                        try:
                            heard = lu.transcribe(source, lyr_size)
                            st.session_state["sp_lyrics"] = {"song": title, "heard": heard, "cmp": lu.compare(plain, heard["text"])}
                        except Exception as e:
                            st.error(f"Lyric check failed: {e}")

    # The score is recomputed against the melody on screen, so changing the key shift or track after recording
    # updates it without a new analysis (the pitch track itself does not change).
    rec = st.session_state.get("sp")
    if rec and rec.get("song") == title:
        fresh = au.in_key_score(rec["midi"], [n["midi"] for n in notes])
        if fresh is not None:
            rec["accuracy"] = fresh
    rec = st.session_state.get("sp")
    if rec and rec.get("song") == title:
        lyr = st.session_state.get("sp_lyrics")
        if lyr and lyr["song"] != title:
            lyr = None
        cols = st.columns(4 if lyr else 3)
        cols[0].metric("In-key score", f"{rec['accuracy']:.0f}%")
        cols[1].metric("Pitch stability", rec["stability_label"])
        cols[2].metric("Vocal range", f"{au.note_name(rec['low'])} – {au.note_name(rec['high'])}")
        if lyr:
            la = lyr["cmp"]["accuracy"]
            cols[3].metric("Lyric accuracy", f"{la:.0f}%" if la is not None else "N/A")
        if rec.get("truncated"):
            st.caption(f"Only the first {MAX_SECONDS} seconds of this recording were analyzed.")
        st.caption("In-key score = % of your singing within ±50 cents of any note used in this melody. "
                   "The Difficulty setting applies to live practice only.")
        if lyr:
            st.markdown("#### Lyric check")
            st.markdown(lu.render_html(lyr["cmp"]["lines"]), unsafe_allow_html=True)
            st.caption("Underlined words were missed or unclear. Whisper is built for speech, so sung words can be "
                       "misheard even when you sang them correctly.")
            with st.expander("What Whisper heard"):
                st.write(lyr["heard"]["text"] or "No words detected.")
                st.caption(f"Average confidence: {lyr['heard']['confidence'] * 100:.0f}%")
        st.pyplot(au.plot_pitch(rec["times"], rec["midi"]))


# ---------- Ask the AI Coach about this song ----------
def cents_text(v):
    return "n/a" if v is None else f"{v:+.0f} cents"


def song_facts(live, live_lab, line_rows, rec, lyr, live_lyr=None):
    guide_now = bool(live.get("guide", guide_on)) if live else guide_on     # the switch inside the player can differ from the box above
    ms = [n["midi"] for n in notes]
    lines = [f"- Song: {title} ({'built-in library' if source_kind == 'Song library' else 'uploaded MIDI'})",
             f"- Melody range (after key shift {shift:+d}): {au.note_name(min(ms))} to {au.note_name(max(ms))}",
             f"- Difficulty: {level} (tolerance ±{TOL[level]} cents), octave: {'any' if allow_oct else 'exact'}",
             f"- Pitch guide tone: {'on (user says they wear headphones)' if guide_now else 'off'}"]
    vc, va = st.session_state.get("vc"), st.session_state.get("va")
    if isinstance(vc, dict) and "type" in vc:
        lines.append(f"- Voice type estimate: {vc['type']}, range {au.note_name(vc['low'])} to {au.note_name(vc['high'])}")
    elif isinstance(va, dict) and "low" in va:
        lines.append(f"- Voice Analysis range: {au.note_name(va['low'])} to {au.note_name(va['high'])}")
    if live:
        stab = live.get("stability")
        lines.append(f"- Latest live run: accuracy {live['accuracy']:.0f}%, stability {live_lab}"
                     + (f" (about {stab:.0f} cents of wobble)" if stab is not None else "")
                     + f", singing detected {live['voicedPct']:.0f}% of the time, overall tendency {cents_text(live.get('bias'))}")
        if live_lyr and "cmp" in live_lyr and live_lyr["cmp"]["accuracy"] is not None:
            missed = ", ".join(live_lyr["cmp"]["missed"][:12]) or "none"
            lines.append(f"- Lyric accuracy for that live run (Whisper, may mishear sung words): {live_lyr['cmp']['accuracy']:.0f}%; "
                         f"missed or unclear words: {missed}")
        for r in line_rows[:12]:
            lines.append(f'  - Line "{r["Line"]}": {r["On pitch"]} on pitch, {r["Tendency"]}'
                         + (f', lyrics: {r["Lyrics"]}' if "Lyrics" in r else ""))
        if not line_rows:
            weak = [f"{n['note']} ({n['onPitch']}%, {cents_text(n.get('avgCents'))})" for n in live["notes"] if n["onPitch"] < 60][:6]
            if weak:
                lines.append("  - Weakest notes: " + "; ".join(weak))
    if rec:
        lines.append(f"- Latest full recording: in-key score {rec['accuracy']:.0f}%, stability {rec['stability_label']}, "
                     f"range {au.note_name(rec['low'])} to {au.note_name(rec['high'])}")
        if lyr and lyr["cmp"]["accuracy"] is not None:
            missed = ", ".join(lyr["cmp"]["missed"][:12]) or "none"
            lines.append(f"- Lyric accuracy (Whisper): {lyr['cmp']['accuracy']:.0f}%; missed or unclear words: {missed}")
    if not live and not rec:
        lines.append("- No result yet for this song.")
    return "\n".join(lines)


rec = st.session_state.get("sp")
rec = rec if rec and rec.get("song") == title else None
lyr = st.session_state.get("sp_lyrics")
lyr = lyr if rec and lyr and lyr["song"] == title else None
facts = song_facts(res, lab if res else None, line_rows if res else [], rec, lyr, lyr_live)
sig = (title, res["id"] if res else None, rec["n"] if rec else None)
if st.session_state.get("sp_sig") != sig:
    st.session_state["sp_sig"] = sig
    st.session_state["sp_chat"] = []
questions = Q_RESULT if (res or rec) else Q_START

with st.container(key="va_coach"):
    st.markdown(f'<div class="coach-card-head"><img src="{b64("coach_logo.png")}" alt="">'
                '<div class="t">Ask your AI Coach about this song</div></div>', unsafe_allow_html=True)
    if not ai.get_key():
        st.info(ai.missing_key_message())
        pasted = st.text_input(ai.key_label(), type="password", key="sp_key_input")
        if pasted:
            st.session_state["pasted_key"] = pasted
            st.rerun()
    else:
        chat = st.session_state.setdefault("sp_chat", [])
        question = None
        for row in range(0, len(questions), 2):
            cols = st.columns(2)
            for col, i in zip(cols, range(row, row + 2)):
                if col.button(questions[i], key=f"sp_q{i}", use_container_width=True):
                    question = questions[i]

        box = st.container()
        with box:
            for m in chat:
                with st.chat_message(m["role"], avatar=AVATAR if m["role"] == "assistant" else None):
                    st.markdown(m["content"])

        with st.form("sp_form", clear_on_submit=True, border=False):
            f1, f2 = st.columns([5, 1.2], vertical_alignment="bottom")
            typed = f1.text_input("Your question", placeholder="Ask anything about this song…", label_visibility="collapsed")
            sent = f2.form_submit_button("Send", use_container_width=True)
        if sent and typed.strip():
            question = typed.strip()

        if question:
            chat.append({"role": "user", "content": question})
            msgs = chat[-20:]
            while msgs and msgs[0]["role"] != "user":
                msgs = msgs[1:]
            reply = None
            with box:
                with st.chat_message("user"):
                    st.markdown(question)
                with st.chat_message("assistant", avatar=AVATAR):
                    try:
                        reply = st.write_stream(ai.stream(SP_SYSTEM.format(facts=facts), msgs, max_tokens=600))
                    except Exception as e:  # network, rate limit, bad key...
                        if ai.is_auth_error(e):
                            st.error("The key was rejected. Check it and try again.")
                            st.session_state.pop("pasted_key", None)
                        else:
                            st.error(ai.friendly_error(e))
            if reply:
                chat.append({"role": "assistant", "content": reply})
            else:
                chat.pop()

        if chat and st.button("New chat", key="sp_clear"):
            st.session_state["sp_chat"] = []
            st.rerun()
        st.caption("AI can make mistakes and is not medical advice. Your messages are sent to an online AI service; "
                   "nothing is stored after your visit.")

st.markdown('<div style="height:90px"></div>', unsafe_allow_html=True)   # keeps the floating coach button off the last controls
