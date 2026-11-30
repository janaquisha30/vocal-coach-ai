"""Song data for the Song Practice page.
- A small built-in library (public-domain songs) with syllable-level lyrics.
- MIDI import (melody notes) with optional synced lyrics from LRCLIB.
Only use songs, MIDI files and lyrics you have permission to use."""
import importlib.util
import io
import re

# Only checks that pretty_midi is installed; it is imported when a MIDI file is actually read (faster page loads).
MIDI_OK = importlib.util.find_spec("pretty_midi") is not None
MIDI_ERR = "" if MIDI_OK else "pretty_midi is not installed"

_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def note_name(m):
    m = int(round(m))
    return f"{_NAMES[m % 12]}{m // 12 - 1}"


# ---------------------------------------------------------------- built-in library
# Each line: (lyric, [(midi, beats), ...], optional rest after the line in beats).
# Lyrics: separate words with spaces and split syllables with "-"; one syllable per note.
LIBRARY = {
    "Twinkle, Twinkle, Little Star": {
        "bpm": 90,
        "lines": [
            ("Twin-kle twin-kle lit-tle star", [(60, 1), (60, 1), (67, 1), (67, 1), (69, 1), (69, 1), (67, 2)]),
            ("How I won-der what you are", [(65, 1), (65, 1), (64, 1), (64, 1), (62, 1), (62, 1), (60, 2)]),
            ("Up a-bove the world so high", [(67, 1), (67, 1), (65, 1), (65, 1), (64, 1), (64, 1), (62, 2)]),
            ("Like a dia-mond in the sky", [(67, 1), (67, 1), (65, 1), (65, 1), (64, 1), (64, 1), (62, 2)]),
            ("Twin-kle twin-kle lit-tle star", [(60, 1), (60, 1), (67, 1), (67, 1), (69, 1), (69, 1), (67, 2)]),
            ("How I won-der what you are", [(65, 1), (65, 1), (64, 1), (64, 1), (62, 1), (62, 1), (60, 2)]),
        ],
    },
    "Mary Had a Little Lamb": {
        "bpm": 100,
        "lines": [
            ("Ma-ry had a lit-tle lamb", [(64, 1), (62, 1), (60, 1), (62, 1), (64, 1), (64, 1), (64, 2)]),
            ("Lit-tle lamb lit-tle lamb", [(62, 1), (62, 1), (62, 2), (64, 1), (67, 1), (67, 2)]),
            ("Ma-ry had a lit-tle lamb", [(64, 1), (62, 1), (60, 1), (62, 1), (64, 1), (64, 1), (64, 1)], 0),
            ("Its fleece was white as snow", [(64, 1), (62, 1), (62, 1), (64, 1), (62, 1), (60, 4)]),
        ],
    },
    "Happy Birthday": {
        "bpm": 95,
        "lines": [
            ("Hap-py birth-day to you", [(67, .75), (67, .25), (69, 1), (67, 1), (72, 1), (71, 2)]),
            ("Hap-py birth-day to you", [(67, .75), (67, .25), (69, 1), (67, 1), (74, 1), (72, 2)]),
            ("Hap-py birth-day dear sing-er", [(67, .75), (67, .25), (79, 1), (76, 1), (72, 1), (71, 1), (69, 2)]),
            ("Hap-py birth-day to you", [(77, .75), (77, .25), (76, 1), (72, 1), (74, 1), (72, 2)]),
        ],
    },
}


def parse_syllables(lyric):
    """'Twin-kle star' -> [('Twin', True), ('kle', False), ('star', False)]  (True = glued to the next part)"""
    out = []
    for word in lyric.split():
        parts = word.split("-")
        for i, p in enumerate(parts):
            out.append((p, i < len(parts) - 1))
    return out


def build_library(song, shift=0, lead=3.0, rest_beats=0.5):
    spb = 60.0 / song["bpm"]
    t, notes, lines, note_line, plain = lead, [], [], [], []
    for li, entry in enumerate(song["lines"]):
        lyric, melody = entry[0], entry[1]
        gap = entry[2] if len(entry) > 2 else rest_beats
        syl = parse_syllables(lyric)
        if len(syl) != len(melody):
            raise ValueError(f"Line {li + 1}: {len(syl)} syllables but {len(melody)} notes")
        start, words = t, []
        for (text, glued), (midi, beats) in zip(syl, melody):
            dur = beats * spb
            notes.append({"start": round(t, 3), "dur": round(dur * 0.92, 3), "midi": midi + shift, "text": text})
            words.append({"t": text, "s": round(t, 3), "j": glued})
            note_line.append(li)
            t += dur
        plain_line = lyric.replace("-", "")
        plain.append(plain_line)
        lines.append({"start": round(start, 3), "end": round(t, 3), "words": words, "text": plain_line})
        t += gap * spb
    return {"notes": notes, "lines": lines, "note_line": note_line, "plain": "\n".join(plain)}


