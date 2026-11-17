import whisper
from typing import Dict, Any, Optional


def transcribe_singing(
    audio_path: str,
    model_size: str = "base",
    initial_prompt: Optional[str] = None,
    no_speech_threshold: float = 0.6,
) -> Dict[str, Any]:
    """
    Transcribes sung lyrics and word-level timestamps using OpenAI Whisper.

    Args:
        audio_path: Path to the isolated vocal track (.wav/.mp3).
        model_size: Whisper model size ('tiny', 'base', 'small', 'medium', 'large-v3').
        initial_prompt: Optional target lyrics or song context to reduce hallucinations.
        no_speech_threshold: Probability threshold to filter out instrumental segments.

    Returns:
        Dictionary containing full transcribed lyrics, phrase segments, and word timestamps.
    """
    model = whisper.load_model(model_size)

    result = model.transcribe(
        audio_path,
        word_timestamps=True,
        initial_prompt=initial_prompt,
    )

    sung_segments = []
    word_timings = []

    for seg in result.get("segments", []):
        if seg.get("no_speech_prob", 0.0) < no_speech_threshold:
            sung_segments.append({
                "start": round(seg["start"], 2),
                "end": round(seg["end"], 2),
                "text": seg["text"].strip(),
            })
            for word_info in seg.get("words", []):
                word_timings.append({
                    "word": word_info["word"].strip(),
                    "start": round(word_info["start"], 2),
                    "end": round(word_info["end"], 2),
                    "probability": round(word_info.get("probability", 0.0), 3),
                })

    avg_confidence = (
        round(sum(w["probability"] for w in word_timings) / len(word_timings), 3)
        if word_timings
        else 0.0
    )

    return {
        "transcribed_lyrics": result.get("text", "").strip(),
        "confidence_score": avg_confidence,
        "segments": sung_segments,
        "word_timings": word_timings,
    }