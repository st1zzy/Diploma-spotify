"""
Import Spotify playlist metadata (artists/albums/tracks) + LRCLIB lyrics.

This script intentionally does NOT download audio from third-party sources.
It keeps the catalog legal-safe and useful for browsing/search/lyrics flows.

Usage:
  python scripts/import_spotify_metadata.py --playlist-id 37i9dQZF1E8BWwVBuM0v11 --limit 200
"""
from __future__ import annotations

import argparse
import asyncio
import os
import re
import sys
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
from app.models.album import Album  # noqa: E402
from app.models.artist import Artist  # noqa: E402
from app.models.lyrics import Lyrics  # noqa: E402
from app.models.track import Track  # noqa: E402
from app.services.spotify_service import get_spotify_service  # noqa: E402
from app.celery_app import analyze_lyrics_task  # noqa: E402


def _generate_artist_bio(artist_name: str, genre: str | None = None) -> str:
    genre_part = f" in {genre}" if genre else ""
    return f"{artist_name} is an artist on Spotify{genre_part}."


def _parse_spotify_release_date(value: Any) -> date | None:
    if value is None:
        return None
    if isinstance(value, str):
        v = value.strip()
        if not v:
            return None
        if re.match(r"^\d{4}$", v):
            return date(int(v), 1, 1)
        try:
            return datetime.fromisoformat(v).date()
        except ValueError:
            return None
    if isinstance(value, datetime):
        return value.date()
    return None


async def fetch_lyrics(artist: str, title: str) -> dict[str, Any] | None:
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


def _upsert_artist(session, spotify, item: dict[str, Any]) -> Artist | None:
    artist_name = (item.get("artist_name") or "").strip()
    if not artist_name:
        return None

    spotify_artist_id = item.get("artist_spotify_id")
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

    needs_bio = artist.bio is None or str(artist.bio).strip() == ""
    needs_genre = artist.genre is None or str(artist.genre).strip() == ""
    needs_image = artist.image_url is None or str(artist.image_url).strip() == ""
    if spotify_artist_id and (needs_bio or needs_genre or needs_image):
        try:
            artist_detail = asyncio.run(spotify.get_artist(spotify_artist_id))
            if needs_genre and artist_detail.get("genre"):
                artist.genre = artist_detail.get("genre")
            if needs_image and artist_detail.get("image_url"):
                artist.image_url = artist_detail.get("image_url")
        except Exception:
            pass
    if needs_bio:
        artist.bio = _generate_artist_bio(artist.name, artist.genre)
    return artist


def _upsert_album(session, item: dict[str, Any], artist_id: uuid.UUID) -> Album:
    album_title = (item.get("album_title") or "Unknown Album").strip()
    spotify_album_id = item.get("album_spotify_id")
    album = None
    if spotify_album_id:
        album = session.execute(
            select(Album).where(Album.spotify_id == spotify_album_id)
        ).scalar_one_or_none()
    if album is None:
        album = session.execute(
            select(Album).where(Album.title == album_title, Album.artist_id == artist_id)
        ).scalar_one_or_none()

    if album is None:
        album = Album(
            id=uuid.uuid4(),
            title=album_title,
            artist_id=artist_id,
            cover_url=item.get("cover_url"),
            release_date=_parse_spotify_release_date(item.get("release_date")),
            genre=item.get("genre"),
            total_tracks=item.get("album_total_tracks") or 0,
            spotify_id=spotify_album_id,
            created_at=datetime.now(timezone.utc),
        )
        session.add(album)
        session.flush()
    return album


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--playlist-id", required=False)
    parser.add_argument("--seed-query", action="append", default=[])
    parser.add_argument("--limit", type=int, default=200)
    args = parser.parse_args()

    if args.limit < 1:
        raise ValueError("limit must be positive")

    settings = get_settings()
    sync_url = settings.DATABASE_URL_SYNC or settings.DATABASE_URL.replace("+asyncpg", "")
    engine = create_engine(sync_url)
    Session = sessionmaker(bind=engine)
    spotify = get_spotify_service()

    playlist_tracks: list[dict[str, Any]] = []
    if args.playlist_id:
        try:
            playlist_tracks = asyncio.run(
                spotify.get_playlist_tracks(args.playlist_id, args.limit),
            )
        except Exception as exc:
            print(f"Playlist fetch failed: {exc}")

    if not playlist_tracks and args.seed_query:
        print("Falling back to Spotify search by seed queries...")
        for query in args.seed_query[: args.limit]:
            try:
                rows = asyncio.run(spotify.search_track(query, limit=1))
            except Exception as exc:
                print(f"Search failed for '{query}': {exc}")
                continue
            if rows:
                playlist_tracks.append(rows[0])

    if not playlist_tracks:
        print("No tracks found in playlist.")
        return

    created_tracks = 0
    skipped_tracks = 0
    lyrics_added = 0
    synced_added = 0

    with Session() as session:
        for item in playlist_tracks:
            title = (item.get("title") or "").strip()
            artist_name = (item.get("artist_name") or "").strip()
            if not title or not artist_name:
                skipped_tracks += 1
                continue

            spotify_track_id = item.get("spotify_id")
            if spotify_track_id:
                existing = session.execute(
                    select(Track).where(Track.spotify_id == spotify_track_id)
                ).scalar_one_or_none()
                if existing:
                    skipped_tracks += 1
                    continue

            artist = _upsert_artist(session, spotify, item)
            if artist is None:
                skipped_tracks += 1
                continue
            album = _upsert_album(session, item, artist.id)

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
                audio_key=None,
                audio_url=None,
            )
            session.add(track)
            session.flush()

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
                lyrics_added += 1
                if lyrics.is_synced:
                    synced_added += 1

            session.commit()
            created_tracks += 1
            print(f"Imported metadata: {artist_name} - {title}")

    print(
        "Done. "
        f"Created tracks: {created_tracks}, "
        f"skipped: {skipped_tracks}, "
        f"lyrics: {lyrics_added}, "
        f"synced_lyrics: {synced_added}, "
        f"total processed: {len(playlist_tracks)}"
    )


if __name__ == "__main__":
    main()
