"""
Attach local audio files to tracks and generate fingerprints.

This script is intended for legally owned local audio files.

Usage:
  python scripts/attach_local_audio_and_fingerprint.py \
    --source-dir /path/to/local/audio \
    --since-hours 48 \
    --limit 100
"""
from __future__ import annotations

import argparse
import asyncio
import mimetypes
import os
import re
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher
from pathlib import Path

from sqlalchemy import create_engine, select
from sqlalchemy.orm import selectinload, sessionmaker

sys.path.insert(0, "/app" if os.path.isdir("/app") else str(Path(__file__).resolve().parents[1]))

from app.core.config import get_settings  # noqa: E402
from app.db.database import Base  # noqa: E402
from app.models.artist import Artist  # noqa: E402
from app.models.fingerprint import AudioFingerprint  # noqa: E402
from app.models.track import Track  # noqa: E402
from app.ml.fingerprint import generate_fingerprint  # noqa: E402
from app.services.s3_service import S3Service  # noqa: E402


SUPPORTED_EXTENSIONS = {".mp3", ".m4a", ".wav", ".flac", ".ogg", ".aac", ".webm", ".3gp"}


@dataclass
class CandidateFile:
    path: Path
    norm_name: str
    tokens: set[str]


def _normalize_text(value: str) -> str:
    value = value.lower().strip().replace("ё", "е")
    value = re.sub(r"\(.*?\)|\[.*?]|{.*?}", " ", value)
    value = re.sub(r"[^a-z0-9а-я]+", " ", value)
    value = re.sub(r"\s+", " ", value).strip()
    return value


def _tokens(value: str) -> set[str]:
    return {t for t in _normalize_text(value).split(" ") if t and len(t) > 1}


def _match_score(artist_name: str, title: str, file_candidate: CandidateFile) -> float:
    artist_norm = _normalize_text(artist_name)
    title_norm = _normalize_text(title)
    if not title_norm:
        return 0.0

    file_norm = file_candidate.norm_name
    file_tokens = file_candidate.tokens
    title_tokens = _tokens(title)
    artist_tokens = _tokens(artist_name)

    score = 0.0

    if title_norm in file_norm:
        score += 0.55
    elif title_tokens:
        overlap = len(title_tokens & file_tokens) / max(len(title_tokens), 1)
        score += overlap * 0.45

    if artist_norm and artist_norm in file_norm:
        score += 0.25
    elif artist_tokens:
        overlap = len(artist_tokens & file_tokens) / max(len(artist_tokens), 1)
        score += overlap * 0.2

    seq = SequenceMatcher(None, f"{artist_norm} {title_norm}", file_norm).ratio()
    score += seq * 0.2
    return min(score, 1.0)


def _audio_format_from_ext(ext: str) -> str:
    ext = ext.lower().lstrip(".")
    return {
        "m4a": "m4a",
        "wav": "wav",
        "flac": "flac",
        "ogg": "ogg",
        "aac": "aac",
        "webm": "webm",
        "3gp": "3gp",
        "mp3": "mp3",
    }.get(ext, "mp3")


def _content_type(path: Path) -> str:
    ctype, _ = mimetypes.guess_type(str(path))
    return ctype or "audio/mpeg"


def _collect_candidates(source_dir: Path) -> list[CandidateFile]:
    found: list[CandidateFile] = []
    for path in source_dir.rglob("*"):
        if not path.is_file():
            continue
        if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
            continue
        stem = path.stem
        found.append(
            CandidateFile(
                path=path,
                norm_name=_normalize_text(stem),
                tokens=_tokens(stem),
            ),
        )
    return found


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-dir", required=True, help="Directory with local audio files")
    parser.add_argument("--since-hours", type=int, default=168, help="Consider tracks created in last N hours")
    parser.add_argument("--limit", type=int, default=200)
    parser.add_argument("--min-score", type=float, default=0.58)
    parser.add_argument("--include-tracks-with-audio", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    source_dir = Path(args.source_dir).expanduser().resolve()
    if not source_dir.exists() or not source_dir.is_dir():
        raise ValueError(f"source dir not found: {source_dir}")

    candidates = _collect_candidates(source_dir)
    if not candidates:
        print(f"No audio files found in: {source_dir}")
        return

    settings = get_settings()
    sync_url = settings.DATABASE_URL_SYNC or settings.DATABASE_URL.replace("+asyncpg", "")
    engine = create_engine(sync_url)
    Session = sessionmaker(bind=engine)
    s3 = S3Service()
    since_cutoff = datetime.now(timezone.utc) - timedelta(hours=max(args.since_hours, 1))

    attached = 0
    fingerprinted = 0
    unmatched = 0
    skipped = 0
    used_paths: set[Path] = set()

    with Session() as session:
        query = (
            select(Track)
            .options(selectinload(Track.artist))
            .where(Track.created_at >= since_cutoff)
            .order_by(Track.created_at.desc())
            .limit(max(args.limit, 1))
        )
        if not args.include_tracks_with_audio:
            query = query.where(Track.audio_key.is_(None))

        tracks = session.execute(query).scalars().all()
        if not tracks:
            print("No candidate tracks found in DB for the given filters.")
            return

        for track in tracks:
            artist_name = track.artist.name if isinstance(track.artist, Artist) else ""
            best: CandidateFile | None = None
            best_score = 0.0
            for candidate in candidates:
                if candidate.path in used_paths:
                    continue
                score = _match_score(artist_name, track.title, candidate)
                if score > best_score:
                    best_score = score
                    best = candidate

            if best is None or best_score < args.min_score:
                unmatched += 1
                print(f"Unmatched: {artist_name} - {track.title}")
                continue

            print(
                f"Matched ({best_score:.2f}): {artist_name} - {track.title} "
                f"<- {best.path.name}",
            )
            used_paths.add(best.path)

            if args.dry_run:
                continue

            data = best.path.read_bytes()
            key = f"tracks/{track.id}/local-{best.path.stem}{best.path.suffix.lower()}"
            asyncio.run(s3.upload_file(key, data, _content_type(best.path)))
            track.audio_key = key
            track.audio_url = f"/tracks/{track.id}/stream"
            attached += 1

            fp_result = generate_fingerprint(data, _audio_format_from_ext(best.path.suffix))
            if not fp_result or not fp_result.get("fingerprint"):
                print(f"Fingerprint failed: {artist_name} - {track.title}")
                session.commit()
                skipped += 1
                continue

            existing = session.execute(
                select(AudioFingerprint).where(AudioFingerprint.track_id == track.id),
            ).scalars().all()
            for row in existing:
                session.delete(row)

            session.add(
                AudioFingerprint(
                    track_id=track.id,
                    fingerprint_hash=fp_result["fingerprint"],
                    duration=fp_result.get("duration"),
                ),
            )
            session.commit()
            fingerprinted += 1

    print(
        "Done. "
        f"tracks_seen={len(tracks)}, "
        f"attached={attached}, "
        f"fingerprinted={fingerprinted}, "
        f"unmatched={unmatched}, "
        f"skipped={skipped}, "
        f"files_scanned={len(candidates)}",
    )


if __name__ == "__main__":
    main()
