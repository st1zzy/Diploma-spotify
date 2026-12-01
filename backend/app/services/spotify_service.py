"""
Spotify Web API service for fetching track/artist/album metadata.
Uses Client Credentials flow (no user login required).
"""
import base64
import logging
from datetime import datetime, timezone, timedelta
from typing import Optional

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class SpotifyService:
    TOKEN_URL = "https://accounts.spotify.com/api/token"
    API_BASE = "https://api.spotify.com/v1"

    def __init__(self):
        settings = get_settings()
        self.client_id = settings.SPOTIFY_CLIENT_ID
        self.client_secret = settings.SPOTIFY_CLIENT_SECRET
        self._token: Optional[str] = None
        self._token_expires: Optional[datetime] = None

    async def _get_token(self) -> str:
        """Get or refresh Spotify access token via Client Credentials."""
        if self._token and self._token_expires and datetime.now(timezone.utc) < self._token_expires:
            return self._token

        if not self.client_id or not self.client_secret:
            raise ValueError("Spotify credentials not configured (SPOTIFY_CLIENT_ID / SPOTIFY_CLIENT_SECRET)")

        auth = base64.b64encode(f"{self.client_id}:{self.client_secret}".encode()).decode()

        async with httpx.AsyncClient() as client:
            resp = await client.post(
                self.TOKEN_URL,
                headers={
                    "Authorization": f"Basic {auth}",
                    "Content-Type": "application/x-www-form-urlencoded",
                },
                data={"grant_type": "client_credentials"},
            )
            resp.raise_for_status()
            data = resp.json()

        self._token = data["access_token"]
        self._token_expires = datetime.now(timezone.utc) + timedelta(seconds=data["expires_in"] - 60)
        logger.info("Spotify token obtained, expires in %d seconds", data["expires_in"])
        return self._token

    async def _request(self, endpoint: str, params: dict = None) -> dict:
        """Make authenticated GET request to Spotify API."""
        token = await self._get_token()
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                f"{self.API_BASE}{endpoint}",
                headers={"Authorization": f"Bearer {token}"},
                params=params or {},
                timeout=15,
            )
            resp.raise_for_status()
            return resp.json()

    async def search_track(self, query: str, limit: int = 5) -> list[dict]:
        """Search for tracks on Spotify."""
        data = await self._request("/search", {
            "q": query,
            "type": "track",
            "limit": limit,
        })
        return [self._parse_track(t) for t in data.get("tracks", {}).get("items", [])]

    async def get_track(self, spotify_id: str) -> dict:
        """Get track details by Spotify ID."""
        data = await self._request(f"/tracks/{spotify_id}")
        return self._parse_track(data)

    async def search_artist(self, query: str, limit: int = 5) -> list[dict]:
        """Search for artists on Spotify."""
        data = await self._request("/search", {
            "q": query,
            "type": "artist",
            "limit": limit,
        })
        return [self._parse_artist(a) for a in data.get("artists", {}).get("items", [])]

    async def get_artist(self, spotify_id: str) -> dict:
        """Get artist details by Spotify ID."""
        data = await self._request(f"/artists/{spotify_id}")
        return self._parse_artist(data)

    async def search_album(self, query: str, limit: int = 5) -> list[dict]:
        """Search for albums on Spotify."""
        data = await self._request("/search", {
            "q": query,
            "type": "album",
            "limit": limit,
        })
        return [self._parse_album(a) for a in data.get("albums", {}).get("items", [])]

    async def get_album(self, spotify_id: str) -> dict:
        """Get album details by Spotify ID."""
        data = await self._request(f"/albums/{spotify_id}")
        return self._parse_album(data)

    async def get_album_with_tracks(self, album_id: str) -> tuple[dict, list[dict]]:
        """
        Full album metadata plus all tracks (paginated).
        Each track dict includes album cover, artist, duration, spotify ids, etc.
        """
        album_raw = await self._request(f"/albums/{album_id}")
        parsed_album = self._parse_album(album_raw)
        tracks: list[dict] = []
        offset = 0
        while True:
            page = await self._request(
                f"/albums/{album_id}/tracks",
                {"limit": 50, "offset": offset},
            )
            items = page.get("items") or []
            for t in items:
                if not isinstance(t, dict):
                    continue
                merged = {**t, "album": album_raw}
                tracks.append(self._parse_track(merged))
            offset += len(items)
            if not items or len(items) < 50:
                break
        return parsed_album, tracks

    async def enrich_track(self, track_title: str, artist_name: str) -> Optional[dict]:
        """
        Search Spotify for a track by title + artist and return enriched metadata.
        Returns dict with track, artist, album info or None if not found.
        """
        query = f"track:{track_title} artist:{artist_name}"
        results = await self.search_track(query, limit=1)
        if not results:
            # Try broader search
            results = await self.search_track(f"{track_title} {artist_name}", limit=1)
        if not results:
            return None

        track_data = results[0]

        # Get full artist details for image and followers
        artist_detail = None
        if track_data.get("artist_spotify_id"):
            try:
                artist_detail = await self.get_artist(track_data["artist_spotify_id"])
            except Exception as e:
                logger.warning("Could not fetch artist details: %s", e)

        return {
            "track": track_data,
            "artist": artist_detail,
        }

    async def get_playlist_tracks(self, playlist_id: str, limit: int = 100) -> list[dict]:
        """Fetch public playlist tracks from Spotify."""
        items: list[dict] = []
        offset = 0
        remaining = max(limit, 1)
        while remaining > 0:
            batch_size = min(remaining, 100)
            data = await self._request(
                f"/playlists/{playlist_id}/tracks",
                {"limit": batch_size, "offset": offset},
            )
            rows = data.get("items", [])
            if not rows:
                break
            for row in rows:
                track_obj = row.get("track")
                if isinstance(track_obj, dict):
                    items.append(self._parse_track(track_obj))
            offset += len(rows)
            remaining -= len(rows)
            if len(rows) < batch_size:
                break
        return items

    @staticmethod
    def _parse_track(t: dict) -> dict:
        """Parse Spotify track object to our format."""
        album = t.get("album", {})
        artists = t.get("artists", [])
        artist = artists[0] if artists else {}

        # Get best quality album image
        images = album.get("images", [])
        cover_url = images[0]["url"] if images else None

        return {
            "spotify_id": t.get("id"),
            "title": t.get("name"),
            "artist_name": artist.get("name"),
            "artist_spotify_id": artist.get("id"),
            "album_title": album.get("name"),
            "album_spotify_id": album.get("id"),
            "cover_url": cover_url,
            "release_date": album.get("release_date"),
            "duration_ms": t.get("duration_ms"),
            "duration": (t.get("duration_ms", 0) or 0) / 1000.0,
            "popularity": t.get("popularity", 0),
            "preview_url": t.get("preview_url"),
            "spotify_url": t.get("external_urls", {}).get("spotify"),
            "track_number": t.get("track_number"),
            "album_total_tracks": album.get("total_tracks"),
            "album_type": album.get("album_type"),
        }

    @staticmethod
    def _parse_artist(a: dict) -> dict:
        """Parse Spotify artist object."""
        images = a.get("images", [])
        image_url = images[0]["url"] if images else None
        genres = a.get("genres", [])

        return {
            "spotify_id": a.get("id"),
            "name": a.get("name"),
            "image_url": image_url,
            "genre": genres[0] if genres else None,
            "genres": genres,
            "followers": a.get("followers", {}).get("total", 0),
            "popularity": a.get("popularity", 0),
            "spotify_url": a.get("external_urls", {}).get("spotify"),
        }

    @staticmethod
    def _parse_album(a: dict) -> dict:
        """Parse Spotify album object."""
        images = a.get("images", [])
        cover_url = images[0]["url"] if images else None
        artists = a.get("artists", [])
        artist = artists[0] if artists else {}

        return {
            "spotify_id": a.get("id"),
            "title": a.get("name"),
            "artist_name": artist.get("name"),
            "artist_spotify_id": artist.get("id"),
            "cover_url": cover_url,
            "release_date": a.get("release_date"),
            "total_tracks": a.get("total_tracks", 0),
            "album_type": a.get("album_type"),
            "genre": None,
            "spotify_url": a.get("external_urls", {}).get("spotify"),
        }


# Singleton
_spotify_service: Optional[SpotifyService] = None


def get_spotify_service() -> SpotifyService:
    global _spotify_service
    if _spotify_service is None:
        _spotify_service = SpotifyService()
    return _spotify_service
