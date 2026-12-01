"""Test helpers: synthetic audio and a fake async DB session."""
import io
import shutil
import wave

import numpy as np
import pytest


requires_ffmpeg = pytest.mark.skipif(
    shutil.which("ffmpeg") is None, reason="ffmpeg is not installed"
)


def synth_track(seed: int, seconds: float, sr: int = 22050) -> np.ndarray:
    """
    Deterministic synthetic "song": a sequence of 0.25 s notes, each a chord of
    three random tones in 200–3000 Hz with different loudness (like real
    instruments). Different seeds give different songs.
    """
    rng = np.random.default_rng(seed)
    note_len = int(0.25 * sr)
    n_notes = int(seconds / 0.25)
    t = np.arange(note_len) / sr
    envelope = np.hanning(note_len)
    notes = []
    for _ in range(n_notes):
        freqs = rng.uniform(200, 3000, size=3)
        amps = rng.uniform(0.1, 1.0, size=3)
        chord = sum(a * np.sin(2 * np.pi * f * t) for f, a in zip(freqs, amps)) / 3
        notes.append(chord * envelope)
    return np.concatenate(notes).astype(np.float32)


def to_wav_bytes(samples: np.ndarray, sr: int = 22050) -> bytes:
    pcm = (np.clip(samples, -1, 1) * 32767).astype(np.int16)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())
    return buf.getvalue()


def add_noise(samples: np.ndarray, snr_db: float, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    signal_power = np.mean(samples ** 2)
    noise_power = signal_power / (10 ** (snr_db / 10))
    return samples + rng.normal(0, np.sqrt(noise_power), size=samples.shape).astype(np.float32)


class FakeResult:
    """Mimics the subset of SQLAlchemy Result used by the app code."""

    def __init__(self, rows=None, scalar=None):
        self._rows = list(rows or [])
        self._scalar = scalar

    def all(self):
        return self._rows

    def scalars(self):
        return FakeResult(rows=[r[0] if isinstance(r, tuple) else r for r in self._rows])

    def scalar(self):
        return self._scalar

    def scalar_one_or_none(self):
        return self._scalar


class FakeSession:
    """AsyncSession stand-in that returns pre-baked results in call order."""

    def __init__(self, results):
        self._results = list(results)
        self.calls = 0

    async def execute(self, _stmt):
        self.calls += 1
        if not self._results:
            raise AssertionError("Unexpected extra db.execute() call")
        return self._results.pop(0)
