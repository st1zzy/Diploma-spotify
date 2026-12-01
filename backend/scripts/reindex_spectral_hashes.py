"""
Rebuild spectral_hashes for every track that has audio in S3.

Run after changing fingerprint parameters in app/ml/spectral_fingerprint.py:
hashes from different parameter sets do not match each other.

Usage (from backend/, with DB and MinIO running):
    python -m scripts.reindex_spectral_hashes            # all tracks
    python -m scripts.reindex_spectral_hashes --dry-run  # only count hashes
    python -m scripts.reindex_spectral_hashes --track-id <uuid>
"""
import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import create_engine, text

from app.core.config import get_settings
from app.ml.spectral_fingerprint import generate_hashes
from app.services.s3_service import S3Service


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true", help="generate hashes but do not write to DB")
    parser.add_argument("--track-id", help="reindex a single track")
    args = parser.parse_args()

    settings = get_settings()
    engine = create_engine(settings.DATABASE_URL.replace("+asyncpg", ""))
    s3 = S3Service()

    query = "SELECT t.id, t.title, t.audio_key FROM tracks t WHERE t.audio_key IS NOT NULL"
    params = {}
    if args.track_id:
        query += " AND t.id = :tid"
        params["tid"] = args.track_id
    with engine.connect() as conn:
        tracks = conn.execute(text(query + " ORDER BY t.title"), params).all()

    print(f"Tracks with audio: {len(tracks)}{'  (dry run)' if args.dry_run else ''}")
    total, failed, t0 = 0, [], time.time()

    for i, (track_id, title, audio_key) in enumerate(tracks, 1):
        try:
            audio = s3.get_file(audio_key)["Body"].read()
            pairs = generate_hashes(audio)
        except Exception as e:  # noqa: BLE001 - keep going, report at the end
            failed.append((title, str(e)))
            print(f"[{i}/{len(tracks)}] {title}: FAILED to load/hash ({e})")
            continue
        if not pairs:
            failed.append((title, "no hashes"))
            print(f"[{i}/{len(tracks)}] {title}: no hashes (decode failed or too short), old hashes kept")
            continue

        if not args.dry_run:
            # One transaction per track: old hashes are replaced atomically.
            with engine.begin() as conn:
                conn.execute(text("DELETE FROM spectral_hashes WHERE track_id = :tid"), {"tid": track_id})
                conn.execute(
                    text("INSERT INTO spectral_hashes (hash_value, track_id, time_offset) VALUES (:h, :tid, :toff)"),
                    [{"h": int(h), "tid": track_id, "toff": float(t)} for h, t in pairs],
                )
        total += len(pairs)
        print(f"[{i}/{len(tracks)}] {title}: {len(pairs)} hashes")

    print(f"\nDone in {time.time() - t0:.0f}s: {total} hashes for {len(tracks) - len(failed)} tracks")
    if failed:
        print(f"{len(failed)} tracks failed:")
        for title, err in failed:
            print(f"  - {title}: {err}")

    if not args.dry_run:
        with engine.begin() as conn:
            conn.execute(text("ANALYZE spectral_hashes"))


if __name__ == "__main__":
    main()
