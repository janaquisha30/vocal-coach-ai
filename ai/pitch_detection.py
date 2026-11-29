from dataclasses import dataclass
from typing import Optional
import numpy as np
import librosa

NOTE_NAMES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']
A4_HZ = 440.0
A4_MIDI = 69.0

@dataclass
class PitchTrack:
    times: np.ndarray
    f0: np.ndarray
    voiced: np.ndarray
    confidence: np.ndarray
    sr: int

    @property
    def duration(self) -> float:
        return float(self.times[-1]) if len(self.times) else 0.0

    @property
    def voiced_f0(self) -> np.ndarray:
        f = self.f0[self.voiced]
        return f[np.isfinite(f)]

def hz_to_midi(freq: float) -> Optional[float]:
    if freq is None or not np.isfinite(freq) or freq <= 0: return None
    return A4_MIDI + 12.0 * np.log2(freq / A4_HZ)

def midi_to_hz(midi: float) -> float:
    return A4_HZ * (2.0 ** ((midi - A4_MIDI) / 12.0))

def midi_to_note_name(midi: Optional[float]) -> str:
    if midi is None: return "-"
    r = int(round(midi))
    return f"{NOTE_NAMES[r % 12]}{r // 12 - 1}"

def hz_to_note_name(freq: float) -> str:
    return midi_to_note_name(hz_to_midi(freq))

def cents_between(freq_a: float, freq_b: float) -> Optional[float]:
    if not (freq_a and freq_b) or not (np.isfinite(freq_a) and np.isfinite(freq_b)): return None
    if freq_a <= 0 or freq_b <= 0: return None
    return 1200.0 * np.log2(freq_a / freq_b)

def detect_pitch(audio_path: str) -> PitchTrack:
    y, sr = librosa.load(audio_path, sr=22050, mono=True)
    fmin = librosa.note_to_hz('C2')
    fmax = librosa.note_to_hz('C7')
    
    # Using pyin with higher resolution
    f0, voiced_flag, voiced_prob = librosa.pyin(
        y=y, fmin=float(fmin), fmax=float(fmax), sr=sr,
        frame_length=2048, hop_length=512, fill_na=np.nan
    )
    times = librosa.times_like(f0, sr=sr, hop_length=512)
    f0 = np.where(voiced_flag, f0, np.nan)
    
    return PitchTrack(times=times, f0=f0, voiced=voiced_flag.astype(bool), confidence=voiced_prob, sr=sr)

def get_vocal_range(track: PitchTrack) -> tuple[Optional[str], Optional[str], Optional[float], Optional[float]]:
    voiced = track.voiced_f0
    if len(voiced) < 5: return None, None, None, None
    low_hz = float(np.percentile(voiced, 2))
    high_hz = float(np.percentile(voiced, 98))
    return hz_to_note_name(low_hz), hz_to_note_name(high_hz), low_hz, high_hz
