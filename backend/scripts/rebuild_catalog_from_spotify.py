"""
Rebuild catalog from Spotify playlist + YouTube audio + LRCLIB lyrics.

Usage:
  python scripts/rebuild_catalog_from_spotify.py --playlist-id 37i9dQZF1DXcBWIGoYBM5M --limit 25
"""
from __future__ import annotations

import argparse
import asyncio
import os
import re
import subprocess
import sys
import tempfile
import uuid
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote_plus

import httpx
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, "/app" if os.path.isdir("/app") else str(Path(__file__).resolve().parents[1]))

from app.core.config import get_settings  # noqa: E402
from app.models.artist import Artist  # noqa: E402
from app.models.album import Album  # noqa: E402
from app.models.track import Track  # noqa: E402
from app.models.lyrics import Lyrics  # noqa: E402
from app.services.s3_service import S3Service  # noqa: E402
from app.services.spotify_service import get_spotify_service  # noqa: E402
from app.celery_app import analyze_lyrics_task, generate_fingerprint_task  # noqa: E402


def _slug(text: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9а-яА-Я_-]+", "-", text).strip("-")
    return cleaned[:120] or "track"


def _generate_artist_bio(artist_name: str, genre: str | None = None) -> str:
    """
    Fallback bio used when we don't have a real biography source.
    This guarantees `Artist.bio` is not null so artist profiles render.
    """
    genre_part = f" in {genre}" if genre else ""
    return f"{artist_name} is an artist on Spotify{genre_part}."


def _parse_spotify_release_date(value: Any) -> date | None:
    """Normalize Spotify album release_date into a `date` for our ORM model."""
    if value is None:
        return None

    # Spotify may return:
    # - "YYYY-MM-DD"
    # - "YYYY"
    if isinstance(value, str):
        v = value.strip()
        if not v:
            return None

        if re.match(r"^\d{4}$", v):
            return date(int(v), 1, 1)

        try:
            # Handles "YYYY-MM-DD"
            return datetime.fromisoformat(v).date()
        except ValueError:
            return None

    if isinstance(value, datetime):
        return value.date()

    return None


async def fetch_lyrics(artist: str, title: str) -> dict[str, Any] | None:
    """Fetch plain and synced lyrics from LRCLIB."""
    query_url = (
        "https://lrclib.net/api/search"
        f"?track_name={quote_plus(title)}&artist_name={quote_plus(artist)}"
    )
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.get(query_url)
            response.raise_for_status()
            rows = response.json()
    except Exception:
        return None

    if not isinstance(rows, list) or not rows:
        return None

    # Prefer entries that include synced lyrics.
    best = None
    for row in rows:
        if not isinstance(row, dict):
            continue
        if row.get("syncedLyrics"):
            best = row
            break
        if best is None:
            best = row

    if not best:
        return None

    plain = best.get("plainLyrics")
    synced = best.get("syncedLyrics")
    if not plain and synced:
        plain = re.sub(r"\[[0-9:.]+\]", "", synced)
    if not plain:
        return None

    return {
        "text": plain.strip(),
        "synced_lyrics": synced.strip() if isinstance(synced, str) and synced.strip() else None,
        "is_synced": bool(synced and isinstance(synced, str) and synced.strip()),
        "language": best.get("language"),
    }


