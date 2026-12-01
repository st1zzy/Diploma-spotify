#!/usr/bin/env python3
"""
Fill real cover_url for ALL tracks (and albums) from multiple sources.

Pipeline per track (first hit wins):
  1. Spotify Search API  (enrich_track → cover_url)
  2. iTunes Search API   (artworkUrl100 → 600x600)
  3. Deezer Search API   (album.cover_xl)

Updates tracks.cover_url and albums.cover_url when the current value
is NULL or a dicebear placeholder.

Usage (inside backend container):
  python scripts/enrich_all_track_covers.py
  python scripts/enrich_all_track_covers.py --force   # re-enrich even non-placeholder covers
"""
from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from difflib import SequenceMatcher
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import selectinload

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.database import async_session_factory
from app.models.track import Track
from app.services.spotify_service import get_spotify_service

UA = "MusicServiceCovers/1.0"

_YOUTUBE_ID_RE = re.compile(r"\s*\[[\w-]{11}\]\s*$")
_PAREN_NOISE = re.compile(r"\s*\((?:Official\s*(?:Audio|Video)|Lyrics|Audio)\)", re.IGNORECASE)


def _clean_title(raw: str) -> str:
    """Strip YouTube IDs and noise like '(Official Audio)' from a title."""
    t = _YOUTUBE_ID_RE.sub("", raw)
    t = _PAREN_NOISE.sub("", t)
    return t.strip()


def _is_placeholder(url: str | None) -> bool:
    return bool(url and "api.dicebear.com" in url)


def _needs_cover(url: str | None, force: bool) -> bool:
    if not url or _is_placeholder(url):
        return True
    return force


def _name_ratio(a: str, b: str) -> float:
    return SequenceMatcher(None, (a or "").strip().lower(), (b or "").strip().lower()).ratio()


# ── Source 1: Spotify ──

async def _spotify_cover(spotify, title: str, artist: str) -> str | None:
    try:
        enriched = await spotify.enrich_track(title, artist)
    except Exception:
        return None
    if not enriched:
        return None
    sp = enriched.get("track") or {}
    sp_title = sp.get("title") or ""
    sp_artist = sp.get("artist_name") or ""
    if _name_ratio(title, sp_title) < 0.55 or _name_ratio(artist, sp_artist) < 0.55:
        return None
    return sp.get("cover_url")


# ── Source 2: iTunes Search ──

def _itunes_cover(title: str, artist: str) -> str | None:
    q = urllib.parse.quote(f"{artist} {title}")
    url = f"https://itunes.apple.com/search?term={q}&media=music&entity=song&limit=5"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode())
    except Exception:
        return None
    for row in data.get("results") or []:
        art = (row.get("artworkUrl100") or "").replace("100x100bb", "600x600bb")
        if art and _name_ratio(title, row.get("trackName", "")) > 0.5:
            return art
    return None


# ── Source 3: Deezer Search ──

def _deezer_cover(title: str, artist: str) -> str | None:
    q = urllib.parse.quote(f"{artist} {title}")
    url = f"https://api.deezer.com/search?q={q}&limit=5"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode())
    except Exception:
        return None
    for row in data.get("data") or []:
        album = row.get("album") or {}
        cover = album.get("cover_xl") or album.get("cover_big") or album.get("cover_medium")
        if cover and _name_ratio(title, row.get("title", "")) > 0.45:
            return cover
    return None


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="Re-enrich even tracks that already have real covers")
    args = ap.parse_args()

    spotify = get_spotify_service()
    updated = 0
    skipped = 0
    errors = 0

    async with async_session_factory() as db:
        result = await db.execute(
            select(Track)
            .options(selectinload(Track.artist), selectinload(Track.album))
            .order_by(Track.created_at.desc())
        )
        tracks = result.scalars().all()

        for idx, track in enumerate(tracks, 1):
            artist_name = track.artist.name if track.artist else ""
            if not _needs_cover(track.cover_url, args.force):
                skipped += 1
                continue

            search_title = _clean_title(track.title)
            search_artist = artist_name.split(" & ")[0].strip()

            cover = None
            source = ""
            try:
                cover = await _spotify_cover(spotify, search_title, search_artist)
                if cover:
                    source = "spotify"

                if not cover:
                    cover = _itunes_cover(search_title, search_artist)
                    if cover:
                        source = "itunes"

                if not cover:
                    cover = _deezer_cover(search_title, search_artist)
                    if cover:
                        source = "deezer"
            except Exception as e:
                print(f"[{idx}/{len(tracks)}] error {artist_name} - {track.title}: {e}")
                errors += 1
                continue

            if not cover:
                print(f"[{idx}/{len(tracks)}] no cover: {artist_name} - {track.title}")
                skipped += 1
                continue

            track.cover_url = cover
            if track.album and _needs_cover(track.album.cover_url, args.force):
                track.album.cover_url = cover

            print(f"[{idx}/{len(tracks)}] {source}: {artist_name} - {track.title}")
            updated += 1

        await db.commit()

    print(f"\n=== Cover enrichment done ===")
    print(f"updated: {updated}")
    print(f"skipped (already has cover or no source): {skipped}")
    print(f"errors: {errors}")


if __name__ == "__main__":
    asyncio.run(main())
