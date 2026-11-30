"""Audio processing for HarmonAIz.
Pitch detection (librosa.pyin) is digital signal processing, not machine learning.
The voice classifier is a rule-based system."""
import io
import re

import numpy as np
import soundfile as sf
from matplotlib.figure import Figure

SR = 22050
HOP = 512

# Approximate comfortable ranges as MIDI numbers (classical choral ranges)
VOICE_TYPES = {"Bass": (40, 64),            # E2-E4
               "Baritone": (45, 69),        # A2-A4
               "Tenor": (48, 72),           # C3-C5
               "Alto": (53, 77),            # F3-F5
               "Mezzo-soprano": (57, 81),   # A3-A5
               "Soprano": (60, 84)}         # C4-C6
# Which voice types are compared for each choice on the Voice Classifier page
VOICE_GROUPS = {"Female": ["Soprano", "Mezzo-soprano", "Alto"],
                "Male": ["Tenor", "Baritone", "Bass"]}


_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
_FLATS = {"Db": "C#", "Eb": "D#", "Gb": "F#", "Ab": "G#", "Bb": "A#"}


def note_name(midi):
    """MIDI number -> 'C4' (plain Python, so showing a note never needs librosa)."""
    m = int(round(midi))
    return f"{_NAMES[m % 12]}{m // 12 - 1}"


def name_to_midi(name):
    """'C#4' (or 'Db4') -> MIDI number."""
    letter, acc, octave = re.fullmatch(r"([A-Ga-g])([#b]?)(-?\d+)", name.strip()).groups()
    n = letter.upper() + acc
    n = _FLATS.get(n, n)
    return _NAMES.index(n) + 12 * (int(octave) + 1)


def load_audio(uploaded):
    import librosa          # imported here: it is slow to load, so pages open faster without it
    y, sr = librosa.load(io.BytesIO(uploaded.getvalue()), sr=SR, mono=True)
    return y, sr


def extract_pitch(y, sr=SR):
    import librosa
    y, _ = librosa.effects.trim(y, top_db=35)
    peak = float(np.max(np.abs(y))) if len(y) else 0.0
    if peak > 0:
        y = y / peak
    f0, voiced, _ = librosa.pyin(y, fmin=librosa.note_to_hz("C2"), fmax=librosa.note_to_hz("C6"),
                                 sr=sr, frame_length=2048, hop_length=HOP)
    midi = np.full(f0.shape, np.nan)
    ok = voiced & ~np.isnan(f0)
    midi[ok] = librosa.hz_to_midi(f0[ok])
    return librosa.times_like(f0, sr=sr, hop_length=HOP), midi


def note_segments(midi, min_frames=8, jump=0.8):
    """Split the pitch track into steady notes. A jump > `jump` semitones starts a new note."""
    segs, n, i = [], len(midi), 0
    while i < n:
        if np.isnan(midi[i]):
            i += 1
            continue
        j = i
        while j + 1 < n and not np.isnan(midi[j + 1]) and abs(midi[j + 1] - midi[j]) < jump:
            j += 1
        if j - i + 1 >= min_frames:
            vals = midi[i:j + 1]
            segs.append({"n": j - i + 1, "midi": float(np.median(vals)),
                         "std_cents": float(np.std(vals) * 100)})
        i = j + 1
    return segs


def analyze_recording(y, sr=SR):
    times, midi = extract_pitch(y, sr)
    voiced = midi[~np.isnan(midi)]
    if len(voiced) < 10:
        return None
    segs = note_segments(midi)
    low, high = np.percentile(voiced, [5, 95])
    if segs:
        w = np.array([s["n"] for s in segs], dtype=float)
        std = float(np.average([s["std_cents"] for s in segs], weights=w))
    else:
        std = float(np.std(voiced) * 100)
    label = ("Excellent" if std < 25 else "Good" if std < 45 else "Fair" if std < 70 else "Needs practice")
    notes = []
    for s in segs:
        nm = note_name(s["midi"])
        if not notes or notes[-1] != nm:
            notes.append(nm)
    return {"times": times, "midi": midi, "notes": notes, "low": float(low), "high": float(high),
            "stability_cents": std, "stability_label": label,
            "voiced_ratio": float(len(voiced) / len(midi))}


def accuracy_vs_reference(midi, ref_midi, tolerance_cents=50, allow_octave=True):
    v = midi[~np.isnan(midi)]
    if len(v) == 0:
        return None, None
    diff = v - ref_midi
    if allow_octave:
        diff = (diff + 6) % 12 - 6
    return float(np.mean(np.abs(diff) * 100 <= tolerance_cents) * 100), float(np.median(diff) * 100)


