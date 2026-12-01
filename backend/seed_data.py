"""
Seed script: creates artists, albums, tracks with cover images.
Run inside Docker: docker exec -i music_backend python seed_data.py
"""
import os
import sys
import uuid
import json
import urllib.request
from datetime import datetime, timezone, date

# Setup Django-like environment
sys.path.insert(0, "/app")
os.environ.setdefault("DATABASE_URL", os.getenv("DATABASE_URL", ""))

from sqlalchemy import create_engine, text
from app.core.config import get_settings
from app.services.s3_service import S3Service

settings = get_settings()
sync_url = settings.DATABASE_URL.replace("+asyncpg", "")
engine = create_engine(sync_url)
s3 = S3Service()


def download_image(url: str) -> bytes:
    """Download image from URL."""
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        return resp.read()


def upload_to_s3(key: str, data: bytes, content_type: str = "image/jpeg"):
    """Upload data to MinIO/S3."""
    s3.client.put_object(
        Bucket=s3.bucket,
        Key=key,
        Body=data,
        ContentType=content_type,
    )
    print(f"  Uploaded to S3: {key} ({len(data)} bytes)")


# ==================== DATA ====================

ARTISTS = [
    {
        "name": "Kendrick Lamar",
        "bio": "American rapper and songwriter from Compton, California. Known for his lyrical depth and social commentary.",
        "genre": "hip-hop",
        "image_url": "https://i.scdn.co/image/ab6761610000e5eb437b9e2a82505b3d93ff1022",
    },
    {
        "name": "Lady Gaga",
        "bio": "American singer, songwriter, and actress. Known for her bold fashion and pop hits.",
        "genre": "pop",
        "image_url": "https://i.scdn.co/image/ab6761610000e5ebc8d3d98a1bccbe71393dbfbf",
    },
    {
        "name": "Rihanna",
        "bio": "Barbadian singer, businesswoman, and actress. One of the best-selling music artists of all time.",
        "genre": "pop",
        "image_url": "https://i.scdn.co/image/ab6761610000e5eb99e4fca7c0b7cb166d915789",
    },
    {
        "name": "L.P. Rhythm",
        "bio": "Electronic music producer known for melodic beats and TikTok viral tracks.",
        "genre": "electronic",
        "image_url": None,
    },
]

ALBUMS = [
    {
        "title": "GNX",
        "artist_name": "Kendrick Lamar",
        "genre": "hip-hop",
        "release_date": "2024-11-22",
        "cover_url": "https://i.scdn.co/image/ab67616d0000b273d9985092cd88bffd97653b58",
    },
    {
        "title": "Born This Way",
        "artist_name": "Lady Gaga",
        "genre": "pop",
        "release_date": "2011-05-23",
        "cover_url": "https://i.scdn.co/image/ab67616d0000b273f6e5ecf2ea07f1022a7c688e",
    },
    {
        "title": "Good Girl Gone Bad",
        "artist_name": "Rihanna",
        "genre": "pop",
        "release_date": "2007-05-31",
        "cover_url": "https://i.scdn.co/image/ab67616d0000b2732b4eef5aca260014109ce1bf",
    },
    {
        "title": "Versatile - Single",
        "artist_name": "L.P. Rhythm",
        "genre": "electronic",
        "release_date": "2024-01-15",
        "cover_url": None,
    },
]

TRACKS = [
    {
        "title": "heart pt. 6",
        "artist_name": "Kendrick Lamar",
        "album_title": "GNX",
        "genre": "hip-hop",
        "duration": 292.65,
        "bpm": 85.0,
        "audio_file": "/app/songs/Kendrick Lamar - heart pt. 6 (Official Audio).mp3",
        "lyrics": "Night roads, city glow, heartbeat in the bass.\nEvery step I take, I find another space.\nHold the line, keep the rhythm true.\nI move with the time, I break right through.",
    },
    {
        "title": "Judas",
        "artist_name": "Lady Gaga",
        "album_title": "Born This Way",
        "genre": "pop",
        "duration": 247.46,
        "bpm": 130.0,
        "audio_file": "/app/songs/Lady Gaga - Judas (Lyrics).mp3",
        "lyrics": "Neon light and midnight dance.\nChasing shadows, taking chance.\nBroken halo, silver rain.\nLove and thunder in my veins.",
    },
    {
        "title": "Breakin' Dishes",
        "artist_name": "Rihanna",
        "album_title": "Good Girl Gone Bad",
        "genre": "pop",
        "duration": 200.80,
        "bpm": 120.0,
        "audio_file": "/app/songs/Rihanna – Breakin Dishes (Lyrics).mp3",
        "lyrics": "Windows open, summer heat.\nDrums are knocking down the street.\nRaise your hands and breathe it in.\nTonight is loud, let it begin.",
    },
    {
        "title": "Versatile",
        "artist_name": "L.P. Rhythm",
        "album_title": "Versatile - Single",
        "genre": "electronic",
        "duration": 133.04,
        "bpm": 100.0,
        "audio_file": "/app/songs/L.P. Rhythm - Versatile (tiktok version, slowed low honour mog sound).mp3",
        "lyrics": "Slow motion in a city rush.\nLow lights painted in electric blush.\nOne more turn, one more mile.\nRide the beat in versatile style.",
    },
]


