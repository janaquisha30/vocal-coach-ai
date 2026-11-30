"""Lyric checking for HarmonAIz using OpenAI Whisper (speech-to-text).
Whisper is a machine-learning model, unlike the pitch detection in audio_utils.py.
It is optional: if `openai-whisper` or `ffmpeg` is missing, the app still works without lyric checks."""
import difflib
import html
import importlib.util
import os
import re
import shutil
import tempfile
from pathlib import Path

import streamlit as st

# find_spec only checks that the package is installed. Importing whisper loads PyTorch (many seconds),
# so that import is postponed until a lyric check is actually run.
WHISPER_OK = importlib.util.find_spec("whisper") is not None


def ffmpeg_ok():
    """Whisper needs the ffmpeg program to read audio files."""
    return shutil.which("ffmpeg") is not None


@st.cache_resource(show_spinner="Loading the Whisper model (the first run downloads it)…")
def _load_model(size):
    import whisper
    return whisper.load_model(size)


def transcribe(uploaded, model_size="base", language="en", no_speech_threshold=0.6):
    """Transcribe a recorded/uploaded audio file. Returns text, average word confidence and word timings."""
    import torch
    suffix = Path(getattr(uploaded, "name", "") or "").suffix or ".wav"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as f:
        f.write(uploaded.getvalue())
        path = f.name
    try:
        result = _load_model(model_size).transcribe(
            path, language=language, word_timestamps=True,
            fp16=torch.cuda.is_available(), condition_on_previous_text=False)
    finally:
        try:
            os.remove(path)
        except OSError:
            pass
    texts, words = [], []
    for seg in result.get("segments", []):
        if seg.get("no_speech_prob", 0.0) >= no_speech_threshold:
            continue
        texts.append(seg["text"].strip())
        for w in seg.get("words", []):
            words.append({"word": w["word"].strip(), "start": round(w["start"], 2),
                          "end": round(w["end"], 2), "probability": round(w.get("probability", 0.0), 3)})
    conf = sum(w["probability"] for w in words) / len(words) if words else 0.0
    return {"text": " ".join(texts).strip(), "confidence": conf, "words": words}


def _norm(word):
    return re.sub(r"[^a-z0-9]", "", word.lower())


def compare(target_lyrics, heard_text):
    """Compare the target lyrics with what Whisper heard, word by word (order matters).
    Returns accuracy (% of target words heard), the lyrics as lines of (word, heard?) and the missed words."""
    lines = [ln.split() for ln in target_lyrics.splitlines() if ln.strip()]
    flat = [w for ln in lines for w in ln]
    target = [_norm(w) for w in flat]
    heard = [h for h in (_norm(w) for w in heard_text.split()) if h]
    matched = [False] * len(target)
    for tag, i1, i2, _, _ in difflib.SequenceMatcher(None, target, heard, autojunk=False).get_opcodes():
        if tag == "equal":
            for k in range(i1, i2):
                matched[k] = True
    scored = [i for i, t in enumerate(target) if t]  # ignore punctuation-only tokens
    hit = sum(matched[i] for i in scored)
    accuracy = hit / len(scored) * 100 if scored else None
    out, k = [], 0
    for ln in lines:
        row = []
        for w in ln:
            row.append((w, matched[k] or not target[k]))
            k += 1
        out.append(row)
    missed = [flat[i] for i in scored if not matched[i]]
    return {"accuracy": accuracy, "lines": out, "missed": missed}


def render_html(lines):
    """Lyrics with missed words highlighted. Flush-left on purpose (Markdown would treat indents as code)."""
    rows = []
    for ln in lines:
        spans = []
        for word, ok in ln:
            w = html.escape(word)
            spans.append(f'<span style="color:#d2f7e3">{w}</span>' if ok else
                         f'<span style="color:#ffb4b4;text-decoration:underline wavy #f87171;font-weight:600">{w}</span>')
        rows.append(" ".join(spans))
    return '<div style="line-height:1.9;font-size:1.02rem">' + "<br>".join(rows) + "</div>"