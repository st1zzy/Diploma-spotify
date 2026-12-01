#!/usr/bin/env python3
"""
Fill real track/album/artist artwork from Spotify API.

Usage (inside backend container):
  python scripts/enrich_covers_from_spotify.py

Optional:
  SPOTIFY_ENRICH_LIMIT=200 python scripts/enrich_covers_from_spotify.py
"""
from __future__ import annotations

import asyncio
import os
import sys
from difflib import SequenceMatcher
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import selectinload

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.database import async_session_factory
from app.models.track import Track
from app.services.spotify_service import get_spotify_service


def _name_ratio(a: str, b: str) -> float:
    return SequenceMatcher(None, (a or "").strip().lower(), (b or "").strip().lower()).ratio()


def _is_placeholder_cover(url: str | None) -> bool:
    return bool(url and "api.dicebear.com" in url)


async def main() -> None:
    spotify = get_spotify_service()
    limit = int(os.getenv("SPOTIFY_ENRICH_LIMIT", "0") or 0)

    async with async_session_factory() as db:
        query = (
            select(Track)
            .options(selectinload(Track.artist), selectinload(Track.album))
            .where((Track.cover_url.is_(None)) | (Track.cover_url.ilike("%api.dicebear.com%")))
            .order_by(Track.created_at.desc())
        )
        result = await db.execute(query)
        tracks = result.scalars().all()

        if limit > 0:
            tracks = tracks[:limit]

        updated_track_cover = 0
        updated_album_cover = 0
        updated_artist_image = 0
        skipped_no_match = 0
        skipped_low_conf = 0
        errors = 0

        for idx, track in enumerate(tracks, start=1):
            artist_name = track.artist.name if track.artist else ""
            try:
                enriched = await spotify.enrich_track(track.title, artist_name)
            except Exception as e:
                print(f"[{idx}/{len(tracks)}] error {artist_name} - {track.title}: {e}")
                errors += 1
                continue

            if not enriched:
                skipped_no_match += 1
                continue

            sp_track = enriched.get("track") or {}
            sp_artist = enriched.get("artist") or {}

            sp_title = sp_track.get("title") or ""
            sp_artist_name = sp_track.get("artist_name") or ""
            title_ratio = _name_ratio(track.title, sp_title)
            artist_ratio = _name_ratio(artist_name, sp_artist_name)
            if title_ratio < 0.66 or artist_ratio < 0.66:
                skipped_low_conf += 1
                continue

            changed = False
            new_cover = sp_track.get("cover_url")
            if new_cover and (not track.cover_url or _is_placeholder_cover(track.cover_url)):
                track.cover_url = new_cover
                changed = True
                updated_track_cover += 1

            if track.album and new_cover and (not track.album.cover_url or _is_placeholder_cover(track.album.cover_url)):
                track.album.cover_url = new_cover
                changed = True
                updated_album_cover += 1

            artist_image = sp_artist.get("image_url")
            if track.artist and artist_image and not track.artist.image_url:
                track.artist.image_url = artist_image
                changed = True
                updated_artist_image += 1

            if changed:
                print(
                    f"[{idx}/{len(tracks)}] updated: {artist_name} - {track.title} "
                    f"(title={title_ratio:.2f}, artist={artist_ratio:.2f})"
                )

        await db.commit()

    print("\n=== Spotify cover enrichment done ===")
    print(f"track covers updated: {updated_track_cover}")
    print(f"album covers updated: {updated_album_cover}")
    print(f"artist images updated: {updated_artist_image}")
    print(f"skipped (not found): {skipped_no_match}")
    print(f"skipped (low confidence): {skipped_low_conf}")
    print(f"errors: {errors}")


if __name__ == "__main__":
    asyncio.run(main())