# ---------------------------------------------------------------- MIDI import
def _skyline(notes, min_dur=0.1):
    """Reduce a track to a single melody line: keep the top note of chords, trim overlaps."""
    out = []
    for n in sorted(notes, key=lambda n: (n.start, -n.pitch)):
        if out and abs(n.start - out[-1]["start"]) < 0.03:
            continue
        if out and n.start < out[-1]["end"]:
            out[-1]["end"] = n.start
        out.append({"start": float(n.start), "end": float(n.end), "midi": int(n.pitch)})
    return [m for m in out if m["end"] - m["start"] >= min_dur]


def midi_tracks(data):
    """Melody candidates in a MIDI file, with a suggested best guess (highest 'score')."""
    import pretty_midi
    pm = pretty_midi.PrettyMIDI(io.BytesIO(data))
    out = []
    for i, inst in enumerate(pm.instruments):
        if inst.is_drum or len(inst.notes) < 8:
            continue
        mel = _skyline(inst.notes)
        if len(mel) < 8:
            continue
        ps = [m["midi"] for m in mel]
        name = (inst.name or "").strip() or pretty_midi.program_to_instrument_name(inst.program)
        score = float(len(mel))
        if 55 <= sum(ps) / len(ps) <= 84:
            score *= 2
        if re.search(r"vocal|voice|melody|lead|sing|vox", name, re.I):
            score *= 3
        out.append({"idx": i, "score": score, "end": mel[-1]["end"],
                    "label": f"{name} · {len(mel)} notes · {note_name(min(ps))}–{note_name(max(ps))}"})
    return out


_TS = re.compile(r"\[(\d+):(\d+(?:\.\d+)?)\]")


def parse_lrc(text):
    """Synced lyrics '[01:23.45] words' -> sorted [(seconds, words)]. Empty text marks an instrumental gap."""
    out = []
    for raw in (text or "").splitlines():
        stamps = _TS.findall(raw)
        words = _TS.sub("", raw).strip()
        for mm, ss in stamps:
            out.append((int(mm) * 60 + float(ss), words))
    return sorted(out, key=lambda x: x[0])


def build_midi(data, idx, start_s=0.0, length_s=40.0, shift=0, lead=3.0, lrc_text="", offset=0.0):
    import pretty_midi
    pm = pretty_midi.PrettyMIDI(io.BytesIO(data))
    t0, t1 = float(start_s), float(start_s) + float(length_s)
    notes = []
    for m in _skyline(pm.instruments[idx].notes):
        if m["start"] < t0 or m["start"] >= t1:
            continue
        dur = min(m["end"], t1) - m["start"]
        midi = m["midi"] + shift
        notes.append({"start": round(lead + m["start"] - t0, 3), "dur": round(dur * 0.92, 3),
                      "midi": midi, "text": note_name(midi)})
    entries = parse_lrc(lrc_text)
    lines, plain = [], []
    for i, (t, text) in enumerate(entries):
        ts = t + offset
        if not text or ts < t0 or ts >= t1:
            continue
        nxt = entries[i + 1][0] + offset if i + 1 < len(entries) else ts + 4
        end = min(nxt, ts + 8)
        s, e = lead + ts - t0, lead + end - t0
        ws = text.split()
        span = (e - s) * 0.85
        words = [{"t": w, "s": round(s + span * k / len(ws), 3), "j": False} for k, w in enumerate(ws)]
        lines.append({"start": round(s, 3), "end": round(e, 3), "words": words, "text": text})
        plain.append(text)
    note_line = []
    for n in notes:
        li = -1
        for k, L in enumerate(lines):
            if L["start"] <= n["start"] + 0.15:
                li = k
            else:
                break
        note_line.append(li)
    return {"notes": notes, "lines": lines, "note_line": note_line, "plain": "\n".join(plain)}


# ---------------------------------------------------------------- lyrics lookup (LRCLIB, free, no key)
def lrclib_search(title, artist=""):
    import requests
    params = {"track_name": title}
    if artist:
        params["artist_name"] = artist
    r = requests.get("https://lrclib.net/api/search", params=params, timeout=10,
                     headers={"User-Agent": "HarmonAIz (student project)"})
    r.raise_for_status()
    out = []
    for it in r.json():
        if it.get("syncedLyrics"):
            d = int(it.get("duration") or 0)
            out.append({"label": f"{it.get('trackName')} · {it.get('artistName')} · {d // 60}:{d % 60:02d}",
                        "synced": it["syncedLyrics"]})
    return out[:10]


# ---------------------------------------------------------------- listen-first preview
def preview_wav(notes, lead=3.0):
    """Synthesized melody that keeps the song's rests, so it lines up with the scrolling notes."""
    import numpy as np
    import audio_utils as au
    end = notes[-1]["start"] + notes[-1]["dur"] + 0.3 - lead
    y = np.zeros(max(1, int(au.SR * end)))
    for n in notes:
        a = int((n["start"] - lead) * au.SR)
        seg = au._tone(n["midi"], max(0.05, n["dur"]))[:max(0, len(y) - a)]
        y[a:a + len(seg)] += seg
    return au._wav(y)