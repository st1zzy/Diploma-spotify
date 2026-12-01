#!/usr/bin/env python3
"""
Idempotent seed: add extra artists / albums / tracks with lyrics (plain + optional LRC),
audio upload to S3, Chromaprint (Celery), spectral hashes for /recognition/identify.

For bulk import from `backend/import-audio/`, prefer `scripts/import_from_audio_folder.py`
(dedupe, LRCLIB, genres).

Place MP3 files under backend/songs/ (or set SONGS_DIR). Filenames must match `audio_file` below
or adjust paths after copying your files.

Run (host):
  cd backend && DATABASE_URL=postgresql://... python scripts/seed_extra_catalog.py

Run (Docker):
  docker exec -i music_backend python scripts/seed_extra_catalog.py

Increasing recommender GENRES changes feature vector size — map styles to existing genres
or run a full vector rebuild after extending GENRES in app/ml/recommender.py.
"""
from __future__ import annotations

import os
import sys
import uuid
import json
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import create_engine, text

from app.core.config import get_settings
from app.services.s3_service import S3Service
from app.ml.spectral_fingerprint import generate_hashes

settings = get_settings()
sync_url = settings.DATABASE_URL.replace("+asyncpg", "")
engine = create_engine(sync_url)
s3 = S3Service()

# Same convention as seed_data.py inside Docker; override locally:
SONGS_DIR = Path(os.environ.get("SONGS_DIR", str(Path(__file__).resolve().parents[1] / "songs")))


