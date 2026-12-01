#!/usr/bin/env python3
"""
Import MP3 files from backend/import-audio into PostgreSQL + S3.

- Parses Artist - Title from filenames (with overrides for edge cases).
- Canonical artist names (Latin/Cyrillic aliases) to avoid duplicate artists.
- Duplicate detection: same (canonical_artist, normalized_title) as existing DB rows
  OR same normalized key as another file in the batch.
- Per artist: one album "Imported catalog".
- Lyrics: LRCLIB (plain + synced when available).
- Chromaprint row + spectral_hashes for recognition.
- Queues Celery: generate_fingerprint_task (redundant if fp inserted here — still queue for analysis pipeline),
  analyze_lyrics_task.

Usage:
  cd backend && python scripts/import_from_audio_folder.py
  python scripts/import_from_audio_folder.py --dry-run
  IMPORT_AUDIO_DIR=/path/to/mp3s python scripts/import_from_audio_folder.py
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
import unicodedata
import uuid
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, date, timezone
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

DEFAULT_IMPORT_DIR = Path(__file__).resolve().parents[1] / "import-audio"

# Exact filename -> (artist_display, track_title) when auto-parse fails
FILENAME_OVERRIDES: dict[str, tuple[str, str]] = {
    "Nautilus_Pompilius_Скованные_одной_цепью.mp3": ("Nautilus Pompilius", "Скованные одной цепью"),
    "Rihanna_Lift_Me_Up_From_Black_Panther_Wakanda_Forever_Mus.mp3": ("Rihanna", "Lift Me Up"),
    "Браво Это за окном рассвет.mp3": ("Bravo", "Это за окном рассвет"),
    "Женя_Трофимов,_Комната_культуры_Поезда.mp3": ("Женя Трофимов", "Комната культуры Поезда"),
    "Машина времени  Однажды мир прогнется под нас.mp3": ("Mashina Vremeni", "Однажды мир прогнется под нас"),
    "Agatha Christie - Ковёр вертолёт\n.mp3": ("Agatha Christie", "Ковёр вертолёт"),
    "Ayau, Shiza, M Dee - basqany -(.mp3": ("Ayau", "Basqany"),
    "Rihanna, Ne-Yo - Hate That I Love You.mp3": ("Rihanna", "Hate That I Love You"),
    "Kairat Nurtas, NYUSHA - Алматы Түні.mp3": ("Kairat Nurtas", "Алматы Түні"),
    "LONOWN, riserayss - worry - Slowed.mp3": ("LONOWN", "Worry Slowed"),
    "Секрет - Моя любовь на пятом этаже (Секрет. Аудио).mp3": ("Секрет", "Моя любовь на пятом этаже"),
    "Almás - Túnniń bir uaģynda.mp3": ("Almás", "Túnniń bir uaģynda"),
    "Rihanna – Breakin Dishes (Lyrics).mp3": ("Rihanna", "Breakin' Dishes"),
    "Rihanna - Don t Stop The Music.mp3": ("Rihanna", "Don't Stop The Music"),
    "Айқын Толепберген - Пах Пах.mp3": ("Айқын Толепберген", "Пах Пах"),
    "Darkhan Juzz - Úıde.mp3": ("Darkhan Juzz", "Úıde"),
}

# Lowercase collapsed key -> canonical artist name (single row in DB)
ARTIST_CANONICAL: dict[str, str] = {
    "агата кристи": "Agatha Christie",
    "agatha christie": "Agatha Christie",
    "машина времени": "Mashina Vremeni",
    "mashina vremeni": "Mashina Vremeni",
    "король и шут": "Korol i Shut",
    "korol i shut": "Korol i Shut",
    "король и шут ": "Korol i Shut",
    "нина бродская": "Nina Brodskaya",
    "нина бродская ": "Nina Brodskaya",
    "yevgeny krylatov": "Yevgeny Krylatov",
    "евгений крылатов": "Yevgeny Krylatov",
    "серебряная свадьба": "Serebryanaya Svadba",
    "верка сердючка": "Verka Serduchka",
    "verka serduchka": "Verka Serduchka",
    "uma2rman": "UMA2RMAN",
    "rihanna, jaу-z": "Rihanna",  # Umbrella feat — file starts with Rihanna
    "rihanna, jay-z": "Rihanna",
    "rihanna, jaý-z": "Rihanna",
    "rihanna, jaÿ-z": "Rihanna",
    "rihanna, jay-z": "Rihanna",
    "браво": "Bravo",
    "bravo": "Bravo",
    "30.02": "30.02",
    "lonown": "LONOWN",
    "lonown, riserayss": "LONOWN",
    "txmy": "Txmy",
    "daft punk": "Daft Punk",
    "rihanna, ne-yo": "Rihanna",
    "rihanna, jaÿ-z": "Rihanna",
    "rihanna, jaŸ-z": "Rihanna",
    "кайрат нуртас": "Kairat Nurtas",
    "kairat nurtas": "Kairat Nurtas",
    "kairat nurtas, nyusha": "Kairat Nurtas",
    "айқын толепберген": "Айқын Толепберген",
    "alem": "ALEM",
    "almás": "Almás",
    "almas": "Almás",
    "darkhan juzz": "Darkhan Juzz",
    "moldanazar": "Moldanazar",
    "yerbolat qudaibergenov": "Yerbolat Qudaibergenov",
    "ayau": "Ayau",
    "ayau, shiza, m dee": "Ayau",
    "hatikoali": "hatikoali",
    "murat nasyrov": "Murat Nasyrov",
    "мурат насыров": "Murat Nasyrov",
    "maksim leonidov": "Maksim Leonidov",
    "максим леонидов": "Maksim Leonidov",
    "philipp kirkorov": "Philipp Kirkorov",
    "филипп киркоров": "Philipp Kirkorov",
    "valery meladze": "Valery Meladze",
    "валерий меладзе": "Valery Meladze",
    "jah khalib": "Jah Khalib",
    "pilot": "Pilot",
    "пилот": "Pilot",
    "splean": "Splean",
    "сплин": "Splean",
    "bi-2": "Би-2",
    "би-2": "Би-2",
}

ALBUM_TITLE = "Imported catalog"

# Tracks that have no lyrics available; import audio + fingerprints but skip lyrics row.
NO_LYRICS_TITLES: set[str] = {
    "worry - slowed",
    "worry slowed",
    "ethereal",
    "end of line",
    "men qazaq",
}


def fold(s: str) -> str:
    return unicodedata.normalize("NFKC", s or "")


def collapse_spaces(s: str) -> str:
    return re.sub(r"\s+", " ", fold(s).strip())


def canonical_artist(name: str) -> str:
    key = collapse_spaces(name).lower()
    return ARTIST_CANONICAL.get(key, collapse_spaces(name))


def normalize_title(raw: str) -> str:
    """Lowercase title for duplicate matching; strip noise from filenames."""
    t = fold(raw)
    t = t.replace("\n", " ")
    t = re.sub(r"\s*\([^)]*official[^)]*\)", "", t, flags=re.IGNORECASE)
    t = re.sub(r"\s*\[[^\]]*\]", "", t)
    t = re.sub(r"\s*\(lyrics\)\s*$", "", t, flags=re.IGNORECASE)
    t = re.sub(r"\s*-\s*2012\s+remaster\s*$", "", t, flags=re.IGNORECASE)
    t = collapse_spaces(t).lower()
    return t


def dedupe_key(artist_canonical: str, title_norm: str) -> tuple[str, str]:
    return (collapse_spaces(artist_canonical).lower(), title_norm)


def guess_genre(artist: str, title: str) -> str:
    a = collapse_spaces(artist).lower()
    t = collapse_spaces(title).lower()
    if any(x in a for x in ("kendrick", "lil peep", "jawny", "dominic fike", "jah khalib")):
        return "hip-hop"
    if any(x in a for x in ("lady gaga", "rihanna", "iowa", "verka", "inoha", "tv girl",
                              "philipp kirkorov", "valery meladze", "murat nasyrov",
                              "nyusha", "kairat nurtas")):
        return "pop"
    if any(x in a for x in ("deftones", "nirvana", "aerosmith", "smashing", "blur")):
        return "rock"
    if any(x in a for x in ("kino", "би-2", "агата", "agatha", "король", "пилот",
                              "сплин", "секрет", "наутилус", "мумий", "машина",
                              "браво", "bravo", "nautilus", "кино", "нервы",
                              "конец солнечных", "ssshhhiiittt")):
        return "rock"
    if "tame impala" in a:
        return "indie"
    if "alex g" in a:
        return "indie"
    if any(x in a for x in ("l.p. rhythm", "lonown", "daft punk", "txmy")):
        return "electronic"
    if any(x in a for x in ("alem", "almás", "almas", "darkhan juzz", "moldanazar",
                              "yerbolat", "ayau", "shiza", "hatikoali",
                              "айқын", "30.02")):
        return "pop"
    if "maksim leonidov" in a or "нина бродская" in a or "nina brodskaya" in a:
        return "pop"
    if "yevgeny krylatov" in a:
        return "pop"
    return "other"


def guess_language(title: str, artist: str) -> str:
    a = collapse_spaces(artist).lower()
    kz_artists = {"alem", "almás", "almas", "darkhan juzz", "moldanazar",
                   "yerbolat qudaibergenov", "ayau", "kairat nurtas",
                   "айқын толепберген"}
    if any(x in a for x in kz_artists):
        return "kk"
    s = title + artist
    if re.search(r"[\u0400-\u04FF]", s):
        return "ru"
    return "en"


def build_placeholder_cover_url(artist: str, title: str) -> str:
    """
    Build deterministic fallback cover URL for tracks without real artwork.
    """
    seed = f"{collapse_spaces(artist)}-{collapse_spaces(title)}"
    encoded_seed = urllib.parse.quote(seed, safe="")
    return f"https://api.dicebear.com/9.x/shapes/png?seed={encoded_seed}&size=512"


def parse_filename(filename: str) -> tuple[str, str] | None:
    fn = filename.replace("\n", " ").strip()
    if fn in FILENAME_OVERRIDES:
        return FILENAME_OVERRIDES[fn]
    stem = Path(fn).stem.replace("\n", " ").strip()
    for sep in (" – ", " - "):
        if sep in stem:
            a, t = stem.split(sep, 1)
            return collapse_spaces(a), collapse_spaces(t)
    return None


def ffprobe_duration(path: Path) -> float:
    try:
        r = subprocess.run(
            ["ffprobe", "-v", "quiet", "-show_entries", "format=duration", "-of", "json", str(path)],
            capture_output=True,
            text=True,
            timeout=60,
        )
        data = json.loads(r.stdout)
        return round(float(data["format"]["duration"]), 2)
    except Exception:
        return 0.0


def fetch_lrclib(artist: str, title: str, duration_sec: float) -> tuple[str | None, str | None]:
    params = urllib.parse.urlencode(
        {
            "artist_name": artist,
            "track_name": title,
            "album_name": ALBUM_TITLE,
            "duration": int(duration_sec) if duration_sec > 0 else 180,
        }
    )
    url = f"https://lrclib.net/api/get?{params}"
    headers = {"User-Agent": "MusicServiceImport/1.0"}
    try:
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=20) as resp:
            if resp.status != 200:
                return None, None
            data = json.loads(resp.read().decode())
            return data.get("plainLyrics"), data.get("syncedLyrics")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return _lrclib_search(artist, title)
    except Exception:
        pass
    return None, None


def _lrclib_search(artist: str, title: str) -> tuple[str | None, str | None]:
    params = urllib.parse.urlencode({"artist_name": artist, "track_name": title})
    url = f"https://lrclib.net/api/search?{params}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "MusicServiceImport/1.0"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode())
            if data and len(data) > 0:
                best = data[0]
                return best.get("plainLyrics"), best.get("syncedLyrics")
    except Exception:
        pass
    return None, None


def chromaprint_raw(path: Path) -> tuple[list | None, int]:
    try:
        r = subprocess.run(
            ["fpcalc", "-raw", "-json", "-length", "0", str(path)],
            capture_output=True,
            text=True,
            timeout=120,
        )
        if r.returncode != 0:
            return None, 0
        data = json.loads(r.stdout)
        fp = data.get("fingerprint") or []
        dur = int(data.get("duration", 0))
        return (fp if fp else None, dur)
    except Exception:
        return None, 0


def load_existing_dedupe_keys(conn) -> set[tuple[str, str]]:
    rows = conn.execute(
        text(
            """
        SELECT a.name, t.title FROM tracks t
        JOIN artists a ON a.id = t.artist_id
        """
        )
    ).fetchall()
    keys: set[tuple[str, str]] = set()
    for artist_name, track_title in rows:
        ca = canonical_artist(artist_name)
        nt = normalize_title(track_title)
        keys.add(dedupe_key(ca, nt))
    return keys


def get_or_create_artist(conn, display_name: str, genre: str) -> str:
    ca = canonical_artist(display_name)
    row = conn.execute(
        text("SELECT id, name FROM artists WHERE lower(trim(name)) = lower(trim(:n)) LIMIT 1"),
        {"n": ca},
    ).fetchone()
    if row:
        return str(row[0])
    # fuzzy: same canonical
    row = conn.execute(
        text(
            """
        SELECT id FROM artists
        WHERE lower(replace(name, ' ', '')) = lower(replace(:n, ' ', ''))
        LIMIT 1
        """
        ),
        {"n": ca},
    ).fetchone()
    if row:
        return str(row[0])

    aid = str(uuid.uuid4())
    conn.execute(
        text(
            """
        INSERT INTO artists (id, name, bio, image_url, genre, monthly_listeners, created_at)
        VALUES (:id, :name, :bio, NULL, :genre, 0, :created_at)
        """
        ),
        {
            "id": aid,
            "name": ca,
            "bio": None,
            "genre": genre,
            "created_at": datetime.now(timezone.utc),
        },
    )
    return aid


def get_or_create_import_album(conn, artist_id: str, genre: str) -> str:
    row = conn.execute(
        text(
            "SELECT id FROM albums WHERE artist_id = :a AND title = :t LIMIT 1"
        ),
        {"a": artist_id, "t": ALBUM_TITLE},
    ).fetchone()
    if row:
        return str(row[0])
    alb_id = str(uuid.uuid4())
    conn.execute(
        text(
            """
        INSERT INTO albums (id, title, artist_id, cover_url, release_date, genre, total_tracks, created_at)
        VALUES (:id, :title, :aid, NULL, :rd, :genre, 0, :created_at)
        """
        ),
        {
            "id": alb_id,
            "title": ALBUM_TITLE,
            "aid": artist_id,
            "rd": date.today(),
            "genre": genre,
            "created_at": datetime.now(timezone.utc),
        },
    )
    return alb_id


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


def run_import(dry_run: bool, import_dir: Path) -> None:
    mp3s = sorted([p for p in import_dir.iterdir() if p.suffix.lower() == ".mp3"])
    if not mp3s:
        print(f"No MP3 files in {import_dir}")
        return

    with engine.connect() as conn:
        existing = load_existing_dedupe_keys(conn)

    batch_keys: set[tuple[str, str]] = set()
    stats = {"imported": 0, "skipped_dup": 0, "skipped_bad": 0, "errors": 0}

    new_lyrics_ids: list[str] = []

    for path in mp3s:
        parsed = parse_filename(path.name)
        if not parsed:
            print(f"[skip bad] {path.name!r} — cannot parse artist/title")
            stats["skipped_bad"] += 1
            continue
        raw_artist, raw_title = parsed
        artist_display = canonical_artist(raw_artist)
        title_display = collapse_spaces(raw_title)
        title_norm = normalize_title(raw_title)
        key = dedupe_key(artist_display, title_norm)

        if key in existing:
            print(f"[skip DB] {artist_display} — {title_display} (already in database)")
            stats["skipped_dup"] += 1
            continue
        if key in batch_keys:
            print(f"[skip batch] {artist_display} — {title_display} (duplicate file in folder)")
            stats["skipped_dup"] += 1
            continue

        batch_keys.add(key)
        genre = guess_genre(artist_display, title_display)
        lang = guess_language(title_display, artist_display)
        duration = ffprobe_duration(path)
        if duration <= 0:
            print(f"[warn] ffprobe failed for {path.name}, using 180s")
            duration = 180.0

        audio_data = path.read_bytes()
        skip_lyrics = normalize_title(raw_title) in NO_LYRICS_TITLES
        plain, synced = (None, None)
        if not skip_lyrics:
            plain, synced = fetch_lrclib(artist_display, title_display, duration)
            if not plain:
                plain = f"[Instrumental or lyrics unavailable — {title_display}]"
            time.sleep(0.35)

        if dry_run:
            print(f"[dry-run] would import: {artist_display} — {title_display} ({genre}, {duration}s)")
            stats["imported"] += 1
            continue

        try:
            with engine.begin() as conn:
                aid = get_or_create_artist(conn, raw_artist, genre)
                alb_id = get_or_create_import_album(conn, aid, genre)

                tid = str(uuid.uuid4())
                audio_key = f"tracks/{tid}/audio.mp3"
                s3.client.put_object(
                    Bucket=s3.bucket,
                    Key=audio_key,
                    Body=audio_data,
                    ContentType="audio/mpeg",
                )

                conn.execute(
                    text(
                        """
                    INSERT INTO tracks (id, title, artist_id, album_id, duration, audio_url, audio_key,
                        cover_url, genre, bpm, play_count, like_count, popularity, created_at)
                    VALUES (:id, :title, :artist_id, :album_id, :duration, :audio_url, :audio_key,
                        :cover_url, :genre, NULL, 0, 0, 0, :created_at)
                    """
                    ),
                    {
                        "id": tid,
                        "title": title_display,
                        "artist_id": aid,
                        "album_id": alb_id,
                        "duration": duration,
                        "audio_url": f"/tracks/{tid}/stream",
                        "audio_key": audio_key,
                        "cover_url": build_placeholder_cover_url(artist_display, title_display),
                        "genre": genre,
                        "created_at": datetime.now(timezone.utc),
                    },
                )

                lid = None
                if not skip_lyrics and plain:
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
                            "is_synced": bool(synced),
                            "lang": lang,
                            "created_at": datetime.now(timezone.utc),
                        },
                    )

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

                # bump album track count
                conn.execute(
                    text(
                        "UPDATE albums SET total_tracks = total_tracks + 1 WHERE id = :id"
                    ),
                    {"id": alb_id},
                )

                existing.add(key)
                if lid:
                    new_lyrics_ids.append(lid)
                lyrics_tag = "no-lyrics" if skip_lyrics else ("synced" if synced else "plain")
                print(f"[ok] {artist_display} — {title_display}  spectral={n_spec}  fp={'yes' if fp_raw else 'no'}  lyrics={lyrics_tag}")
                stats["imported"] += 1
        except Exception as e:
            print(f"[error] {path.name}: {e}")
            stats["errors"] += 1

    # Chromaprint + spectral rows are already written; only NLP analysis via Celery.
    if not dry_run and new_lyrics_ids:
        try:
            from app.celery_app import analyze_lyrics_task

            for lid in new_lyrics_ids:
                analyze_lyrics_task.delay(lid)
            print(f"\nQueued Celery: {len(new_lyrics_ids)} lyrics analyses")
        except Exception as e:
            print(f"Celery queue failed (optional): {e}")

    print(
        f"\n=== Summary: imported={stats['imported']} skipped_dup={stats['skipped_dup']} "
        f"skipped_bad={stats['skipped_bad']} errors={stats['errors']} dry_run={dry_run}"
    )


def audit_duplicate_tracks() -> None:
    """Print groups of tracks that share the same artist and same title (case/spacing-insensitive)."""
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                """
            SELECT a.name, t.id::text, t.title FROM tracks t
            JOIN artists a ON a.id = t.artist_id
            ORDER BY a.name, t.title
            """
            )
        ).fetchall()
    by_key: dict[tuple[str, str], list[tuple[str, str]]] = {}
    for artist_name, tid, title in rows:
        key = (
            canonical_artist(artist_name).lower(),
            collapse_spaces(title).lower(),
        )
        by_key.setdefault(key, []).append((tid, title))
    print("=== Possible duplicate tracks (same artist + same title ignoring case) ===")
    n = 0
    for key, items in sorted(by_key.items()):
        if len(items) < 2:
            continue
        n += 1
        print(f"\n{key[0]} / {key[1][:80]}")
        for tid, ttitle in items:
            print(f"  id={tid}  title={ttitle!r}")
    if n == 0:
        print("(none found)")
    else:
        print(f"\nTotal duplicate groups: {n}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument(
        "--audit-duplicates",
        action="store_true",
        help="Only scan DB for duplicate tracks (same artist + same title); no import",
    )
    ap.add_argument("--dir", type=Path, default=None, help="Override import folder")
    args = ap.parse_args()
    if args.audit_duplicates:
        audit_duplicate_tracks()
        return
    d = args.dir or Path(os.environ.get("IMPORT_AUDIO_DIR", str(DEFAULT_IMPORT_DIR)))
    if not d.is_dir():
        print(f"Not a directory: {d}")
        sys.exit(1)
    run_import(args.dry_run, d.resolve())


if __name__ == "__main__":
    main()
