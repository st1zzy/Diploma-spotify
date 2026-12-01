import logging
import subprocess
import time
import traceback
import uuid
from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.database import get_db
from app.models.track import Track
from app.models.artist import Artist
from app.models.fingerprint import SpectralHash, AudioFingerprint
from app.schemas.music import RecognitionResult, RecognitionCandidate, TrackResponse
from app.ml.spectral_fingerprint import generate_hashes, match_hashes, match_hashes_top_n
from app.ml.fingerprint import generate_fingerprint, score_all_fingerprints
from app.core.dependencies import get_current_user_optional
from app.models.user import User

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/recognition", tags=["Audio Recognition"])


def _ffmpeg_transform(audio_data: bytes, extra_args: list[str]) -> bytes | None:
    """
    Run ffmpeg transformation over raw uploaded audio bytes.
    Returns transformed wav bytes or None on failure.
    """
    try:
        proc = subprocess.run(
            [
                "ffmpeg",
                "-hide_banner",
                "-loglevel",
                "error",
                "-i",
                "pipe:0",
                *extra_args,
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
            return None
        return proc.stdout
    except Exception:
        return None


def _build_audio_variants(audio_data: bytes) -> list[bytes]:
    """
    Build additional query variants to improve recognition in noisy recordings:
    - normalized mono wav
    - silence-trimmed + normalized wav
    """
    variants: list[bytes] = [audio_data]
    normalized = _ffmpeg_transform(audio_data, [])
    if normalized:
        variants.append(normalized)

    trimmed = _ffmpeg_transform(
        audio_data,
        [
            "-af",
            # Remove leading/trailing silence and slightly normalize level.
            "silenceremove=start_periods=1:start_duration=0.2:start_threshold=-42dB:"
            "stop_periods=1:stop_duration=0.2:stop_threshold=-42dB,volume=1.8",
        ],
    )
    if trimmed:
        variants.append(trimmed)

    # Deduplicate exact same byte payloads
    uniq: list[bytes] = []
    seen = set()
    for item in variants:
        key = hash(item)
        if key in seen:
            continue
        seen.add(key)
        uniq.append(item)
    return uniq

async def _get_candidate_spectral_index(
    db: AsyncSession,
    query_hashes: list[tuple[int, float]],
) -> dict[int, list[tuple[str, float]]]:
    """
    Load only hashes relevant to current query.

    Previous implementation loaded the whole spectral_hashes table into memory.
    On large catalogs it causes long pauses and high RAM usage. Here we query
    only rows whose hash_value exists in the current fingerprint.
    """
    hash_values = sorted({int(hv) for hv, _ in query_hashes})
    if not hash_values:
        return {}

    t0 = time.time()
    chunk_size = 500
    index: dict[int, list[tuple[str, float]]] = defaultdict(list)

    for start in range(0, len(hash_values), chunk_size):
        chunk = hash_values[start : start + chunk_size]
        rows = await db.execute(
            select(SpectralHash.hash_value, SpectralHash.track_id, SpectralHash.time_offset)
            .where(SpectralHash.hash_value.in_(chunk))
        )
        for hv, tid, toff in rows.all():
            index[int(hv)].append((str(tid), toff))

    logger.info(
        "Loaded candidate spectral index: %d/%d hashes in %.2fs",
        len(index),
        len(hash_values),
        time.time() - t0,
    )
    return dict(index)


async def _get_track_name_map(
    db: AsyncSession,
    track_ids: list[str],
) -> dict[str, tuple[str, str]]:
    track_name_map: dict[str, tuple[str, str]] = {}
    uuid_list: list[uuid.UUID] = []
    for tid in track_ids:
        try:
            uuid_list.append(uuid.UUID(str(tid)))
        except (ValueError, TypeError):
            continue
    if not uuid_list:
        return track_name_map
    rows = await db.execute(
        select(Track.id, Track.title, Artist.name)
        .outerjoin(Artist, Artist.id == Track.artist_id)
        .where(Track.id.in_(uuid_list))
    )
    for row in rows.all():
        track_name_map[str(row[0])] = (row[1] or "?", row[2] or "?")
    return track_name_map


async def _legacy_fingerprint_match(
    db: AsyncSession,
    audio_data: bytes,
) -> tuple[dict | None, list[dict]]:
    """
    Fallback matcher for projects where spectral_hashes are not populated yet.
    Uses legacy Chromaprint fingerprints from audio_fingerprints table.
    """
    fp = generate_fingerprint(audio_data, audio_format="wav")
    if not fp:
        return None, []

    rows = await db.execute(
        select(AudioFingerprint.track_id, AudioFingerprint.fingerprint_hash, AudioFingerprint.duration)
    )
    stored = [
        {
            "track_id": str(tid),
            "fingerprint_hash": fph,
            "duration": dur,
        }
        for tid, fph, dur in rows.all()
    ]
    if not stored:
        return None, []

    scored = score_all_fingerprints(
        fp["fingerprint"],
        stored,
        query_duration_sec=float(fp.get("duration", 0) or 0),
    )
    if not scored:
        return None, []

    top5 = [
        {
            "track_id": c["track_id"],
            "confidence": float(c["score"]),
        }
        for c in scored[:5]
    ]
    best = scored[0]
    best_score = float(best["score"])
    second_score = float(scored[1]["score"]) if len(scored) > 1 else 0.0
    # Keep fallback conservative: weak/noisy clips should return "no match"
    # instead of a random false positive.
    if best_score < 0.14 or (best_score - second_score) < 0.03:
        return None, top5
    return {"track_id": best["track_id"], "confidence": best_score}, top5


def _merge_candidate_lists(
    primary: list[dict],
    secondary: list[dict],
    limit: int = 5,
) -> list[dict]:
    """
    Merge candidate lists by track_id, keeping the highest confidence score.
    """
    merged: dict[str, dict] = {}
    for item in primary + secondary:
        tid = str(item.get("track_id", ""))
        if not tid:
            continue
        confidence = float(item.get("confidence", 0.0) or 0.0)
        prev = merged.get(tid)
        if prev is None or confidence > float(prev.get("confidence", 0.0) or 0.0):
            merged[tid] = dict(item)
    out = list(merged.values())
    out.sort(key=lambda c: float(c.get("confidence", 0.0) or 0.0), reverse=True)
    return out[:limit]


@router.post("/identify", response_model=RecognitionResult)
async def identify_audio(
    file: UploadFile = File(..., description="Audio file (WAV/MP3, 5-15 seconds)"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user_optional),
):
    """
    Identify a song from an audio fragment using spectral-peak fingerprinting.

    Upload a short audio recording (5-15 seconds) and the system
    will match it against ~500K spectral hashes in the database.
    """
    try:
        return await _identify_audio_impl(file, db)
    except HTTPException:
        raise
    except Exception as e:
        logger.error("identify_audio failed: %s\n%s", e, traceback.format_exc())
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Recognition pipeline failed. Check server logs (ffmpeg, scipy, DB).",
        ) from e


async def _identify_audio_impl(
    file: UploadFile,
    db: AsyncSession,
) -> RecognitionResult:
    if not file.content_type or not (
        file.content_type.startswith("audio/") or file.content_type == "application/octet-stream"
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File must be an audio file (WAV, MP3, etc.)",
        )

    audio_data = await file.read()

    if len(audio_data) < 1000:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Audio file too small. Record at least 5 seconds.",
        )

    used_legacy_fallback = False
    top5: list[dict] = []
    match: dict | None = None
    variants = _build_audio_variants(audio_data)

    for idx, variant in enumerate(variants):
        variant_label = f"variant#{idx + 1}/{len(variants)}"
        try:
            query_hashes = generate_hashes(variant)
        except Exception as e:
            logger.warning("%s generate_hashes failed: %s", variant_label, e)
            continue

        logger.info("%s produced %d spectral hashes from %d bytes", variant_label, len(query_hashes), len(variant))
        match_is_legacy = False

        if not query_hashes:
            continue

        try:
            stored_index = await _get_candidate_spectral_index(db, query_hashes)
            legacy_top5: list[dict] = []
            legacy_match: dict | None = None
            if stored_index:
                top5 = match_hashes_top_n(query_hashes, stored_index, n=5)
                match = match_hashes(query_hashes, stored_index)
                if match is None:
                    logger.info("%s: spectral has no winner; trying legacy fallback", variant_label)
                    used_legacy_fallback = True
                    legacy_match, legacy_top5 = await _legacy_fingerprint_match(db, variant)
                    if legacy_match is not None:
                        match = legacy_match
                        match_is_legacy = True
                    top5 = _merge_candidate_lists(top5, legacy_top5, limit=5)
            else:
                logger.info("%s: no spectral collisions; trying legacy fallback", variant_label)
                used_legacy_fallback = True
                match, top5 = await _legacy_fingerprint_match(db, variant)
                match_is_legacy = match is not None
        except Exception as e:
            logger.warning("%s: spectral matching unavailable (%s), fallback to legacy", variant_label, e)
            await db.rollback()
            used_legacy_fallback = True
            match, top5 = await _legacy_fingerprint_match(db, variant)
            match_is_legacy = match is not None

        # Extra guard against ambiguous Chromaprint winners in noisy recordings.
        # Spectral matches are already checked against the runner-up in match_hashes.
        if match is not None and match_is_legacy and top5:
            best = float(top5[0].get("confidence", 0.0) or 0.0)
            second = float(top5[1].get("confidence", 0.0) or 0.0) if len(top5) > 1 else 0.0
            if best < 0.18 or (best - second) < 0.04:
                logger.info(
                    "%s: ambiguous match rejected (best=%.4f second=%.4f)",
                    variant_label,
                    best,
                    second,
                )
                match = None

        if match is not None:
            logger.info("%s: matched track_id=%s conf=%.4f", variant_label, match.get("track_id"), match.get("confidence", 0.0))
            break

    if not top5 and match is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Could not generate stable fingerprint from audio. Try louder playback and less noise.",
        )

    # Build debug_top5 with track names
    top5_ids = [c["track_id"] for c in top5]
    track_name_map = await _get_track_name_map(db, top5_ids)

    debug_top5 = []
    for c in top5:
        tid = c["track_id"]
        title, artist = track_name_map.get(tid, ("?", "?"))
        debug_top5.append(RecognitionCandidate(
            track_id=str(tid),
            title=title,
            artist=artist,
            score=round(c["confidence"], 4),
        ))
        if used_legacy_fallback:
            logger.info(
                "TOP candidate (legacy): %s - %s conf=%.4f",
                artist,
                title,
                c["confidence"],
            )
        else:
            logger.info(
                "TOP candidate: %s - %s  coherent=%d total=%d conf=%.4f",
                artist,
                title,
                c["n_coherent"],
                c["n_total"],
                c["confidence"],
            )

    if match:
        try:
            match_uuid = uuid.UUID(str(match["track_id"]))
        except (ValueError, TypeError) as e:
            logger.warning("Invalid match track_id: %s", match.get("track_id"))
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Invalid match id from fingerprint engine",
            ) from e

        track_result = await db.execute(
            select(Track)
            .options(selectinload(Track.artist))
            .where(Track.id == match_uuid)
        )
        track = track_result.scalar_one_or_none()

        if track:
            track.artist_name = track.artist.name if track.artist else None
            return RecognitionResult(
                track=TrackResponse.model_validate(track),
                confidence=match["confidence"],
                matched=True,
                debug_top5=debug_top5,
            )

    return RecognitionResult(
        track=None,
        confidence=0.0,
        matched=False,
        debug_top5=debug_top5,
    )
