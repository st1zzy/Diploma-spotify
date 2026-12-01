"""
Add Kendrick Lamar GNX album tracks to the database,
upload audio to MinIO, generate fingerprints,
fetch lyrics from lrclib.net, and enrich with Spotify metadata.
"""
import os
import sys
import uuid
import json
import time
import subprocess
import urllib.parse
import urllib.request

# ── DB connection ──
import psycopg2

DB_URL = os.environ.get(
    "DATABASE_URL_SYNC",
    "postgresql://music_user:music_pass@localhost:5432/music_service",
)
conn = psycopg2.connect(DB_URL)
conn.autocommit = True
cur = conn.cursor()

# ── MinIO (S3) ──
from minio import Minio

S3_ENDPOINT = os.environ.get("S3_ENDPOINT", "http://localhost:9000").replace("http://", "").replace("https://", "")
S3_ACCESS = os.environ.get("S3_ACCESS_KEY", "minioadmin")
S3_SECRET = os.environ.get("S3_SECRET_KEY", "minioadmin")
BUCKET = os.environ.get("S3_BUCKET_NAME", "music-files")

minio_client = Minio(S3_ENDPOINT, access_key=S3_ACCESS, secret_key=S3_SECRET, secure=False)
if not minio_client.bucket_exists(BUCKET):
    minio_client.make_bucket(BUCKET)

# ── Artist: Kendrick Lamar ──
ARTIST_NAME = "Kendrick Lamar"

cur.execute("SELECT id FROM artists WHERE name = %s", (ARTIST_NAME,))
row = cur.fetchone()
if row:
    artist_id = str(row[0])
    print(f"[OK] Artist exists: {ARTIST_NAME} ({artist_id})")
else:
    artist_id = str(uuid.uuid4())
    cur.execute(
        "INSERT INTO artists (id, name, genre, bio) VALUES (%s, %s, %s, %s)",
        (artist_id, ARTIST_NAME, "hip-hop", "Kendrick Lamar Duckworth is an American rapper and songwriter."),
    )
    print(f"[+] Created artist: {ARTIST_NAME} ({artist_id})")

# ── Album: GNX ──
ALBUM_TITLE = "GNX"
ALBUM_RELEASE = "2024-11-22"

cur.execute("SELECT id FROM albums WHERE title = %s AND artist_id = %s", (ALBUM_TITLE, artist_id))
row = cur.fetchone()
if row:
    album_id = str(row[0])
    print(f"[OK] Album exists: {ALBUM_TITLE} ({album_id})")
else:
    album_id = str(uuid.uuid4())
    cur.execute(
        """INSERT INTO albums (id, artist_id, title, release_date, genre, total_tracks)
           VALUES (%s, %s, %s, %s, %s, %s)""",
        (album_id, artist_id, ALBUM_TITLE, ALBUM_RELEASE, "hip-hop", 12),
    )
    print(f"[+] Created album: {ALBUM_TITLE} ({album_id})")

# ── Track mapping: filename → (track_title, track_number) ──
# Order matches the official GNX tracklist
GNX_TRACKS = [
    ("wacced out murals",  1, "wacced out murals"),
    ("squabble up",        2, "squabble up"),
    ("luther",             3, "luther"),       # solo version
    ("man at the garden",  4, "man at the garden"),
    ("hey now",            5, "hey now"),
    ("reincarnated",       6, "reincarnated"),
    ("tv off",             7, "tv off"),
    ("dodger blue",        8, "dodger blue"),
    ("peekaboo",           9, "peekaboo"),
    ("heart pt. 6",       10, "heart pt. 6"),
    ("gnx",               11, "gnx"),
    ("gloria",            12, "gloria"),
]

SONGS_DIR = "/app/songs/"

def find_file_for_track(track_title):
    """Find MP3 file matching the track title."""
    lower_title = track_title.lower()
    for fname in os.listdir(SONGS_DIR):
        if not fname.lower().endswith(".mp3"):
            continue
        # Check if track title is contained in filename (case-insensitive)
        fname_lower = fname.lower()
        if lower_title in fname_lower and "kendrick" in fname_lower:
            # Skip the SZA version of luther  
            if track_title == "luther" and "sza" in fname_lower:
                continue
            return fname
    return None


def get_duration_ffprobe(filepath):
    """Get audio duration in seconds using ffprobe."""
    try:
        result = subprocess.run(
            ["ffprobe", "-v", "quiet", "-show_entries", "format=duration",
             "-of", "json", filepath],
            capture_output=True, text=True, timeout=30,
        )
        data = json.loads(result.stdout)
        return round(float(data["format"]["duration"]), 2)
    except Exception as e:
        print(f"  [!] ffprobe failed: {e}")
        return 0.0


