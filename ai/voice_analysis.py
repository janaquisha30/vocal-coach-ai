from dataclasses import dataclass, field
from typing import List, Optional
import numpy as np
from ai.pitch_detection import PitchTrack, get_vocal_range, hz_to_midi
from ai.note_segmentation import Note, align_and_compare

@dataclass
class AnalysisResult:
    duration: float = 0.0
    voiced_duration: float = 0.0
    voiced_ratio: float = 0.0
    pitch_accuracy: Optional[float] = None
    pitch_stability: float = 0.0
    vocal_range_low: Optional[str] = None
    vocal_range_high: Optional[str] = None
    overall_score: float = 0.0
    num_notes_detected: int = 0
    notes: List[Note] = field(default_factory=list)
    note_comparisons: List[dict] = field(default_factory=list)
    feedback: List[str] = field(default_factory=list)

def analyze(track: PitchTrack, notes: List[Note], reference: Optional[List[dict]] = None) -> AnalysisResult:
    res = AnalysisResult()
    
    if len(track.times) > 0:
        res.duration = float(track.times[-1] - track.times[0])
        dt = float(track.times[1] - track.times[0]) if len(track.times) > 1 else 0.023
        res.voiced_duration = float(track.voiced.sum() * dt)
        res.voiced_ratio = res.voiced_duration / res.duration if res.duration else 0.0

    low, high, _, _ = get_vocal_range(track)
    res.vocal_range_low, res.vocal_range_high = low, high

    sustained = [n for n in notes if (n.end - n.start) >= 0.15]
    res.pitch_stability = float(np.mean([n.stability for n in sustained])) if sustained else 0.0
    res.num_notes_detected = len(notes)
    res.notes = notes

    if reference:
        comparisons = align_and_compare(notes, reference)
        res.note_comparisons = comparisons
        total = len(comparisons)
        correct = sum(1 for c in comparisons if c["status"] == "correct")
        res.pitch_accuracy = round(100.0 * correct / total, 1) if total else 0.0

    # Calculate score
    if res.pitch_accuracy is not None:
        res.overall_score = round((res.pitch_accuracy * 0.6) + (res.pitch_stability * 0.4), 1)
    else:
        res.overall_score = round(res.pitch_stability, 1)

    # Feedback
    if res.voiced_ratio < 0.3:
        res.feedback.append("Very little pitch detected. Sing louder and closer to the mic.")
    if res.pitch_accuracy is not None:
        if res.pitch_accuracy >= 90: res.feedback.append("Excellent pitch accuracy!")
        elif res.pitch_accuracy >= 70: res.feedback.append("Good job. A few notes drifted off pitch.")
        else: res.feedback.append("Pitch was often off. Practice matching single notes first.")
    if res.pitch_stability < 50:
        res.feedback.append("Your notes wobbled. Work on breath support for sustained notes.")

    return res
