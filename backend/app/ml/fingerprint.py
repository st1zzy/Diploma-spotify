"""
Audio fingerprinting service using Chromaprint/AcoustID.

Provides:
- Fingerprint generation from audio files
- Fingerprint matching for audio recognition (Hamming distance with alignment)
"""
import json as json_module
import logging
import subprocess
import tempfile
import os
from typing import Optional

logger = logging.getLogger(__name__)


def _ffmpeg_normalize_to_wav(audio_data: bytes) -> Optional[bytes]:
    """Decode arbitrary mic/phone audio to mono PCM WAV that fpcalc accepts reliably."""
    try:
        proc = subprocess.run(
            [
                "ffmpeg",
                "-hide_banner",
                "-loglevel",
                "error",
                "-i",
                "pipe:0",
                "-f",
                "wav",
                "-acodec",
                "pcm_s16le",
                "-ar",
                "44100",
                "-ac",
                "1",
                "pipe:1",
            ],
            input=audio_data,
            capture_output=True,
            timeout=45,
        )
        if proc.returncode != 0 or not proc.stdout:
            err = (proc.stderr or b"").decode(errors="replace")[:800]
            logger.warning("ffmpeg normalize failed: %s", err)
            return None
        return proc.stdout
    except Exception as e:
        logger.warning("ffmpeg normalize: %s", e)
        return None

# Hamming tolerance per 32-bit chromaprint frame
MAX_BIT_ERROR = 4  # tolerate more distortion/noise per 32-bit int
# Early exit when match is clearly good (saves time on long tracks)
_EARLY_MATCH_SCORE = 0.92


def generate_fingerprint(audio_data: bytes, audio_format: str = "mp3") -> Optional[dict]:
    """
    Generate audio fingerprint from audio data using fpcalc (Chromaprint).
    Returns raw integer array as JSON string for accurate matching.

    Args:
        audio_data: Raw audio bytes
        audio_format: Audio format (mp3, wav, etc.)

    Returns:
        {"fingerprint": str (JSON array of ints), "duration": int} or None
    """
    try:
        with tempfile.NamedTemporaryFile(suffix=f".{audio_format}", delete=False) as tmp:
            tmp.write(audio_data)
            tmp_path = tmp.name

        try:
            # Use -raw flag to get raw integer array
            result = subprocess.run(
                ["fpcalc", "-raw", "-json", "-length", "0", tmp_path],
                capture_output=True,
                text=True,
                timeout=60,
            )

            if result.returncode != 0:
                logger.warning("fpcalc failed on raw bytes, trying ffmpeg normalize: %s", result.stderr)
                norm = _ffmpeg_normalize_to_wav(audio_data)
                if norm:
                    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp2:
                        tmp2.write(norm)
                        norm_path = tmp2.name
                    try:
                        result = subprocess.run(
                            ["fpcalc", "-raw", "-json", "-length", "0", norm_path],
                            capture_output=True,
                            text=True,
                            timeout=60,
                        )
                    finally:
                        os.unlink(norm_path)
                    if result.returncode != 0:
                        logger.error("fpcalc after normalize: %s", result.stderr)
                        return None
                else:
                    return None

            data = json_module.loads(result.stdout)
            raw_fp = data.get("fingerprint", [])
            duration = int(data.get("duration", 0))

            if not raw_fp:
                logger.error("Empty fingerprint from fpcalc")
                return None

            # Store as JSON array of integers
            return {
                "fingerprint": json_module.dumps(raw_fp),
                "duration": duration,
            }
        finally:
            os.unlink(tmp_path)

    except FileNotFoundError:
        logger.error("fpcalc not found. Install chromaprint-tools.")
        return _fallback_fingerprint(audio_data)
    except subprocess.TimeoutExpired:
        logger.error("fpcalc timed out")
        return None
    except Exception as e:
        logger.error(f"Fingerprint generation error: {e}")
        return None


def _fallback_fingerprint(audio_data: bytes) -> Optional[dict]:
    """
    Fallback fingerprint using spectral analysis with librosa.
    Less accurate but doesn't require fpcalc binary.
    """
    try:
        import librosa
        import numpy as np
        import hashlib
        import io
        import soundfile as sf

        # Try to load audio
        try:
            y, sr = sf.read(io.BytesIO(audio_data))
        except Exception:
            # Try with librosa directly
            with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tmp:
                tmp.write(audio_data)
                tmp_path = tmp.name
            try:
                y, sr = librosa.load(tmp_path, sr=22050, mono=True)
            finally:
                os.unlink(tmp_path)

        if isinstance(y, np.ndarray) and y.ndim > 1:
            y = y.mean(axis=1)

        duration = len(y) / sr

        # Generate chromagram-based fingerprint
        chroma = librosa.feature.chroma_stft(y=y, sr=sr)
        # Quantize and hash
        quantized = (chroma > chroma.mean()).astype(int)
        fp_bytes = quantized.tobytes()
        fp_hash = hashlib.sha256(fp_bytes).hexdigest()

        return {
            "fingerprint": fp_hash,
            "duration": int(duration),
        }
    except Exception as e:
        logger.error(f"Fallback fingerprint error: {e}")
        return None


