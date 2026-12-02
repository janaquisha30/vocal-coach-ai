"""Lyric checking for HarmonAIz using OpenAI Whisper (speech-to-text).
Whisper is a machine-learning model, unlike the pitch detection in audio_utils.py.
It is optional: if `openai-whisper` or `ffmpeg` is missing, the app still works without lyric checks."""
import difflib
import html
import importlib.util
import math
import os
import re
import shutil
import tempfile
import threading
from pathlib import Path

# find_spec only checks that the package is installed. Importing whisper loads PyTorch (many seconds),
# so that import is postponed until a lyric check is actually run.
WHISPER_OK = importlib.util.find_spec("whisper") is not None


def ffmpeg_ok():
    """Whisper needs the ffmpeg program to read audio files."""
    return shutil.which("ffmpeg") is not None


_MODELS, _WARMING, _LOAD_LOCK = {}, set(), threading.Lock()


def _load_model(size):
    """The Whisper model, loaded once per size and kept for the life of the app (thread-safe)."""
    with _LOAD_LOCK:
        if size not in _MODELS:
            import whisper
            _MODELS[size] = whisper.load_model(size)       # the first time ever, this also downloads the model
        return _MODELS[size]


def prewarm(size="base"):
    """Start loading the model in a background thread (once per size). Importing PyTorch and loading the model is the slow
    part of the first lyric check, so call this while the user is still singing: it is ready by the time the run ends."""
    if not (WHISPER_OK and ffmpeg_ok()) or size in _MODELS or size in _WARMING:
        return
    _WARMING.add(size)

    def work():
        try:
            _load_model(size)
        except Exception:
            pass                                            # the real check will report the problem
        finally:
            _WARMING.discard(size)

    threading.Thread(target=work, daemon=True).start()


def suffix_for(mime):
    """File extension for audio recorded by the browser (MediaRecorder), from its MIME type."""
    m = (mime or "").lower()
    return ".ogg" if "ogg" in m else ".mp4" if ("mp4" in m or "aac" in m) else ".webm"


def transcribe_bytes(data, suffix=".wav", model_size="base", language="en", no_speech_threshold=0.6, word_timestamps=False):
    """Transcribe audio given as bytes (an upload, or the recording made during a live run).
    Returns text, an average confidence (0-1) and, only if word_timestamps=True, word timings.
    Made faster on purpose: no word timestamps (extra alignment pass nobody reads) and temperature 0 (Whisper otherwise
    re-decodes up to 5 more times whenever it is unsure, which happens a lot with sung words)."""
    import torch
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as f:
        f.write(data)
        path = f.name
    try:
        result = _load_model(model_size).transcribe(
            path, language=language, word_timestamps=word_timestamps, temperature=0.0,
            fp16=torch.cuda.is_available(), condition_on_previous_text=False)
    finally:
        try:
            os.remove(path)
        except OSError:
            pass
    texts, words, seg_conf = [], [], []
    for seg in result.get("segments", []):
        if seg.get("no_speech_prob", 0.0) >= no_speech_threshold:
            continue
        texts.append(seg["text"].strip())
        if "avg_logprob" in seg:
            seg_conf.append(math.exp(min(0.0, seg["avg_logprob"])))
        for w in seg.get("words", []):
            words.append({"word": w["word"].strip(), "start": round(w["start"], 2),
                          "end": round(w["end"], 2), "probability": round(w.get("probability", 0.0), 3)})
    conf = (sum(w["probability"] for w in words) / len(words) if words else
            sum(seg_conf) / len(seg_conf) if seg_conf else 0.0)
    return {"text": " ".join(texts).strip(), "confidence": conf, "words": words}


def transcribe(uploaded, model_size="base", language="en", no_speech_threshold=0.6):
    """Transcribe a recorded/uploaded audio file. Returns text, average word confidence and word timings."""
    suffix = Path(getattr(uploaded, "name", "") or "").suffix or ".wav"
    return transcribe_bytes(uploaded.getvalue(), suffix, model_size, language, no_speech_threshold)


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


def line_scores(cmp_result):
    """Per lyric line, from compare(): [(percent of words heard or None, [missed words]), ...] in the same order as the
    lyric lines, so a line's lyric result can sit beside its pitch result."""
    out = []
    for row in cmp_result["lines"]:
        scored = [(w, ok) for w, ok in row if _norm(w)]
        if not scored:
            out.append((None, []))
            continue
        out.append((sum(ok for _, ok in scored) / len(scored) * 100, [w for w, ok in scored if not ok]))
    return out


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
