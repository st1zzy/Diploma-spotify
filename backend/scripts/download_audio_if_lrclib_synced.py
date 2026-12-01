#!/usr/bin/env python3
"""
Скачать MP3 только для треков, у которых в LRCLib есть синхронный текст (syncedLyrics).

LRCLib не отдаёт «весь каталог» — для каждого кандидата делается search/get.
Аудио берётся через yt-dlp (ytsearch1), как в rebuild_catalog_from_spotify.py.

Источники списка треков:
  --artist / --track     один трек
  --file path.txt        строки: «Artist - Title» или «Artist\\tTitle», строки с # игнорируются
  --from-db              все треки из БД (join Artist); опционально --only-db-synced

Примеры:
  cd backend && python scripts/download_audio_if_lrclib_synced.py \\
    --artist "The Weeknd" --track "Blinding Lights" --out ./import-audio

  python scripts/download_audio_if_lrclib_synced.py --file tracks.txt --dry-run

  DATABASE_URL=... python scripts/download_audio_if_lrclib_synced.py --from-db --only-db-synced --limit 50

Требования: yt-dlp в PATH, доступ в интернет, для --from-db — переменные окружения БД как у остальных скриптов.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

LRCLIB_SEARCH = "https://lrclib.net/api/search"
LRCLIB_GET = "https://lrclib.net/api/get"
USER_AGENT = "MusicServiceDownload/1.0 (LRCLib+yt-dlp; local catalog)"


def _lrclib_headers() -> dict[str, str]:
    return {"User-Agent": USER_AGENT, "Accept": "application/json"}


def lrclib_find_synced(artist: str, title: str, album: str | None, duration_sec: float | None) -> dict | None:
    """
    Вернуть объект LRCLib с непустым syncedLyrics или None.
    Сначала /api/get при наличии duration+album, иначе /api/search.
    """
    artist = (artist or "").strip()
    title = (title or "").strip()
    if not artist or not title:
        return None

    # GET с duration — чаще точное совпадение
    if duration_sec and duration_sec > 0 and album:
        params = urllib.parse.urlencode(
            {
                "artist_name": artist,
                "track_name": title,
                "album_name": album.strip(),
                "duration": int(round(duration_sec)),
            }
        )
        url = f"{LRCLIB_GET}?{params}"
        try:
            req = urllib.request.Request(url, headers=_lrclib_headers())
            with urllib.request.urlopen(req, timeout=20) as resp:
                if resp.status == 200:
                    data = json.loads(resp.read().decode())
                    if isinstance(data, dict) and data.get("syncedLyrics"):
                        return data
        except urllib.error.HTTPError as e:
            if e.code != 404:
                pass
        except Exception:
            pass

    params = urllib.parse.urlencode({"artist_name": artist, "track_name": title})
    url = f"{LRCLIB_SEARCH}?{params}"
    try:
        req = urllib.request.Request(url, headers=_lrclib_headers())
        with urllib.request.urlopen(req, timeout=20) as resp:
            rows = json.loads(resp.read().decode())
    except Exception:
        return None

    if not isinstance(rows, list) or not rows:
        return None

    for row in rows:
        if isinstance(row, dict) and row.get("syncedLyrics"):
            return row
    return None


def safe_filename(artist: str, title: str) -> str:
    base = f"{artist} - {title}"
    base = re.sub(r'[<>:"/\\|?*]', "", base)
    base = re.sub(r"\s+", " ", base).strip()
    return base[:200] + ".mp3" if len(base) > 200 else base + ".mp3"


def parse_track_line(line: str) -> tuple[str, str] | None:
    line = line.strip()
    if not line or line.startswith("#"):
        return None
    if "\t" in line:
        a, t = line.split("\t", 1)
        return a.strip(), t.strip()
    if " - " in line:
        a, t = line.split(" - ", 1)
        return a.strip(), t.strip()
    return None


def download_ytdlp(artist: str, title: str, output_template: Path) -> None:
    """output_template: путь с %(ext)s, напр. /tmp/x/track.%(ext)s — как в rebuild_catalog_from_spotify."""
    query = f"{artist} {title}"
    cmd = [
        "yt-dlp",
        f"ytsearch1:{query}",
        "--extract-audio",
        "--audio-format",
        "mp3",
        "--audio-quality",
        "0",
        "-o",
        str(output_template),
        "--no-playlist",
    ]
    subprocess.run(cmd, check=True, capture_output=True, text=True)


def load_candidates_from_db(only_db_synced: bool, limit: int) -> list[tuple[str, str, str | None, float | None]]:
    from sqlalchemy import create_engine, select
    from sqlalchemy.orm import sessionmaker

    from app.core.config import get_settings
    from app.models.album import Album
    from app.models.track import Track
    from app.models.artist import Artist
    from app.models.lyrics import Lyrics

    settings = get_settings()
    sync_url = settings.DATABASE_URL_SYNC or settings.DATABASE_URL.replace("+asyncpg", "")
    engine = create_engine(sync_url)
    Session = sessionmaker(bind=engine)

    out: list[tuple[str, str, str | None, float | None]] = []
    with Session() as session:
        stmt = (
            select(Track, Artist, Album, Lyrics)
            .join(Artist, Track.artist_id == Artist.id)
            .outerjoin(Album, Track.album_id == Album.id)
            .outerjoin(Lyrics, Lyrics.track_id == Track.id)
        )
        if only_db_synced:
            stmt = stmt.where(Lyrics.is_synced.is_(True))
        stmt = stmt.order_by(Artist.name, Track.title).limit(limit)
        for track, artist, album, _lyrics in session.execute(stmt).all():
            album_title = album.title if album else None
            dur = float(track.duration) if track.duration else None
            out.append((artist.name, track.title, album_title, dur))
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="Скачать MP3, если в LRCLib есть synced lyrics")
    parser.add_argument("--artist", help="Исполнитель (один трек)")
    parser.add_argument("--track", help="Название (один трек)")
    parser.add_argument("--file", type=Path, help="Файл со списком треков")
    parser.add_argument("--from-db", action="store_true", help="Кандидаты из PostgreSQL")
    parser.add_argument(
        "--only-db-synced",
        action="store_true",
        help="С --from-db: только строки, где в БД lyrics.is_synced = true",
    )
    parser.add_argument("--out", type=Path, default=Path("./downloads_lrclib_synced"), help="Папка для MP3")
    parser.add_argument("--limit", type=int, default=500, help="Макс. треков (--from-db и общий лимит обработки)")
    parser.add_argument("--dry-run", action="store_true", help="Только проверить LRCLib, не качать")
    parser.add_argument("--sleep", type=float, default=0.4, help="Пауза между запросами к LRCLib (сек)")
    parser.add_argument("--skip-existing", action="store_true", help="Не перекачивать, если файл уже есть")

    args = parser.parse_args()

    candidates: list[tuple[str, str, str | None, float | None]] = []

    if args.from_db:
        candidates = load_candidates_from_db(args.only_db_synced, args.limit)
    elif args.file:
        text = args.file.read_text(encoding="utf-8", errors="replace")
        for line in text.splitlines():
            p = parse_track_line(line)
            if p:
                candidates.append((p[0], p[1], None, None))
    elif args.artist and args.track:
        candidates.append((args.artist, args.track, None, None))
    else:
        parser.error("Укажите --artist и --track, или --file, или --from-db")

    if not candidates:
        print("Нет кандидатов.")
        sys.exit(0)

    if len(candidates) > args.limit:
        candidates = candidates[: args.limit]

    args.out.mkdir(parents=True, exist_ok=True)

    ok = 0
    skipped_no_sync = 0
    skipped_exists = 0
    errors = 0

    for i, (artist, title, album, duration_sec) in enumerate(candidates, start=1):
        print(f"[{i}/{len(candidates)}] {artist} — {title}")
        try:
            meta = lrclib_find_synced(artist, title, album, duration_sec)
            time.sleep(args.sleep)
            if not meta:
                print("  lrclib: нет syncedLyrics → пропуск")
                skipped_no_sync += 1
                continue
            name = safe_filename(artist, title)
            dest = args.out / name
            if args.skip_existing and dest.exists():
                print(f"  уже есть: {dest}")
                skipped_exists += 1
                continue
            if args.dry_run:
                print(f"  [dry-run] было бы скачано → {dest}")
                ok += 1
                continue
            template = dest.parent / f"{dest.stem}.%(ext)s"
            download_ytdlp(artist, title, template)
            ok += 1
            print(f"  сохранено: {dest}")
        except subprocess.CalledProcessError as e:
            print(f"  yt-dlp ошибка: {e.stderr or e}")
            errors += 1
        except Exception as e:
            print(f"  ошибка: {e}")
            errors += 1

    print(
        f"\nГотово: скачано/подтверждено={ok}, без synced в LRCLib={skipped_no_sync}, "
        f"уже есть файл={skipped_exists}, ошибок={errors}, папка={args.out.resolve()}"
    )


if __name__ == "__main__":
    main()
