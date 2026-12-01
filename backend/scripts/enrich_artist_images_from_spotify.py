#!/usr/bin/env python3
"""
Fill missing artist.image_url from Spotify (search + optional fallbacks).

Handles:
- Composite names like "A & B" by trying each segment.
- Known transliteration aliases where Latin vs Cyrillic breaks SequenceMatcher.

Usage (inside backend container):
  python scripts/enrich_artist_images_from_spotify.py
"""
from __future__ import annotations

import asyncio
import sys
from difflib import SequenceMatcher
from pathlib import Path

from sqlalchemy import or_, select

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.database import async_session_factory
from app.models.artist import Artist
from app.services.spotify_service import get_spotify_service

# Latin / display name -> Spotify search query (when direct match fails).
SEARCH_ALIASES: dict[str, str] = {
    "Serebryanaya Svadba": "Серебряная свадьба",
}


def _build_artist_bio(name: str, genres: list[str] | None = None) -> str:
    if genres:
        top = ", ".join(genres[:3])
        return f"{name} is an artist on Spotify known for {top}."
    return f"{name} is an artist available on Spotify."


def _normalize_name(name: str) -> str:
    return " ".join((name or "").strip().lower().split())


def _pick_best_artist_match(local_name: str, rows: list[dict]) -> dict | None:
    if not rows:
        return None
    local_norm = _normalize_name(local_name)
    exact = [row for row in rows if _normalize_name(row.get("name", "")) == local_norm]
    if exact:
        return exact[0]
    starts = [row for row in rows if _normalize_name(row.get("name", "")).startswith(local_norm)]
    if starts:
        return starts[0]
    best = max(
        rows,
        key=lambda row: SequenceMatcher(
            None,
            local_norm,
            _normalize_name(row.get("name", "")),
        ).ratio(),
    )
    score = SequenceMatcher(None, local_norm, _normalize_name(best.get("name", ""))).ratio()
    if score < 0.72:
        return None
    return best


def _split_collaboration(name: str) -> list[str]:
    n = (name or "").strip()
    if not n:
        return []
    for sep in (" & ", " feat. ", " feat ", " x ", " X "):
        if sep in n:
            return [p.strip() for p in n.replace(" feat. ", " & ").split(" & ") if p.strip()]
    return [n]


async def _first_artist_with_image(spotify, query: str) -> dict | None:
    rows = await spotify.search_artist(query, limit=5)
    for row in rows:
        if row.get("image_url"):
            return row
    return None


async def resolve_spotify_artist_row(spotify, local_name: str) -> dict | None:
    """Return a Spotify-parsed artist dict with image_url when possible."""
    if local_name in SEARCH_ALIASES:
        q = SEARCH_ALIASES[local_name]
        rows = await spotify.search_artist(q, limit=5)
        for row in rows:
            if row.get("image_url"):
                return row
        return None

    rows = await spotify.search_artist(local_name, limit=5)
    picked = _pick_best_artist_match(local_name, rows)
    if picked and picked.get("image_url"):
        return picked

    # Composite: try each billed artist (e.g. Kendrick Lamar & SZA).
    for part in _split_collaboration(local_name):
        if part == local_name:
            continue
        sub = await _first_artist_with_image(spotify, part)
        if sub:
            return sub

    return None


async def main() -> None:
    spotify = get_spotify_service()
    updated = 0
    skipped = 0
    errors = 0

    async with async_session_factory() as db:
        result = await db.execute(
            select(Artist).where(or_(Artist.image_url.is_(None), Artist.image_url == "")).order_by(Artist.name)
        )
        artists = result.scalars().all()

        all_rows = await db.execute(select(Artist))
        all_artists = all_rows.scalars().all()
        owner_by_spotify_id: dict[str, object] = {a.spotify_id: a.id for a in all_artists if a.spotify_id}

        for artist in artists:
            try:
                row = None
                if artist.spotify_id:
                    try:
                        row = await spotify.get_artist(artist.spotify_id)
                    except Exception:
                        row = None
                if not row or not row.get("image_url"):
                    row = await resolve_spotify_artist_row(spotify, artist.name)

                if not row or not row.get("image_url"):
                    print(f"[skip] no image on Spotify: {artist.name}")
                    skipped += 1
                    continue

                candidate_id = row.get("spotify_id")
                if candidate_id:
                    owner = owner_by_spotify_id.get(candidate_id)
                    if owner and owner != artist.id:
                        print(f"[skip] spotify_id conflict {candidate_id}: {artist.name}")
                        skipped += 1
                        continue
                    if not artist.spotify_id:
                        artist.spotify_id = candidate_id
                        owner_by_spotify_id[candidate_id] = artist.id

                artist.image_url = row["image_url"]
                if row.get("followers") is not None:
                    artist.monthly_listeners = row["followers"]
                if row.get("genre") and not artist.genre:
                    artist.genre = row["genre"]
                artist.bio = _build_artist_bio(artist.name, row.get("genres") or [])

                print(f"[ok] {artist.name} <- {row.get('name')}")
                updated += 1
            except Exception as e:
                print(f"[error] {artist.name}: {e}")
                errors += 1

        await db.commit()

    print("\n=== Artist image enrichment ===")
    print(f"updated: {updated}")
    print(f"skipped: {skipped}")
    print(f"errors: {errors}")


if __name__ == "__main__":
    asyncio.run(main())