def in_key_score(midi, melody_midis, tolerance_cents=50):
    """% of sung frames within tolerance of ANY note used in the melody (octave-folded)."""
    v = midi[~np.isnan(midi)]
    if len(v) == 0:
        return None
    classes = np.array(sorted({m % 12 for m in melody_midis}), dtype=float)
    d = (v[:, None] % 12 - classes[None, :] + 6) % 12 - 6
    return float(np.mean(np.min(np.abs(d), axis=1) * 100 <= tolerance_cents) * 100)


def classify_voice(low, high, group=None):
    """Rule-based voice type from the detected range (MIDI numbers).
    group: "Female" (Soprano/Mezzo-soprano/Alto), "Male" (Tenor/Baritone/Bass) or None (compare all six).
    The centre of the range (tessitura) is compared with the typical centre of each type; the closest type wins.
    Returns a dict: type, why, runner_up, confidence ("clear" / "moderate" / "borderline"), typical (low, high)."""
    names = VOICE_GROUPS.get(group) or list(VOICE_TYPES)
    span = high - low
    if span < 12:
        return {"type": "Undetermined / More practice needed", "runner_up": None, "confidence": "low", "typical": None,
                "why": "Your detected range is under an octave. Try again and glide from your lowest comfortable note "
                       "to your highest, keeping the sound steady."}
    mid = (low + high) / 2
    ranked = sorted((abs(mid - sum(VOICE_TYPES[n]) / 2), n) for n in names)
    (d1, best), (d2, second) = ranked[0], ranked[1]
    gap = d2 - d1
    conf = "clear" if gap >= 3 else "moderate" if gap >= 1.5 else "borderline"
    why = f"The middle of your range ({note_name(mid)}) is closest to a typical {best}."
    if conf == "borderline":
        why += f" It is almost as close to {second}, so you may be either."
    elif conf == "moderate":
        why += f" {second} is the next closest."
    return {"type": best, "why": why, "runner_up": second, "confidence": conf, "typical": VOICE_TYPES[best]}


def feedback(res):
    parts = []
    acc = res.get("accuracy")
    if acc is None:
        parts.append("Sing along to a reference note to get a pitch-accuracy score.")
    else:
        parts.append("Your pitch was very close to the reference." if acc >= 85 else
                     "Your pitch was generally close to the reference." if acc >= 60 else
                     "Your pitch was often far from the reference. Try slower, quieter attempts.")
        bias = res.get("bias")
        if bias is not None and abs(bias) >= 20:
            parts.append(f"You tended to sing {'sharp (too high)' if bias > 0 else 'flat (too low)'} by about {abs(bias):.0f} cents.")
    lab = res["stability_label"]
    parts.append("Your notes were steady." if lab in ("Excellent", "Good") else
                 "Continue practicing sustained notes to improve consistency.")
    return " ".join(parts)


def _tone(midi, seconds, sr=SR):
    f = 440.0 * 2 ** ((float(midi) - 69) / 12)
    t = np.linspace(0, seconds, int(sr * seconds), endpoint=False)
    y = 0.35 * np.sin(2 * np.pi * f * t) + 0.10 * np.sin(4 * np.pi * f * t)
    k = min(int(0.03 * sr), len(y) // 2)
    env = np.ones_like(y)
    env[:k] = np.linspace(0, 1, k)
    env[-k:] = np.linspace(1, 0, k)
    return y * env


def _wav(y, sr=SR):
    buf = io.BytesIO()
    sf.write(buf, y, sr, format="WAV")
    return buf.getvalue()


def make_tone_wav(midi, seconds=3.0):
    return _wav(_tone(midi, seconds))


def make_melody_wav(notes, beat=0.5):
    """notes: list of (midi, beats)"""
    parts = []
    for m, b in notes:
        parts.append(_tone(m, b * beat * 0.92))
        parts.append(np.zeros(int(SR * b * beat * 0.08)))
    return _wav(np.concatenate(parts))


def plot_pitch(times, midi, ref_midi=None):
    fig = Figure(figsize=(8, 3.2))
    ax = fig.subplots()
    fig.patch.set_facecolor("#231a3a")
    ax.set_facecolor("#1c1431")
    ax.scatter(times, midi, s=6, color="#c4a1ff")
    v = midi[~np.isnan(midi)]
    lo, hi = int(np.floor(v.min())) - 2, int(np.ceil(v.max())) + 2
    if ref_midi is not None:
        ax.axhline(ref_midi, color="#34d399", ls="--", lw=1.2)
        lo, hi = min(lo, ref_midi - 2), max(hi, ref_midi + 2)
    ticks = [m for m in range(lo, hi + 1) if "#" not in note_name(m)]
    ax.set_yticks(ticks)
    ax.set_yticklabels([note_name(m) for m in ticks])
    ax.set_ylim(lo, hi)
    ax.set_xlabel("Time (s)", color="#b9aedb")
    ax.tick_params(colors="#b9aedb")
    ax.grid(alpha=0.2)
    for s in ax.spines.values():
        s.set_color("#3a2d5c")
    fig.tight_layout()
    return fig