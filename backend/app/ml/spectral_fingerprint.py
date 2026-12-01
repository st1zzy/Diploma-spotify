"""
Shazam-style spectral-peak audio fingerprinting.

Algorithm:
1. Decode audio → mono PCM
2. Compute spectrogram (STFT)
3. Find local maxima in the spectrogram (constellation map)
4. Pair nearby peaks into combinatorial hashes:  hash(f1, f2, Δt) + anchor time
5. Store/query these hashes for robust recognition even with noisy mic input.

Each track yields ~3 000–8 000 hashes depending on length and audio complexity.
"""

import hashlib
import io
import logging
import struct
import subprocess
import tempfile
import os
from typing import Optional

import numpy as np
from scipy.ndimage import maximum_filter, minimum_filter

logger = logging.getLogger(__name__)

# ── Spectrogram parameters ──────────────────────────────────────────
SAMPLE_RATE = 11025          # low SR is fine for fingerprinting & faster
FFT_WINDOW = 4096            # ~0.37 s window at 11025 Hz
HOP_SIZE = FFT_WINDOW // 4   # 75 % overlap → ~32 frames/s

# ── Peak picking ────────────────────────────────────────────────────
PEAK_NEIGHBORHOOD = 80       # local-max filter size (freq × time)
MIN_AMPLITUDE = 10           # dB above spectrogram floor

# ── Combinatorial hashing (target zone) ─────────────────────────────
FAN_VALUE = 8                # how many forward peaks to pair with each anchor
TARGET_T_MIN = 1             # min time delta between anchor and paired peak (frames)
TARGET_T_MAX = 60            # max time delta (~2 s)
TARGET_F_RANGE = 4000        # max freq delta (Hz) for pairing

# ── Matching ────────────────────────────────────────────────────────
MIN_HASH_MATCHES = 15        # minimum hash collisions to consider a candidate
MIN_TIME_COHERENT = 8        # minimum votes in the best time-offset bin
MAX_QUERY_HASHES = 512       # cap query size to keep matching CPU bounded


def _cap_query_hashes(query_hashes: list[tuple[int, float]]) -> list[tuple[int, float]]:
    """Subsample query hashes to MAX_QUERY_HASHES (even spread in time) to bound CPU."""
    if len(query_hashes) <= MAX_QUERY_HASHES:
        return query_hashes
    sorted_q = sorted(query_hashes, key=lambda x: x[1])
    n = MAX_QUERY_HASHES
    step = (len(sorted_q) - 1) / (n - 1) if n > 1 else 0.0
    out: list[tuple[int, float]] = []
    for i in range(n):
        idx = int(round(i * step)) if n > 1 else 0
        idx = min(idx, len(sorted_q) - 1)
        out.append(sorted_q[idx])
    return out


def _decode_to_mono_pcm(audio_data: bytes) -> Optional[np.ndarray]:
    """Decode arbitrary audio bytes to mono float32 numpy array at SAMPLE_RATE."""
    try:
        proc = subprocess.run(
            [
                "ffmpeg", "-hide_banner", "-loglevel", "error",
                "-i", "pipe:0",
                "-f", "s16le", "-acodec", "pcm_s16le",
                "-ar", str(SAMPLE_RATE), "-ac", "1",
                "pipe:1",
            ],
            input=audio_data,
            capture_output=True,
            timeout=60,
        )
        if proc.returncode != 0 or not proc.stdout:
            logger.warning("ffmpeg decode failed: %s", (proc.stderr or b"")[:500])
            return None
        samples = np.frombuffer(proc.stdout, dtype=np.int16).astype(np.float32)
        return samples / 32768.0
    except Exception as e:
        logger.error("decode error: %s", e)
        return None


def _spectrogram(samples: np.ndarray) -> np.ndarray:
    """Compute log-power spectrogram."""
    from scipy.signal import stft as _stft
    _, _, Zxx = _stft(samples, fs=SAMPLE_RATE, nperseg=FFT_WINDOW, noverlap=FFT_WINDOW - HOP_SIZE)
    magnitude = np.abs(Zxx)
    magnitude[magnitude == 0] = 1e-10
    return 10 * np.log10(magnitude)


def _find_peaks(spec: np.ndarray) -> list[tuple[int, int]]:
    """Find local maxima in the spectrogram. Returns list of (freq_bin, time_frame)."""
    local_max = maximum_filter(spec, size=PEAK_NEIGHBORHOOD)
    local_min = minimum_filter(spec, size=PEAK_NEIGHBORHOOD)
    diff = local_max - local_min
    diff[diff == 0] = 1e-10

    is_peak = (spec == local_max) & (diff > 0) & (spec > (spec.min() + MIN_AMPLITUDE))

    freq_bins, time_frames = np.where(is_peak)
    return list(zip(freq_bins.tolist(), time_frames.tolist()))


def _freq_bin_to_hz(freq_bin: int) -> float:
    return freq_bin * SAMPLE_RATE / FFT_WINDOW


def _hash_pair(f1: int, f2: int, dt: int) -> int:
    """Create a 64-bit hash from two frequency bins and their time delta."""
    raw = struct.pack(">HHH", f1 & 0xFFFF, f2 & 0xFFFF, dt & 0xFFFF)
    h = hashlib.md5(raw).digest()[:8]
    return struct.unpack(">q", h)[0]