def match_fingerprints(
    query_fp: str,
    stored_fingerprints: list[dict],
    threshold: float = 0.1,
    query_duration_sec: Optional[float] = None,
) -> Optional[dict]:
    """
    Match a query fingerprint against stored fingerprints using
    the AcoustID/Chromaprint matching algorithm (Hamming distance with alignment).

    Args:
        query_fp: Query fingerprint (JSON array of ints)
        stored_fingerprints: List of {"track_id": str, "fingerprint_hash": str}
        threshold: Minimum similarity threshold
        query_duration_sec: Recording length in seconds from fpcalc (filters impossible short tracks)

    Returns:
        {"track_id": str, "confidence": float} or None
    """
    result = score_all_fingerprints(query_fp, stored_fingerprints, query_duration_sec)
    if not result:
        return None

    best = result[0]
    if best["score"] >= threshold:
        return {
            "track_id": best["track_id"],
            "confidence": round(best["score"], 4),
        }
    return None


def score_all_fingerprints(
    query_fp: str,
    stored_fingerprints: list[dict],
    query_duration_sec: Optional[float] = None,
) -> list[dict]:
    """
    Score a query fingerprint against all stored fingerprints.
    Returns a list sorted by score descending:
    [{"track_id": str, "score": float}, ...]
    """
    if not query_fp or not stored_fingerprints:
        return []

    query_ints = _parse_fp_ints(query_fp)
    if not query_ints:
        logger.error("Could not parse query fingerprint")
        return []

    q_sec = query_duration_sec if query_duration_sec and query_duration_sec > 0 else None
    scores: list[dict] = []

    for stored in stored_fingerprints:
        stored_duration = stored.get("duration")
        if isinstance(stored_duration, int) and stored_duration > 0 and q_sec is not None:
            if stored_duration + 2 < q_sec:
                continue

        stored_ints = _parse_fp_ints(stored["fingerprint_hash"])
        if not stored_ints:
            continue

        score = _chromaprint_match(query_ints, stored_ints)
        scores.append({"track_id": stored["track_id"], "score": score})

    scores.sort(key=lambda x: x["score"], reverse=True)
    return scores


def _parse_fp_ints(fp_string: str) -> Optional[list]:
    """Parse fingerprint string as JSON array of integers."""
    try:
        data = json_module.loads(fp_string)
        if isinstance(data, list) and len(data) > 0:
            return [int(x) for x in data]
    except (json_module.JSONDecodeError, ValueError, TypeError):
        pass
    return None


def _popcount(x: int) -> int:
    """Count number of 1-bits in binary representation of x."""
    return bin(x & 0xFFFFFFFF).count('1')


def _score_window_at_offset(query: list, stored: list, offset: int, qsize: int, ssize: int) -> float:
    window = min(qsize, ssize - offset)
    if window <= 0:
        return 0.0
    matching = 0
    for i in range(window):
        biterror = _popcount(query[i] ^ stored[offset + i])
        if biterror <= MAX_BIT_ERROR:
            matching += 1
    return matching / window


def _chromaprint_match(query: list, stored: list) -> float:
    """
    Match a short query fingerprint against a full-song stored fingerprint.
    Slides the query across the stored fingerprint to find the best alignment.

    Uses Hamming distance on 32-bit integers with a bit-error tolerance.

    Args:
        query: Query fingerprint (short fragment, list of ints)
        stored: Stored fingerprint (full song, list of ints)

    Returns:
        Similarity score [0, 1]
    """
    qsize = len(query)
    ssize = len(stored)

    if qsize == 0 or ssize == 0:
        return 0.0

    best_score = 0.0

    # Slide the query across the stored fingerprint
    # offset = position in stored where query[0] aligns
    max_offset = ssize - qsize + 1
    if max_offset < 1:
        # Query is longer than stored — swap
        max_offset = qsize - ssize + 1
        for offset in range(max_offset):
            matching = 0
            window = min(ssize, qsize - offset)
            for i in range(window):
                biterror = _popcount(query[offset + i] ^ stored[i])
                if biterror <= MAX_BIT_ERROR:
                    matching += 1
            score = matching / min(qsize, ssize)
            if score > best_score:
                best_score = score
        return best_score

    # Full scan along the stored fingerprint (old code capped offsets and missed mid-song matches).
    for offset in range(max_offset):
        score = _score_window_at_offset(query, stored, offset, qsize, ssize)
        if score > best_score:
            best_score = score
            if best_score >= _EARLY_MATCH_SCORE:
                return best_score

    return best_score
