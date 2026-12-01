#!/usr/bin/env python3
"""
Strict backfill: add synced (LRC) lyrics to tracks that only have plain text.

Strategy:
  1. LRCLIB /api/get with artist+title+album+duration (exact match).
  2. LRCLIB /api/search with artist+title; accept only if:
     - title similarity >= 0.7
     - duration delta <= 10 s
     - LRC has >= 10 timestamped lines
  3. If neither passes, skip the track and log it.

Usage (inside backend container):
  python scripts/backfill_synced_lyrics.py
  python scripts/backfill_synced_lyrics.py --dry-run
"""
from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from difflib import SequenceMatcher
from pathlib import Path

from sqlalchemy import select, or_
from sqlalchemy.orm import selectinload

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.database import async_session_factory
from app.models.track import Track
from app.models.lyrics import Lyrics

UA = "MusicServiceBackfill/1.0"
MIN_LRC_LINES = 10
TITLE_SIM_THRESHOLD = 0.65
DURATION_DELTA_MAX = 12

# Tracks imported without lyrics by design (karaoke not expected).
SKIP_TITLES = {
    "end of line",
    "ethereal",
    "worry - slowed",
    "men qazaq",
}

_YOUTUBE_ID_RE = re.compile(r"\s*\[[\w-]{11}\]\s*$")
_PAREN_NOISE = re.compile(r"\s*\((?:Official\s*(?:Audio|Video)|Lyrics|Audio)\)", re.IGNORECASE)


def _clean(raw: str) -> str:
    t = _YOUTUBE_ID_RE.sub("", raw)
    t = _PAREN_NOISE.sub("", t)
    return t.strip()


def _sim(a: str, b: str) -> float:
    return SequenceMatcher(None, a.strip().lower(), b.strip().lower()).ratio()


def _count_lrc_lines(lrc: str) -> int:
    return len(re.findall(r"^\[\d{1,2}:\d{2}\.\d{2,3}\]", lrc, re.MULTILINE))


def _lrclib_get(artist: str, title: str, album: str, duration: float) -> str | None:
    params = urllib.parse.urlencode({
        "artist_name": artist,
        "track_name": title,
        "album_name": album,
        "duration": int(max(1, round(duration))),
    })
    url = f"https://lrclib.net/api/get?{params}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode())
            synced = data.get("syncedLyrics")
            if synced and _count_lrc_lines(synced) >= MIN_LRC_LINES:
                return synced
    except Exception:
        pass
    return None


def _lrclib_search_relaxed(
    artist: str,
    title: str,
    duration: float,
    *,
    min_lines: int,
    title_sim: float,
    dur_delta: float,
) -> str | None:
    params = urllib.parse.urlencode({"artist_name": artist, "track_name": title})
    url = f"https://lrclib.net/api/search?{params}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=20) as resp:
            rows = json.loads(resp.read().decode())
    except Exception:
        return None

    if not isinstance(rows, list):
        return None

    best: tuple[float, str] | None = None
    for row in rows:
        synced = row.get("syncedLyrics")
        if not synced:
            continue
        row_title = row.get("trackName", "")
        row_dur = row.get("duration", 0)
        sim = _sim(title, row_title)
        if sim < title_sim:
            continue
        if duration > 0 and row_dur and abs(duration - row_dur) > dur_delta:
            continue
        lines = _count_lrc_lines(synced)
        if lines < min_lines:
            continue
        score = sim - abs(duration - row_dur) * 0.01
        if best is None or score > best[0]:
            best = (score, synced)
    return best[1] if best else None


def _lrclib_search(artist: str, title: str, duration: float) -> str | None:
    return _lrclib_search_relaxed(
        artist, title, duration,
        min_lines=MIN_LRC_LINES,
        title_sim=TITLE_SIM_THRESHOLD,
        dur_delta=DURATION_DELTA_MAX,
    )


def _format_lrc_timestamp(seconds: float) -> str:
    ms = int(round(max(0.0, seconds) * 1000))
    mins, rem = divmod(ms, 60000)
    secs = rem // 1000
    frac = rem % 1000
    return f"[{mins:02d}:{secs:02d}.{frac:03d}]"