def download_image(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read()


def upload_to_s3(key: str, data: bytes, content_type: str) -> None:
    s3.client.put_object(Bucket=s3.bucket, Key=key, Body=data, ContentType=content_type)
    print(f"  S3: {key} ({len(data)} bytes)")


# --- Catalog: extend this list when you add more local MP3s -----------------
# Genres must be from recommender GENRES or map to them (unknown → "other" at encode time).

EXTRA_ARTISTS: list[dict] = [
    {
        "name": "Almás",
        "bio": "Kazakhstani pop artist.",
        "genre": "pop",
        "image_url": "https://i.scdn.co/image/ab67616d0000b273ae934a4c25d4c4c65cdc09a2",
    },
    {
        "name": "Mumiy Troll",
        "bio": "Russian rock band from Vladivostok.",
        "genre": "rock",
        "image_url": None,
    },
    {
        "name": "Би-2",
        "bio": "Belarusian-Russian rock group.",
        "genre": "rock",
        "image_url": None,
    },
]

EXTRA_ALBUMS: list[dict] = [
    {
        "title": "Singles",
        "artist_name": "Almás",
        "genre": "pop",
        "release_date": "2024-06-01",
        "cover_url": "https://i.scdn.co/image/ab67616d0000b273ae934a4c25d4c4c65cdc09a2",
    },
    {
        "title": "Мумия",
        "artist_name": "Mumiy Troll",
        "genre": "rock",
        "release_date": "1997-03-31",
        "cover_url": None,
    },
    {
        "title": "Мяу кисс ми",
        "artist_name": "Би-2",
        "genre": "rock",
        "release_date": "2001-01-01",
        "cover_url": None,
    },
]

EXTRA_TRACKS: list[dict] = [
    {
        "title": "Túnniń bir uaģynda",
        "artist_name": "Almás",
        "album_title": "Singles",
        "genre": "pop",
        "duration": 213.25,
        "bpm": None,
        "audio_file": "Almas - Tunnin bir uaginda.mp3",
        "language": "kk",
        "lyrics": """Бір уақытта жүрегім соққан,
Көшеде жаңбыр, көкте айналар.
Түннің бір уағында сені естідім,
Ән — жұлдыздардың тіліндегідей жай.""",
        "synced_lyrics": """[00:12.00]Бір уақытта жүрегім соққан
[00:18.00]Көшеде жаңбыр, көкте айналар
[00:24.00]Түннің бір уағында сені естідім
[00:30.00]Ән — жұлдыздардың тіліндегідей жай""",
    },
    {
        "title": "Невеста?",
        "artist_name": "Mumiy Troll",
        "album_title": "Мумия",
        "genre": "rock",
        "duration": 240.0,
        "bpm": 120.0,
        "audio_file": "Mumiy Troll - Nevesta.mp3",
        "language": "ru",
        "lyrics": "Добавьте полный текст или подтяните через LRCLIB отдельным скриптом.",
        "synced_lyrics": None,
    },
    {
        "title": "Шар Земной",
        "artist_name": "Би-2",
        "album_title": "Мяу кисс ми",
        "genre": "rock",
        "duration": 280.0,
        "bpm": 118.0,
        "audio_file": "Bi-2 - Shar Zemnoj.mp3",
        "language": "ru",
        "lyrics": "Добавьте полный текст при необходимости.",
        "synced_lyrics": None,
    },
]


def _get_artist_id(conn, name: str) -> str | None:
    row = conn.execute(text("SELECT id FROM artists WHERE name = :n"), {"n": name}).fetchone()
    return str(row[0]) if row else None


def _get_album_id(conn, title: str, artist_id: str) -> str | None:
    row = conn.execute(
        text("SELECT id FROM albums WHERE title = :t AND artist_id = :a"),
        {"t": title, "a": artist_id},
    ).fetchone()
    return str(row[0]) if row else None


def _get_track_id(conn, title: str, artist_id: str, album_id: str) -> str | None:
    row = conn.execute(
        text(
            "SELECT id FROM tracks WHERE title = :t AND artist_id = :a AND album_id = :b"
        ),
        {"t": title, "a": artist_id, "b": album_id},
    ).fetchone()
    return str(row[0]) if row else None


def _insert_spectral_hashes(conn, track_id: str, audio_data: bytes) -> int:
    pairs = generate_hashes(audio_data)
    if not pairs:
        print("  [!] spectral: no hashes (audio too short or decode failed)")
        return 0
    n = 0
    for h, toff in pairs:
        conn.execute(
            text(
                "INSERT INTO spectral_hashes (hash_value, track_id, time_offset) "
                "VALUES (:h, :tid, :toff)"
            ),
            {"h": int(h), "tid": track_id, "toff": float(toff)},
        )
        n += 1
    print(f"  [+] spectral_hashes: {n} rows")
    return n


def main() -> None:
    from app.celery_app import generate_fingerprint_task, analyze_lyrics_task

    artist_ids: dict[str, str] = {}
    album_ids: dict[tuple[str, str], str] = {}
    new_track_ids: list[str] = []
    new_lyrics_ids: list[str] = []

    with engine.begin() as conn:
        for a in EXTRA_ARTISTS:
            existing = _get_artist_id(conn, a["name"])
            if existing:
                artist_ids[a["name"]] = existing
                print(f"[exists] artist {a['name']}")
                continue
            aid = str(uuid.uuid4())
            image_key = None
            if a.get("image_url"):
                try:
                    img = download_image(a["image_url"])
                    image_key = f"artists/{aid}/photo.jpg"
                    upload_to_s3(image_key, img, "image/jpeg")
                except Exception as e:
                    print(f"  warn artist image: {e}")
            conn.execute(
                text(
                    """
                INSERT INTO artists (id, name, bio, image_url, genre, monthly_listeners, created_at)
                VALUES (:id, :name, :bio, :image_url, :genre, 0, :created_at)
                """
                ),
                {
                    "id": aid,
                    "name": a["name"],
                    "bio": a.get("bio"),
                    "image_url": f"/artists/{aid}/image" if image_key else None,
                    "genre": a["genre"],
                    "created_at": datetime.now(timezone.utc),
                },
            )
            artist_ids[a["name"]] = aid
            print(f"[+] artist {a['name']}")

        for alb in EXTRA_ALBUMS:
            aid = artist_ids.get(alb["artist_name"])
            if not aid:
                print(f"[!] skip album {alb['title']}: unknown artist")
                continue
            existing = _get_album_id(conn, alb["title"], aid)
            if existing:
                album_ids[(alb["title"], alb["artist_name"])] = existing
                print(f"[exists] album {alb['title']}")
                continue
            alb_id = str(uuid.uuid4())
            cover_key = None
            if alb.get("cover_url"):
                try:
                    img = download_image(alb["cover_url"])
                    cover_key = f"albums/{alb_id}/cover.jpg"
                    upload_to_s3(cover_key, img, "image/jpeg")
                except Exception as e:
                    print(f"  warn album cover: {e}")
            conn.execute(
                text(
                    """
                INSERT INTO albums (id, title, artist_id, cover_url, release_date, genre, total_tracks, created_at)
                VALUES (:id, :title, :artist_id, :cover_url, :release_date, :genre, 1, :created_at)
                """
                ),
                {
                    "id": alb_id,
                    "title": alb["title"],
                    "artist_id": aid,
                    "cover_url": f"/albums/{alb_id}/cover" if cover_key else None,
                    "release_date": alb["release_date"],
                    "genre": alb["genre"],
                    "created_at": datetime.now(timezone.utc),
                },
            )
            album_ids[(alb["title"], alb["artist_name"])] = alb_id
            print(f"[+] album {alb['title']}")

        for t in EXTRA_TRACKS:
            aname = t["artist_name"]
            atitle = t["album_title"]
            aid = artist_ids.get(aname)
            alb_id = album_ids.get((atitle, aname))
            if not aid or not alb_id:
                print(f"[!] skip track {t['title']}: missing artist/album")
                continue

            tid_existing = _get_track_id(conn, t["title"], aid, alb_id)
            if tid_existing:
                print(f"[exists] track {t['title']}")
                continue

            path = SONGS_DIR / t["audio_file"]
            if not path.is_file():
                print(f"[!] skip {t['title']}: file not found: {path}")
                continue

            audio_data = path.read_bytes()
            tid = str(uuid.uuid4())
            audio_key = f"tracks/{tid}/audio.mp3"
            upload_to_s3(audio_key, audio_data, "audio/mpeg")

            cov = conn.execute(
                text("SELECT cover_url FROM albums WHERE id = :id"), {"id": alb_id}
            ).fetchone()
            cover = cov[0] if cov else None

            conn.execute(
                text(
                    """
                INSERT INTO tracks (id, title, artist_id, album_id, duration, audio_url, audio_key,
                    cover_url, genre, bpm, play_count, like_count, popularity, created_at)
                VALUES (:id, :title, :artist_id, :album_id, :duration, :audio_url, :audio_key,
                    :cover_url, :genre, :bpm, 0, 0, 0, :created_at)
                """
                ),
                {
                    "id": tid,
                    "title": t["title"],
                    "artist_id": aid,
                    "album_id": alb_id,
                    "duration": t["duration"],
                    "audio_url": f"/tracks/{tid}/stream",
                    "audio_key": audio_key,
                    "cover_url": cover,
                    "genre": t["genre"],
                    "bpm": t.get("bpm"),
                    "created_at": datetime.now(timezone.utc),
                },
            )
            print(f"[+] track {t['title']} ({tid})")
            new_track_ids.append(tid)

            lid = str(uuid.uuid4())
            synced = t.get("synced_lyrics")
            conn.execute(
                text(
                    """
                INSERT INTO lyrics (id, track_id, text, synced_lyrics, is_synced, language, created_at)
                VALUES (:id, :track_id, :text, :synced, :is_synced, :lang, :created_at)
                """
                ),
                {
                    "id": lid,
                    "track_id": tid,
                    "text": t["lyrics"],
                    "synced": synced,
                    "is_synced": bool(synced),
                    "lang": t.get("language", "en"),
                    "created_at": datetime.now(timezone.utc),
                },
            )
            print(f"  lyrics id={lid} synced={bool(synced)}")
            new_lyrics_ids.append(lid)

            _insert_spectral_hashes(conn, tid, audio_data)

    print("\n=== Celery: fingerprints + NLP ===")
    for tid in new_track_ids:
        generate_fingerprint_task.delay(tid)
        print(f"  queued fingerprint {tid}")
    for lid in new_lyrics_ids:
        analyze_lyrics_task.delay(lid)
        print(f"  queued lyrics analysis {lid}")

    print("\nDone. Invalidate recognition cache (restart API or wait TTL) if needed.")


if __name__ == "__main__":
    main()