def fetch_lyrics_lrclib(track_name, artist_name, album_name, duration):
    """Fetch lyrics from lrclib.net API."""
    params = urllib.parse.urlencode({
        "track_name": track_name,
        "artist_name": artist_name,
        "album_name": album_name,
        "duration": int(duration),
    })
    url = f"https://lrclib.net/api/get?{params}"
    headers = {
        "User-Agent": "MusicService v1.0 (https://github.com/music-service)"
    }

    try:
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=15) as resp:
            if resp.status == 200:
                data = json.loads(resp.read().decode())
                return data.get("plainLyrics"), data.get("syncedLyrics")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            # Try search as fallback
            return fetch_lyrics_lrclib_search(track_name, artist_name)
        print(f"  [!] lrclib HTTP error: {e.code}")
    except Exception as e:
        print(f"  [!] lrclib error: {e}")
    return None, None


def fetch_lyrics_lrclib_search(track_name, artist_name):
    """Fallback: search lyrics on lrclib.net."""
    params = urllib.parse.urlencode({
        "track_name": track_name,
        "artist_name": artist_name,
    })
    url = f"https://lrclib.net/api/search?{params}"
    headers = {
        "User-Agent": "MusicService v1.0 (https://github.com/music-service)"
    }

    try:
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode())
            if data and len(data) > 0:
                best = data[0]
                return best.get("plainLyrics"), best.get("syncedLyrics")
    except Exception as e:
        print(f"  [!] lrclib search error: {e}")
    return None, None


def upload_to_s3(track_id, filepath, filename):
    """Upload audio file to MinIO."""
    key = f"tracks/{track_id}/{filename}"
    minio_client.fput_object(BUCKET, key, filepath, content_type="audio/mpeg")
    return key


# ── Process each track ──
print("\n" + "=" * 60)
print("Adding GNX tracks...")
print("=" * 60)

created_track_ids = []

for track_title, track_num, search_title in GNX_TRACKS:
    print(f"\n[{track_num}/12] {track_title}")

    # Check if track already exists
    cur.execute(
        "SELECT id FROM tracks WHERE title = %s AND artist_id = %s AND album_id = %s",
        (track_title, artist_id, album_id),
    )
    existing = cur.fetchone()
    if existing:
        track_id = str(existing[0])
        print(f"  [OK] Already exists ({track_id})")
        created_track_ids.append(track_id)

        # Still check if lyrics exist
        cur.execute("SELECT id FROM lyrics WHERE track_id = %s", (track_id,))
        if not cur.fetchone():
            # Need to get duration
            cur.execute("SELECT duration FROM tracks WHERE id = %s", (track_id,))
            dur_row = cur.fetchone()
            duration = dur_row[0] if dur_row and dur_row[0] else 0
            
            print(f"  [~] Fetching lyrics from lrclib...")
            plain, synced = fetch_lyrics_lrclib(search_title, ARTIST_NAME, ALBUM_TITLE, duration)
            if plain:
                lyrics_id = str(uuid.uuid4())
                lang = "en"
                cur.execute(
                    "INSERT INTO lyrics (id, track_id, text, language, created_at) VALUES (%s, %s, %s, %s, NOW())",
                    (lyrics_id, track_id, plain, lang),
                )
                print(f"  [+] Lyrics added ({len(plain)} chars)")
            else:
                print(f"  [!] No lyrics found")
            time.sleep(0.5)  # Be polite to lrclib
        else:
            print(f"  [OK] Lyrics already exist")
        continue

    # Find the audio file
    filename = find_file_for_track(track_title)
    if not filename:
        print(f"  [!] No audio file found — skipping")
        continue

    filepath = os.path.join(SONGS_DIR, filename)
    print(f"  File: {filename}")

    # Get duration
    duration = get_duration_ffprobe(filepath)
    print(f"  Duration: {duration}s")

    # Create track ID and upload to S3
    track_id = str(uuid.uuid4())
    s3_key = upload_to_s3(track_id, filepath, filename)
    print(f"  [+] Uploaded to S3: {s3_key}")

    # Insert track into DB
    cur.execute(
        """INSERT INTO tracks (id, title, artist_id, album_id, duration, audio_key,
           audio_url, genre, bpm, play_count, like_count, popularity, created_at)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW())""",
        (
            track_id, track_title, artist_id, album_id, duration,
            s3_key, f"/tracks/{track_id}/stream", "hip-hop",
            None,  # bpm
            0, 0, 0,
        ),
    )
    print(f"  [+] Track inserted ({track_id})")
    created_track_ids.append(track_id)

    # Generate fingerprint
    try:
        result = subprocess.run(
            ["fpcalc", "-raw", "-json", filepath],
            capture_output=True, text=True, timeout=60,
        )
        if result.returncode == 0:
            fp_data = json.loads(result.stdout)
            fp_raw = fp_data.get("fingerprint", [])
            fp_dur = int(fp_data.get("duration", duration))
            if fp_raw:
                # Store raw fingerprint as JSON string in fingerprint_hash
                fp_id = str(uuid.uuid4())
                fp_hash_str = json.dumps(fp_raw)
                cur.execute(
                    """INSERT INTO audio_fingerprints
                       (id, track_id, fingerprint_hash, "offset", duration, created_at)
                       VALUES (%s, %s, %s, %s, %s, NOW())""",
                    (fp_id, track_id, fp_hash_str, 0, fp_dur),
                )
                print(f"  [+] Fingerprint generated ({len(fp_raw)} values)")
            else:
                print(f"  [!] Empty fingerprint")
        else:
            print(f"  [!] fpcalc failed: {result.stderr[:100]}")
    except Exception as e:
        print(f"  [!] Fingerprint error: {e}")

    # Fetch lyrics from lrclib
    print(f"  [~] Fetching lyrics from lrclib...")
    plain, synced = fetch_lyrics_lrclib(search_title, ARTIST_NAME, ALBUM_TITLE, duration)
    if plain:
        lyrics_id = str(uuid.uuid4())
        cur.execute(
            "INSERT INTO lyrics (id, track_id, text, language, created_at) VALUES (%s, %s, %s, %s, NOW())",
            (lyrics_id, track_id, plain, "en"),
        )
        print(f"  [+] Lyrics added ({len(plain)} chars)")
    else:
        print(f"  [!] No lyrics found on lrclib")

    time.sleep(0.5)  # Be polite to lrclib API