def generate_hashes(audio_data: bytes) -> list[tuple[int, float]]:
    """
    Generate spectral fingerprint hashes from audio data.

    Returns:
        List of (hash_value, time_offset_seconds).
        Typically 3000–8000 per full track, 200–500 per 10 s clip.
    """
    samples = _decode_to_mono_pcm(audio_data)
    if samples is None or len(samples) < SAMPLE_RATE:
        return []

    spec = _spectrogram(samples)
    peaks = _find_peaks(spec)

    if len(peaks) < 2:
        return []

    peaks.sort(key=lambda p: (p[1], p[0]))

    hashes: list[tuple[int, float]] = []
    for i, (f1, t1) in enumerate(peaks):
        paired = 0
        for j in range(i + 1, len(peaks)):
            f2, t2 = peaks[j]
            dt = t2 - t1
            if dt < TARGET_T_MIN:
                continue
            if dt > TARGET_T_MAX:
                break
            if abs(_freq_bin_to_hz(f2) - _freq_bin_to_hz(f1)) > TARGET_F_RANGE:
                continue

            h = _hash_pair(f1, f2, dt)
            time_sec = t1 * HOP_SIZE / SAMPLE_RATE
            hashes.append((h, round(time_sec, 3)))
            paired += 1
            if paired >= FAN_VALUE:
                break

    logger.info("Generated %d spectral hashes from %d peaks", len(hashes), len(peaks))
    return hashes


def match_hashes(
    query_hashes: list[tuple[int, float]],
    stored_hashes: dict[int, list[tuple[str, float]]],
) -> Optional[dict]:
    """
    Match query hashes against stored hash index.

    Args:
        query_hashes: [(hash_value, query_time_offset), ...]
        stored_hashes: {hash_value: [(track_id, stored_time_offset), ...], ...}

    Returns:
        {"track_id": str, "confidence": float, "n_matches": int} or None
    """
    if not query_hashes or not stored_hashes:
        return None

    query_hashes = _cap_query_hashes(query_hashes)

    # Collect time-difference hits per track
    # key = track_id, value = list of (stored_time - query_time) deltas
    track_deltas: dict[str, list[float]] = {}

    for q_hash, q_time in query_hashes:
        entries = stored_hashes.get(q_hash)
        if not entries:
            continue
        for track_id, s_time in entries:
            delta = round(s_time - q_time, 2)
            track_deltas.setdefault(track_id, []).append(delta)

    if not track_deltas:
        return None

    best_track = None
    best_coherent = 0
    best_total = 0
    all_candidates: list[dict] = []

    for track_id, deltas in track_deltas.items():
        n_total = len(deltas)
        if n_total < MIN_HASH_MATCHES:
            continue

        # Histogram of time deltas (bin width ~0.3 s)
        delta_arr = np.array(deltas)
        if delta_arr.max() - delta_arr.min() < 0.01:
            n_coherent = n_total
        else:
            bins = max(10, int((delta_arr.max() - delta_arr.min()) / 0.3))
            counts, _ = np.histogram(delta_arr, bins=bins)
            n_coherent = int(counts.max())

        all_candidates.append({
            "track_id": track_id,
            "n_coherent": n_coherent,
            "n_total": n_total,
        })

        if n_coherent > best_coherent:
            best_coherent = n_coherent
            best_total = n_total
            best_track = track_id

    if best_track is None or best_coherent < MIN_TIME_COHERENT:
        return None

    # Confidence: ratio of coherent matches to query hash count
    confidence = min(1.0, best_coherent / max(len(query_hashes) * 0.05, 1))

    return {
        "track_id": best_track,
        "confidence": round(confidence, 4),
        "n_matches": best_total,
        "n_coherent": best_coherent,
    }


def match_hashes_top_n(
    query_hashes: list[tuple[int, float]],
    stored_hashes: dict[int, list[tuple[str, float]]],
    n: int = 5,
) -> list[dict]:
    """
    Return top-N candidates with their scores.
    Each entry: {"track_id", "n_coherent", "n_total", "confidence"}
    """
    if not query_hashes or not stored_hashes:
        return []

    query_hashes = _cap_query_hashes(query_hashes)

    track_deltas: dict[str, list[float]] = {}
    for q_hash, q_time in query_hashes:
        entries = stored_hashes.get(q_hash)
        if not entries:
            continue
        for track_id, s_time in entries:
            delta = round(s_time - q_time, 2)
            track_deltas.setdefault(track_id, []).append(delta)

    candidates: list[dict] = []
    for track_id, deltas in track_deltas.items():
        n_total = len(deltas)
        if n_total < 2:
            continue

        delta_arr = np.array(deltas)
        if delta_arr.max() - delta_arr.min() < 0.01:
            n_coherent = n_total
        else:
            bins = max(10, int((delta_arr.max() - delta_arr.min()) / 0.3))
            counts, _ = np.histogram(delta_arr, bins=bins)
            n_coherent = int(counts.max())

        confidence = min(1.0, n_coherent / max(len(query_hashes) * 0.05, 1))
        candidates.append({
            "track_id": track_id,
            "n_coherent": n_coherent,
            "n_total": n_total,
            "confidence": round(confidence, 4),
        })

    candidates.sort(key=lambda c: c["n_coherent"], reverse=True)
    return candidates[:n]