def download_audio_to_mp3(query: str, output_path: str) -> None:
    """Download best audio with yt-dlp and convert to mp3."""
    cmd = [
        "yt-dlp",
        f"ytsearch1:{query}",
        "--extract-audio",
        "--audio-format",
        "mp3",
        "--audio-quality",
        "0",
        "-o",
        output_path,
        "--no-playlist",
    ]
    subprocess.run(cmd, check=True, capture_output=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--playlist-id", required=False)
    parser.add_argument("--seed-query", action="append", default=[])
    parser.add_argument("--limit", type=int, default=25)
    args = parser.parse_args()

    if args.limit < 1:
        raise ValueError("limit must be positive")

    settings = get_settings()
    sync_url = settings.DATABASE_URL_SYNC or settings.DATABASE_URL.replace("+asyncpg", "")
    engine = create_engine(sync_url)
    Session = sessionmaker(bind=engine)
    s3 = S3Service()
    spotify = get_spotify_service()

    playlist_tracks: list[dict[str, Any]] = []
    if args.playlist_id:
        try:
            playlist_tracks = asyncio.run(
                spotify.get_playlist_tracks(args.playlist_id, args.limit)
            )
        except Exception as exc:
            print(f"Playlist fetch failed: {exc}")

    if not playlist_tracks:
        queries = args.seed_query or [
            "The Weeknd Blinding Lights",
            "Dua Lipa Levitating",
            "Billie Eilish bad guy",
            "Ed Sheeran Shape of You",
            "Imagine Dragons Believer",
            "Adele Hello",
            "Eminem Lose Yourself",
            "Drake God's Plan",
            "Rihanna Diamonds",
            "Kendrick Lamar HUMBLE",
        ]
        for query in queries[: args.limit]:
            try:
                rows = asyncio.run(spotify.search_track(query, limit=1))
            except Exception as exc:
                print(f"Spotify search failed for '{query}': {exc}")
                continue
            if rows:
                playlist_tracks.append(rows[0])

    if not playlist_tracks:
        print("No tracks found in playlist.")
        return

    created_tracks = 0
    skipped_tracks = 0

    with Session() as session:
        for item in playlist_tracks:
            title = (item.get("title") or "").strip()
            artist_name = (item.get("artist_name") or "").strip()
            if not title or not artist_name:
                skipped_tracks += 1
                continue

            spotify_track_id = item.get("spotify_id")
            spotify_artist_id = item.get("artist_spotify_id")
            spotify_album_id = item.get("album_spotify_id")

            # Upsert artist
            artist = None
            if spotify_artist_id:
                artist = session.execute(
                    select(Artist).where(Artist.spotify_id == spotify_artist_id)
                ).scalar_one_or_none()
            if artist is None:
                artist = session.execute(
                    select(Artist).where(Artist.name == artist_name)
                ).scalar_one_or_none()
            if artist is None:
                artist = Artist(
                    id=uuid.uuid4(),
                    name=artist_name,
                    genre=item.get("genre"),
                    bio=None,
                    image_url=None,
                    spotify_id=spotify_artist_id,
                    created_at=datetime.now(timezone.utc),
                )
                session.add(artist)
                session.flush()

            # Enrich/update artist fields so profile screen can show bio.
            needs_bio = artist.bio is None or str(artist.bio).strip() == ""
            needs_genre = artist.genre is None or str(artist.genre).strip() == ""
            needs_image = artist.image_url is None or str(artist.image_url).strip() == ""

            if spotify_artist_id and (needs_bio or needs_genre or needs_image):
                try:
                    artist_detail = asyncio.run(spotify.get_artist(spotify_artist_id))
                    if needs_genre and artist_detail.get("genre"):
                        # Spotify returns first genre string as "genre"
                        artist.genre = artist_detail.get("genre")
                    if needs_image and artist_detail.get("image_url"):
                        artist.image_url = artist_detail.get("image_url")
                except Exception as exc:
                    print(f"Warning: Could not fetch artist detail for {artist_name}: {exc}")

            if needs_bio:
                artist.bio = _generate_artist_bio(artist_name, artist.genre)

            # Upsert album
            album_title = (item.get("album_title") or "Unknown Album").strip()
            album = None
            if spotify_album_id:
                album = session.execute(
                    select(Album).where(Album.spotify_id == spotify_album_id)
                ).scalar_one_or_none()
            if album is None:
                album = session.execute(
                    select(Album).where(Album.title == album_title, Album.artist_id == artist.id)
                ).scalar_one_or_none()
            if album is None:
                release_date = item.get("release_date")
                release_date_parsed = _parse_spotify_release_date(release_date)
                album = Album(
                    id=uuid.uuid4(),
                    title=album_title,
                    artist_id=artist.id,
                    cover_url=item.get("cover_url"),
                    release_date=release_date_parsed,
                    genre=item.get("genre"),
                    total_tracks=item.get("album_total_tracks") or 0,
                    spotify_id=spotify_album_id,
                    created_at=datetime.now(timezone.utc),
                )
                session.add(album)
                session.flush()

            # Skip existing track by spotify_id if exists
            existing_track = None
            if spotify_track_id:
                existing_track = session.execute(
                    select(Track).where(Track.spotify_id == spotify_track_id)
                ).scalar_one_or_none()
            if existing_track:
                skipped_tracks += 1
                continue

            track = Track(
                id=uuid.uuid4(),
                title=title,
                artist_id=artist.id,
                album_id=album.id,
                duration=float(item.get("duration") or 0),
                genre=item.get("genre"),
                bpm=None,
                cover_url=item.get("cover_url"),
                popularity=int(item.get("popularity") or 0),
                spotify_id=spotify_track_id,
                created_at=datetime.now(timezone.utc),
            )
            session.add(track)
            session.flush()

            # Download audio and upload to S3
            with tempfile.TemporaryDirectory() as tmpdir:
                out_template = os.path.join(tmpdir, "track.%(ext)s")
                yt_query = f"{artist_name} - {title} official audio"
                try:
                    download_audio_to_mp3(yt_query, out_template)
                except Exception as exc:
                    print(f"Failed to download {artist_name} - {title}: {exc}")
                    session.delete(track)
                    session.flush()
                    skipped_tracks += 1
                    continue

                mp3_path = os.path.join(tmpdir, "track.mp3")
                if not os.path.exists(mp3_path):
                    # yt-dlp sometimes keeps original extension; search fallback.
                    files = list(Path(tmpdir).glob("track.*"))
                    if files:
                        mp3_path = str(files[0])

                with open(mp3_path, "rb") as f:
                    audio_data = f.read()
                key = f"tracks/{track.id}/{_slug(artist_name)}-{_slug(title)}.mp3"
                asyncio.run(s3.upload_file(key, audio_data, "audio/mpeg"))
                track.audio_key = key
                track.audio_url = f"/tracks/{track.id}/stream"

            # Fetch lyrics and synced lyrics
            lyrics_payload = asyncio.run(fetch_lyrics(artist_name, title))
            if lyrics_payload:
                lyrics = Lyrics(
                    id=uuid.uuid4(),
                    track_id=track.id,
                    text=lyrics_payload["text"],
                    synced_lyrics=lyrics_payload.get("synced_lyrics"),
                    is_synced=lyrics_payload.get("is_synced", False),
                    language=lyrics_payload.get("language"),
                    created_at=datetime.now(timezone.utc),
                )
                session.add(lyrics)
                session.flush()
                analyze_lyrics_task.delay(str(lyrics.id))

            session.commit()
            generate_fingerprint_task.delay(str(track.id))
            created_tracks += 1
            print(f"Imported: {artist_name} - {title}")

    # Ensure all artists have description (bio) so profiles don't look empty.
    with Session() as session:
        artists_without_bio = session.execute(
            select(Artist).where(Artist.bio.is_(None))
        ).scalars().all()
        for a in artists_without_bio:
            a.bio = _generate_artist_bio(a.name, a.genre)
        session.commit()

    print(
        f"Done. Created tracks: {created_tracks}, skipped: {skipped_tracks}, total processed: {len(playlist_tracks)}"
    )


if __name__ == "__main__":
    main()