print("\n" + "=" * 60)
print(f"Done! Processed {len(created_track_ids)} tracks.")
print("=" * 60)

# ── Enrich with Spotify metadata ──
print("\n[~] Enriching with Spotify metadata...")

import httpx

SPOTIFY_ID = os.environ.get("SPOTIFY_CLIENT_ID", "")
SPOTIFY_SECRET = os.environ.get("SPOTIFY_CLIENT_SECRET", "")

if SPOTIFY_ID and SPOTIFY_SECRET:
    # Get Spotify token
    try:
        import base64
        auth_str = f"{SPOTIFY_ID}:{SPOTIFY_SECRET}"
        auth_b64 = base64.b64encode(auth_str.encode()).decode()
        
        req = urllib.request.Request(
            "https://accounts.spotify.com/api/token",
            data=urllib.parse.urlencode({"grant_type": "client_credentials"}).encode(),
            headers={
                "Authorization": f"Basic {auth_b64}",
                "Content-Type": "application/x-www-form-urlencoded",
            },
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            token_data = json.loads(resp.read().decode())
            spotify_token = token_data["access_token"]
        
        print(f"  [OK] Spotify token obtained")

        for track_id in created_track_ids:
            cur.execute("SELECT title, spotify_id FROM tracks WHERE id = %s", (track_id,))
            row = cur.fetchone()
            if not row:
                continue
            title, existing_spotify_id = row
            if existing_spotify_id:
                continue  # Already enriched

            # Search Spotify
            params = urllib.parse.urlencode({
                "q": f"track:{title} artist:{ARTIST_NAME}",
                "type": "track",
                "limit": 1,
            })
            url = f"https://api.spotify.com/v1/search?{params}"
            req = urllib.request.Request(url, headers={
                "Authorization": f"Bearer {spotify_token}",
            })
            try:
                with urllib.request.urlopen(req, timeout=10) as resp:
                    data = json.loads(resp.read().decode())
                    items = data.get("tracks", {}).get("items", [])
                    if items:
                        sp = items[0]
                        sp_id = sp["id"]
                        popularity = sp.get("popularity", 0)
                        cover_url = sp["album"]["images"][0]["url"] if sp["album"]["images"] else None

                        cur.execute(
                            """UPDATE tracks SET spotify_id = %s, popularity = %s, cover_url = %s
                               WHERE id = %s AND spotify_id IS NULL""",
                            (sp_id, popularity, cover_url, track_id),
                        )
                        print(f"  [+] Enriched: {title} (popularity={popularity})")
                        
                        # Update album cover if not set
                        if cover_url:
                            album_sp_id = sp["album"]["id"]
                            cur.execute(
                                "UPDATE albums SET cover_url = %s, spotify_id = %s WHERE id = %s AND cover_url IS NULL",
                                (cover_url, album_sp_id, album_id),
                            )
                        
                        # Update artist spotify_id
                        if sp["artists"]:
                            artist_sp_id = sp["artists"][0]["id"]
                            cur.execute(
                                "UPDATE artists SET spotify_id = %s WHERE id = %s AND spotify_id IS NULL",
                                (artist_sp_id, artist_id),
                            )
                    else:
                        print(f"  [!] Not found on Spotify: {title}")
            except Exception as e:
                print(f"  [!] Spotify search error for {title}: {e}")
            
            time.sleep(0.3)
    except Exception as e:
        print(f"  [!] Spotify auth error: {e}")
else:
    print("  [!] No Spotify credentials — skipping enrichment")

cur.close()
conn.close()
print("\n[DONE] All complete!")
