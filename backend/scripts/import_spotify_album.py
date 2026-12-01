#!/usr/bin/env python3
"""
Импорт альбома из Spotify: скачивание аудио (yt-dlp), MinIO, треки/лирика LRCLib,
spectral_hashes + chromaprint (fpcalc), жанры и обложки из Spotify.

Пример (Starboy):
  python scripts/import_spotify_album.py --album-id 2ODvWsOgouMbaA5xf0RkJe

Требования: ffmpeg, fpcalc, yt-dlp (или python -m yt_dlp), переменные БД/S3 как у backend.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path

from sqlalchemy import create_engine, text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import get_settings
from app.ml.spectral_fingerprint import generate_hashes
from app.services.s3_service import S3Service
from app.services.spotify_service import get_spotify_service

settings = get_settings()
sync_url = settings.DATABASE_URL_SYNC or settings.DATABASE_URL.replace("+asyncpg", "")
engine = create_engine(sync_url)
s3 = S3Service()

USER_AGENT_LRCLIB = "MusicServiceImport/1.0"


def parse_release_date(s: str | None) -> date | None:
    if not s:
        return None
    s = s.strip()
    if re.match(r"^\d{4}$", s):
        return date(int(s), 1, 1)
    try:
        return date.fromisoformat(s[:10])
    except ValueError:
        return None


def map_genre(spotify_genres: list[str] | None) -> str:
    if not spotify_genres:
        return "pop"
    g = " ".join(spotify_genres).lower()
    if any(x in g for x in ("hip hop", "rap", "trap")):
        return "hip-hop"
    if any(x in g for x in ("metal", "punk", "grunge")):
        return "rock"
    if any(x in g for x in ("rock", "alternative")) and "indie" not in g:
        return "rock"
    if "indie" in g:
        return "indie"
    if any(x in g for x in ("electronic", "house", "edm", "dance")):
        return "electronic"
    if any(x in g for x in ("pop", "r&b", "rnb", "soul", "contemporary")):
        return "pop"
    return "other"


def build_bio(name: str, genres: list[str] | None) -> str:
    if genres:
        top = ", ".join(genres[:3])
        return f"{name} is an artist on Spotify known for {top}."
    return f"{name} is an artist available on Spotify."


def fetch_lrclib(artist: str, title: str, album_name: str, duration_sec: float) -> tuple[str | None, str | None, bool]:
    params = urllib.parse.urlencode(
        {
            "artist_name": artist,
            "track_name": title,
            "album_name": album_name,
            "duration": int(max(1, round(duration_sec))),
        }
    )
    url = f"https://lrclib.net/api/get?{params}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT_LRCLIB})
        with urllib.request.urlopen(req, timeout=25) as resp:
            if resp.status == 200:
                data = json.loads(resp.read().decode())
                plain = data.get("plainLyrics")
                synced = data.get("syncedLyrics")
                if plain or synced:
                    return plain, synced, bool(synced and str(synced).strip())
    except urllib.error.HTTPError as e:
        if e.code != 404:
            pass
    except Exception:
        pass

    params = urllib.parse.urlencode({"artist_name": artist, "track_name": title})
    url = f"https://lrclib.net/api/search?{params}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT_LRCLIB})
        with urllib.request.urlopen(req, timeout=25) as resp:
            rows = json.loads(resp.read().decode())
    except Exception:
        return None, None, False

    if not isinstance(rows, list) or not rows:
        return None, None, False

    best = None
    for row in rows:
        if isinstance(row, dict) and row.get("syncedLyrics"):
            best = row
            break
        if best is None:
            best = row
    if not best:
        return None, None, False
    plain = best.get("plainLyrics")
    synced = best.get("syncedLyrics")
    if not plain and synced:
        plain = re.sub(r"\[[0-9:.]+\]", "", synced)
    is_synced = bool(synced and str(synced).strip())
    return plain, synced, is_synced


def ffprobe_duration(path: Path) -> float:
    try:
        r = subprocess.run(
            ["ffprobe", "-v", "quiet", "-show_entries", "format=duration", "-of", "json", str(path)],
            capture_output=True,
            text=True,
            timeout=120,
        )
        data = json.loads(r.stdout)
        return round(float(data["format"]["duration"]), 2)
    except Exception:
        return 0.0


def chromaprint_raw(path: Path) -> tuple[list | None, int]:
    try:
        r = subprocess.run(
            ["fpcalc", "-raw", "-json", "-length", "0", str(path)],
            capture_output=True,
            text=True,
            timeout=180,
        )
        if r.returncode != 0:
            return None, 0
        data = json.loads(r.stdout)
        fp = data.get("fingerprint") or []
        dur = int(data.get("duration", 0))
        return (fp if fp else None, dur)
    except Exception:
        return None, 0


def insert_spectral_for_bytes(conn, track_id: str, audio_data: bytes) -> int:
    pairs = generate_hashes(audio_data)
    n = 0
    for h, toff in pairs:
        conn.execute(
            text(
                "INSERT INTO spectral_hashes (hash_value, track_id, time_offset) VALUES (:h, :tid, :toff)"
            ),
            {"h": int(h), "tid": track_id, "toff": float(toff)},
        )
        n += 1
    return n


def ytdlp_base() -> list[str]:
    if shutil.which("yt-dlp"):
        return ["yt-dlp"]
    return [sys.executable, "-m", "yt_dlp"]


def download_mp3(artist: str, title: str, out_template: str) -> None:
    query = f"{artist} - {title} official audio"
    cmd = ytdlp_base() + [
        f"ytsearch1:{query}",
        "--extract-audio",
        "--audio-format",
        "mp3",
        "--audio-quality",
        "0",
        "-o",
        out_template,
        "--no-playlist",
    ]
    subprocess.run(cmd, check=True, capture_output=True, text=True)


def guess_lang(title: str) -> str:
    return "ru" if re.search(r"[\u0400-\u04FF]", title) else "en"


async def run_import(album_id: str, dry_run: bool, limit: int | None) -> None:
    spotify = get_spotify_service()
    parsed_album, tracks = await spotify.get_album_with_tracks(album_id)
    album_title = parsed_album.get("title") or "Unknown"
    cover_url = parsed_album.get("cover_url")
    release_date = parse_release_date(parsed_album.get("release_date"))
    artist_spotify_id = parsed_album.get("artist_spotify_id")
    artist_name = parsed_album.get("artist_name") or "Unknown Artist"

    if limit:
        tracks = tracks[:limit]

    artist_detail = None
    if artist_spotify_id:
        try:
            artist_detail = await spotify.get_artist(artist_spotify_id)
        except Exception:
            pass

    genres = (artist_detail or {}).get("genres") or []
    genre_main = map_genre(genres)
    image_url = (artist_detail or {}).get("image_url")
    monthly = int((artist_detail or {}).get("followers") or 0)

    print(f"Album: {album_title} ({len(tracks)} tracks)")
    print(f"Artist: {artist_name}  genre→{genre_main}  spotify_genres={genres[:5]}")

    new_lyrics_ids: list[str] = []

    with engine.connect() as conn:
        row = None
        if artist_spotify_id:
            row = conn.execute(
                text("SELECT id FROM artists WHERE spotify_id = :s LIMIT 1"),
                {"s": artist_spotify_id},
            ).fetchone()
        if row:
            artist_id = str(row[0])
        else:
            row = conn.execute(
                text("SELECT id FROM artists WHERE lower(trim(name)) = lower(trim(:n)) LIMIT 1"),
                {"n": artist_name},
            ).fetchone()
            artist_id = str(row[0]) if row else None

    if dry_run:
        for i, tr in enumerate(tracks, 1):
            print(f"  [{i}] {tr.get('title')}  spotify={tr.get('spotify_id')}")
        print("dry-run: no DB changes")
        return

    with engine.begin() as conn:
        if not artist_id:
            artist_id = str(uuid.uuid4())
            conn.execute(
                text(
                    """
                INSERT INTO artists (id, name, bio, image_url, genre, monthly_listeners, spotify_id, created_at)
                VALUES (:id, :name, :bio, :img, :genre, :ml, :sid, :ca)
                """
                ),
                {
                    "id": artist_id,
                    "name": artist_name,
                    "bio": build_bio(artist_name, genres),
                    "img": image_url,
                    "genre": genre_main,
                    "ml": monthly,
                    "sid": artist_spotify_id,
                    "ca": datetime.now(timezone.utc),
                },
            )
            print(f"[+] Artist created {artist_id}")
        else:
            conn.execute(
                text(
                    """
                UPDATE artists SET bio = COALESCE(bio, :bio), image_url = COALESCE(image_url, :img),
                  genre = COALESCE(genre, :genre), monthly_listeners = GREATEST(monthly_listeners, :ml),
                  spotify_id = COALESCE(spotify_id, :sid)
                WHERE id = :id
                """
                ),
                {
                    "id": artist_id,
                    "bio": build_bio(artist_name, genres),
                    "img": image_url,
                    "genre": genre_main,
                    "ml": monthly,
                    "sid": artist_spotify_id,
                },
            )

        row = conn.execute(
            text("SELECT id FROM albums WHERE spotify_id = :s LIMIT 1"),
            {"s": album_id},
        ).fetchone()
        if row:
            album_row_id = str(row[0])
            conn.execute(
                text(
                    "UPDATE albums SET cover_url = COALESCE(cover_url, :c), release_date = COALESCE(release_date, :rd), "
                    "genre = COALESCE(genre, :g), total_tracks = :tt WHERE id = :id"
                ),
                {
                    "id": album_row_id,
                    "c": cover_url,
                    "rd": release_date,
                    "g": genre_main,
                    "tt": len(tracks),
                },
            )
        else:
            album_row_id = str(uuid.uuid4())
            conn.execute(
                text(
                    """
                INSERT INTO albums (id, title, artist_id, cover_url, release_date, genre, total_tracks, spotify_id, created_at)
                VALUES (:id, :title, :aid, :c, :rd, :g, :tt, :sid, :ca)
                """
                ),
                {
                    "id": album_row_id,
                    "title": album_title,
                    "aid": artist_id,
                    "c": cover_url,
                    "rd": release_date,
                    "g": genre_main,
                    "tt": len(tracks),
                    "sid": album_id,
                    "ca": datetime.now(timezone.utc),
                },
            )
            print(f"[+] Album created {album_row_id}")

    imported = 0
    skipped = 0
    errors = 0

    for idx, tr in enumerate(tracks, 1):
        sp_id = tr.get("spotify_id")
        title = (tr.get("title") or "").strip()
        if not title or not sp_id:
            continue

        with engine.connect() as c2:
            ex = c2.execute(
                text("SELECT id FROM tracks WHERE spotify_id = :s LIMIT 1"),
                {"s": sp_id},
            ).fetchone()
        if ex:
            print(f"[{idx}/{len(tracks)}] skip (exists): {title}")
            skipped += 1
            continue

        print(f"[{idx}/{len(tracks)}] download: {title}")
        try:
            with tempfile.TemporaryDirectory() as tmp:
                tmpl = str(Path(tmp) / "t.%(ext)s")
                download_mp3(artist_name, title, tmpl)
                mp3s = list(Path(tmp).glob("*.mp3"))
                if not mp3s:
                    print(f"  [!] no mp3 in tmp")
                    errors += 1
                    continue
                path = mp3s[0]
                duration = ffprobe_duration(path)
                if duration <= 0:
                    duration = float(tr.get("duration") or 180)
                audio_data = path.read_bytes()

                plain, synced, is_synced = fetch_lrclib(artist_name, title, album_title, duration)
                time.sleep(0.35)
                if not plain:
                    plain = f"[Lyrics unavailable — {title}]"

                tid = str(uuid.uuid4())
                audio_key = f"tracks/{tid}/audio.mp3"
                s3.client.put_object(
                    Bucket=s3.bucket,
                    Key=audio_key,
                    Body=audio_data,
                    ContentType="audio/mpeg",
                )

                popularity = int(tr.get("popularity") or 0)
                tr_cover = tr.get("cover_url") or cover_url

                with engine.begin() as conn:
                    conn.execute(
                        text(
                            """
                    INSERT INTO tracks (id, title, artist_id, album_id, duration, audio_url, audio_key,
                        cover_url, genre, bpm, play_count, like_count, popularity, spotify_id, created_at)
                    VALUES (:id, :title, :artist_id, :album_id, :duration, :audio_url, :audio_key,
                        :cover_url, :genre, NULL, 0, 0, :popularity, :spotify_id, :created_at)
                    """
                        ),
                        {
                            "id": tid,
                            "title": title,
                            "artist_id": artist_id,
                            "album_id": album_row_id,
                            "duration": duration,
                            "audio_url": f"/tracks/{tid}/stream",
                            "audio_key": audio_key,
                            "cover_url": tr_cover,
                            "genre": genre_main,
                            "popularity": popularity,
                            "spotify_id": sp_id,
                            "created_at": datetime.now(timezone.utc),
                        },
                    )

                    lid = str(uuid.uuid4())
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
                            "text": plain,
                            "synced": synced,
                            "is_synced": is_synced,
                            "lang": guess_lang(title),
                            "created_at": datetime.now(timezone.utc),
                        },
                    )
                    new_lyrics_ids.append(lid)

                    n_spec = insert_spectral_for_bytes(conn, tid, audio_data)
                    fp_raw, fp_dur = chromaprint_raw(path)
                    if fp_raw:
                        fp_id = str(uuid.uuid4())
                        conn.execute(
                            text(
                                """
                        INSERT INTO audio_fingerprints (id, track_id, fingerprint_hash, "offset", duration, created_at)
                        VALUES (:id, :tid, :h, 0, :dur, :created_at)
                        """
                            ),
                            {
                                "id": fp_id,
                                "tid": tid,
                                "h": json.dumps(fp_raw),
                                "dur": fp_dur or int(duration),
                                "created_at": datetime.now(timezone.utc),
                            },
                        )
                    print(f"  [ok] spectral={n_spec} fp={'yes' if fp_raw else 'no'} s3={audio_key}")
                imported += 1
        except subprocess.CalledProcessError as e:
            print(f"  [!] yt-dlp: {e.stderr[:400] if e.stderr else e}")
            errors += 1
        except Exception as e:
            print(f"  [!] {e}")
            errors += 1

    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE albums SET total_tracks = (SELECT count(*) FROM tracks WHERE album_id = :aid) WHERE id = :aid"
            ),
            {"aid": album_row_id},
        )

    if new_lyrics_ids:
        try:
            from app.celery_app import analyze_lyrics_task

            for lid in new_lyrics_ids:
                analyze_lyrics_task.delay(lid)
            print(f"\nQueued analyze_lyrics_task: {len(new_lyrics_ids)}")
        except Exception as e:
            print(f"Celery queue failed (optional): {e}")

    print(f"\n=== imported={imported} skipped_existing={skipped} errors={errors}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--album-id",
        default="2ODvWsOgouMbaA5xf0RkJe",
        help="Spotify album id (default: The Weeknd — Starboy)",
    )
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--limit", type=int, default=None, help="Only first N tracks (testing)")
    args = ap.parse_args()
    asyncio.run(run_import(args.album_id, args.dry_run, args.limit))


if __name__ == "__main__":
    main()