def seed():
    artist_ids = {}
    album_ids = {}

    with engine.begin() as conn:
        # ==================== ARTISTS ====================
        print("\n=== Creating Artists ===")
        for a in ARTISTS:
            aid = str(uuid.uuid4())
            image_key = None

            # Download and upload artist image
            if a["image_url"]:
                try:
                    img_data = download_image(a["image_url"])
                    image_key = f"artists/{aid}/photo.jpg"
                    upload_to_s3(image_key, img_data, "image/jpeg")
                except Exception as e:
                    print(f"  Warning: Could not download image for {a['name']}: {e}")

            conn.execute(text("""
                INSERT INTO artists (id, name, bio, image_url, genre, monthly_listeners, created_at)
                VALUES (:id, :name, :bio, :image_url, :genre, :monthly_listeners, :created_at)
            """), {
                "id": aid,
                "name": a["name"],
                "bio": a["bio"],
                "image_url": f"/artists/{aid}/image" if image_key else None,
                "genre": a["genre"],
                "monthly_listeners": 0,
                "created_at": datetime.now(timezone.utc),
            })
            artist_ids[a["name"]] = aid
            print(f"  Created artist: {a['name']} ({aid})")

        # ==================== ALBUMS ====================
        print("\n=== Creating Albums ===")
        for alb in ALBUMS:
            alb_id = str(uuid.uuid4())
            cover_key = None

            # Download and upload album cover
            if alb["cover_url"]:
                try:
                    img_data = download_image(alb["cover_url"])
                    cover_key = f"albums/{alb_id}/cover.jpg"
                    upload_to_s3(cover_key, img_data, "image/jpeg")
                except Exception as e:
                    print(f"  Warning: Could not download cover for {alb['title']}: {e}")

            conn.execute(text("""
                INSERT INTO albums (id, title, artist_id, cover_url, release_date, genre, total_tracks, created_at)
                VALUES (:id, :title, :artist_id, :cover_url, :release_date, :genre, :total_tracks, :created_at)
            """), {
                "id": alb_id,
                "title": alb["title"],
                "artist_id": artist_ids[alb["artist_name"]],
                "cover_url": f"/albums/{alb_id}/cover" if cover_key else None,
                "release_date": alb["release_date"],
                "genre": alb["genre"],
                "total_tracks": 1,
                "created_at": datetime.now(timezone.utc),
            })
            album_ids[alb["title"]] = alb_id
            print(f"  Created album: {alb['title']} ({alb_id})")

        # ==================== TRACKS ====================
        print("\n=== Creating Tracks ===")
        for t in TRACKS:
            tid = str(uuid.uuid4())
            audio_key = None

            # Upload audio file
            audio_path = t["audio_file"]
            if os.path.exists(audio_path):
                with open(audio_path, "rb") as f:
                    audio_data = f.read()
                audio_key = f"tracks/{tid}/audio.mp3"
                upload_to_s3(audio_key, audio_data, "audio/mpeg")
            else:
                print(f"  Warning: Audio file not found: {audio_path}")

            # Use album cover as track cover
            alb_id = album_ids[t["album_title"]]
            album_cover = None
            result = conn.execute(
                text("SELECT cover_url FROM albums WHERE id = :id"),
                {"id": alb_id}
            ).fetchone()
            if result:
                album_cover = result[0]

            conn.execute(text("""
                INSERT INTO tracks (id, title, artist_id, album_id, duration, audio_url, audio_key,
                                    cover_url, genre, bpm, play_count, like_count, created_at)
                VALUES (:id, :title, :artist_id, :album_id, :duration, :audio_url, :audio_key,
                        :cover_url, :genre, :bpm, 0, 0, :created_at)
            """), {
                "id": tid,
                "title": t["title"],
                "artist_id": artist_ids[t["artist_name"]],
                "album_id": alb_id,
                "duration": t["duration"],
                "audio_url": f"/tracks/{tid}/stream" if audio_key else None,
                "audio_key": audio_key,
                "cover_url": album_cover,
                "genre": t["genre"],
                "bpm": t["bpm"],
                "created_at": datetime.now(timezone.utc),
            })
            print(f"  Created track: {t['title']} ({tid})")

            synced = t.get("synced_lyrics")
            conn.execute(text("""
                INSERT INTO lyrics (id, track_id, text, synced_lyrics, is_synced, language, created_at)
                VALUES (:id, :track_id, :text, :synced_lyrics, :is_synced, :language, :created_at)
            """), {
                "id": str(uuid.uuid4()),
                "track_id": tid,
                "text": t["lyrics"],
                "synced_lyrics": synced,
                "is_synced": bool(synced),
                "language": t.get("language", "en"),
                "created_at": datetime.now(timezone.utc),
            })
            print(f"  Added lyrics for: {t['title']}")

    # ==================== FINGERPRINTS ====================
    print("\n=== Generating Fingerprints ===")
    from app.celery_app import generate_fingerprint_task, analyze_lyrics_task

    with engine.begin() as conn:
        rows = conn.execute(text("SELECT id FROM tracks WHERE audio_key IS NOT NULL")).fetchall()
        for row in rows:
            track_id = str(row[0])
            print(f"  Queuing fingerprint for track {track_id}")
            generate_fingerprint_task.delay(track_id)

        lyrics_rows = conn.execute(text("SELECT id FROM lyrics")).fetchall()
        for row in lyrics_rows:
            lyrics_id = str(row[0])
            print(f"  Queuing lyrics analysis for lyrics {lyrics_id}")
            analyze_lyrics_task.delay(lyrics_id)

    print("\n=== DONE! ===")
    print(f"Created {len(ARTISTS)} artists, {len(ALBUMS)} albums, {len(TRACKS)} tracks")
    print("Fingerprint generation tasks queued in Celery.")


if __name__ == "__main__":
    seed()