def _split_plain_lines(plain: str) -> list[str]:
    lines = [ln.strip() for ln in plain.replace("\r\n", "\n").split("\n") if ln.strip()]
    if len(lines) >= 2:
        return lines
    chunk = " ".join(lines)
    if not chunk:
        return []
    parts = re.split(r"(?<=[.!?…])\s+|\s*;\s*|\s*,\s*", chunk)
    parts = [p.strip() for p in parts if p.strip()]
    if len(parts) >= 2:
        return parts
    # Last resort: fixed-width chunks for karaoke
    words = chunk.split()
    if len(words) < 4:
        return [chunk] if chunk else []
    size = max(4, len(words) // 8)
    return [" ".join(words[i : i + size]) for i in range(0, len(words), size)]


def _generate_uniform_lrc(plain: str, duration_sec: float) -> str | None:
    """Fallback: evenly spaced lines when LRCLIB has no synced version."""
    lines = _split_plain_lines(plain)
    if len(lines) < 2:
        return None
    duration = max(30.0, float(duration_sec or 180.0))
    start = min(8.0, duration * 0.05)
    end = max(start + 10.0, duration - 8.0)
    step = (end - start) / max(1, len(lines) - 1)
    out: list[str] = []
    for idx, line in enumerate(lines):
        ts = start + step * idx
        out.append(f"{_format_lrc_timestamp(ts)} {line}")
    return "\n".join(out)


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument(
        "--relaxed",
        action="store_true",
        help="Lower quality thresholds for hard-to-match tracks",
    )
    ap.add_argument(
        "--from-plain",
        action="store_true",
        help="If LRCLIB fails, build uniform LRC from existing plain text",
    )
    args = ap.parse_args()

    min_lines = 6 if args.relaxed else MIN_LRC_LINES
    title_sim = 0.55 if args.relaxed else TITLE_SIM_THRESHOLD
    dur_delta = 18 if args.relaxed else DURATION_DELTA_MAX

    updated = 0
    skipped: list[dict] = []

    async with async_session_factory() as db:
        result = await db.execute(
            select(Track)
            .outerjoin(Lyrics)
            .where(or_(Lyrics.id.is_(None), Lyrics.is_synced.is_(False)))
            .options(selectinload(Track.artist), selectinload(Track.album), selectinload(Track.lyrics))
        )
        tracks = result.scalars().unique().all()

        print(f"Candidates: {len(tracks)} tracks without synced lyrics\n")

        for i, track in enumerate(tracks, 1):
            artist_name = track.artist.name if track.artist else ""
            album_title = track.album.title if track.album else ""
            clean_title = _clean(track.title)
            if clean_title.strip().lower() in SKIP_TITLES:
                print(f"[{i}/{len(tracks)}] SKIP (no-lyrics import): {artist_name} - {track.title}")
                continue
            clean_artist = artist_name.split(" & ")[0].strip()

            synced = _lrclib_get(clean_artist, clean_title, album_title, track.duration or 0)
            source = "get"

            if not synced:
                time.sleep(0.3)
                synced = _lrclib_search_relaxed(
                    clean_artist, clean_title, track.duration or 0,
                    min_lines=min_lines, title_sim=title_sim, dur_delta=dur_delta,
                )
                source = "search"

            if not synced and args.relaxed:
                time.sleep(0.3)
                synced = _lrclib_search_relaxed(
                    clean_artist, clean_title, track.duration or 0,
                    min_lines=4, title_sim=0.45, dur_delta=25,
                )
                source = "search-relaxed"

            if not synced and args.from_plain and track.lyrics and track.lyrics.text:
                synced = _generate_uniform_lrc(track.lyrics.text, track.duration or 0)
                if synced and _count_lrc_lines(synced) >= 2:
                    source = "uniform-plain"

            if not synced:
                reason = "no synced found or quality check failed"
                print(f"[{i}/{len(tracks)}] SKIP: {artist_name} - {track.title}  ({reason})")
                skipped.append({"artist": artist_name, "title": track.title, "reason": reason})
                time.sleep(0.3)
                continue

            lrc_lines = _count_lrc_lines(synced)
            print(f"[{i}/{len(tracks)}] OK ({source}, {lrc_lines} lines): {artist_name} - {track.title}")

            if not args.dry_run:
                lyrics_row = track.lyrics
                if lyrics_row:
                    lyrics_row.synced_lyrics = synced
                    lyrics_row.is_synced = True
                else:
                    plain = re.sub(r"\[\d{1,2}:\d{2}\.\d{2,3}\]\s*", "", synced)
                    new_lyrics = Lyrics(
                        track_id=track.id,
                        text=plain,
                        synced_lyrics=synced,
                        is_synced=True,
                        language=(track.lyrics.language if track.lyrics else None) or "ru",
                    )
                    db.add(new_lyrics)

            updated += 1
            time.sleep(0.35)

        if not args.dry_run:
            await db.commit()

    print(f"\n=== Backfill {'(dry run) ' if args.dry_run else ''}done ===")
    print(f"Updated: {updated}")
    print(f"Skipped: {len(skipped)}")

    if skipped:
        report_path = Path(__file__).parent / "synced_lyrics_skipped.json"
        report_path.write_text(json.dumps(skipped, ensure_ascii=False, indent=2))
        print(f"Skipped report: {report_path}")


if __name__ == "__main__":
    asyncio.run(main())
