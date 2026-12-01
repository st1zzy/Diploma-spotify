#!/usr/bin/env python3
"""
Seed curated (featured) playlists: Kazakh Hits, Russian Hits.

Uses the first existing user as owner. Playlists are marked with
[featured] in description so the public /playlists/featured endpoint
can filter them.

Usage (inside backend container):
  python scripts/seed_curated_playlists.py
"""
from __future__ import annotations

import asyncio
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select, text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.database import async_session_factory
from app.models.playlist import Playlist, PlaylistTrack
from app.models.track import Track
from app.models.artist import Artist
from app.models.lyrics import Lyrics


KZ_ARTISTS = {
    "ALEM", "Almás", "Ayau", "Darkhan Juzz", "Moldanazar",
    "Yerbolat Qudaibergenov", "Kairat Nurtas", "Айқын Толепберген",
    "hatikoali",
}

RU_LANGUAGES = {"ru"}


async def _get_owner_id(db) -> uuid.UUID:
    result = await db.execute(text("SELECT id FROM users ORDER BY created_at LIMIT 1"))
    row = result.first()
    if not row:
        raise RuntimeError("No users in the database — create at least one before seeding playlists.")
    return row[0]


async def _kz_track_ids(db) -> list[uuid.UUID]:
    result = await db.execute(
        select(Track.id)
        .join(Artist, Artist.id == Track.artist_id)
        .outerjoin(Lyrics, Lyrics.track_id == Track.id)
        .where(
            (Artist.name.in_(KZ_ARTISTS)) | (Lyrics.language == "kk")
        )
        .order_by(Track.play_count.desc(), Track.title)
    )
    return [r[0] for r in result.all()]


async def _ru_track_ids(db) -> list[uuid.UUID]:
    result = await db.execute(
        select(Track.id)
        .join(Lyrics, Lyrics.track_id == Track.id)
        .where(Lyrics.language.in_(RU_LANGUAGES))
        .order_by(Track.play_count.desc(), Track.title)
        .limit(30)
    )
    return [r[0] for r in result.all()]


async def _upsert_playlist(db, owner_id: uuid.UUID, title: str, description: str,
                            cover_url: str, track_ids: list[uuid.UUID]) -> None:
    existing = await db.execute(
        select(Playlist).where(Playlist.title == title, Playlist.user_id == owner_id)
    )
    playlist = existing.scalar_one_or_none()

    if playlist:
        print(f"  Playlist '{title}' already exists — updating tracks and cover")
        playlist.cover_url = cover_url
        playlist.description = description
        playlist.is_public = True
        await db.execute(text("DELETE FROM playlist_tracks WHERE playlist_id = :pid"), {"pid": playlist.id})
    else:
        playlist = Playlist(
            user_id=owner_id,
            title=title,
            description=description,
            cover_url=cover_url,
            is_public=True,
        )
        db.add(playlist)
        await db.flush()
        print(f"  Created playlist '{title}' ({playlist.id})")

    for pos, tid in enumerate(track_ids, 1):
        db.add(PlaylistTrack(playlist_id=playlist.id, track_id=tid, position=pos))

    print(f"  Added {len(track_ids)} tracks")


async def main() -> None:
    async with async_session_factory() as db:
        owner_id = await _get_owner_id(db)
        print(f"Using owner: {owner_id}\n")

        kz_ids = await _kz_track_ids(db)
        await _upsert_playlist(
            db, owner_id,
            title="Қазақ хиттері",
            description="[featured] Лучшие казахские треки",
            cover_url="https://i.scdn.co/image/ab67616d0000b27387c67adaa029fc8c5f899986",
            track_ids=kz_ids,
        )

        print()

        ru_ids = await _ru_track_ids(db)
        ru_cover = "https://i.scdn.co/image/ab67616d0000b273f07a9b2eb35f448727bfdaea"
        if ru_ids:
            first = await db.get(Track, ru_ids[0])
            if first and first.cover_url and "scdn.co" in first.cover_url:
                ru_cover = first.cover_url
        await _upsert_playlist(
            db, owner_id,
            title="Русские хиты",
            description="[featured] Лучшие русские треки",
            cover_url=ru_cover,
            track_ids=ru_ids,
        )

        await db.commit()

    print("\nDone!")


if __name__ == "__main__":
    asyncio.run(main())
