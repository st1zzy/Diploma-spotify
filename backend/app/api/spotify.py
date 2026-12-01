"""
Spotify integration API endpoints.
Provides search and metadata enrichment from Spotify.
"""
import uuid
import logging
from difflib import SequenceMatcher
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from pydantic import BaseModel

from app.db.database import get_db
from app.models.track import Track
from app.models.artist import Artist
from app.models.album import Album
from app.models.user import User
from app.core.dependencies import get_current_user
from app.services.spotify_service import get_spotify_service

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Spotify Integration"])


# --- Schemas ---

class SpotifyTrackResult(BaseModel):
    spotify_id: str
    title: str
    artist_name: str | None = None
    artist_spotify_id: str | None = None
    album_title: str | None = None
    album_spotify_id: str | None = None
    cover_url: str | None = None
    release_date: str | None = None
    duration: float = 0
    popularity: int = 0
    preview_url: str | None = None
    spotify_url: str | None = None


class SpotifyArtistResult(BaseModel):
    spotify_id: str
    name: str
    image_url: str | None = None
    genre: str | None = None
    genres: list[str] = []
    followers: int = 0
    popularity: int = 0
    spotify_url: str | None = None


class EnrichResult(BaseModel):
    track_id: str
    status: str  # "enriched", "not_found", "error"
    spotify_track: SpotifyTrackResult | None = None
    message: str | None = None


class ArtistEnrichResult(BaseModel):
    artist_id: str
    artist_name: str
    status: str  # "enriched", "not_found", "error", "skipped"
    spotify_artist: SpotifyArtistResult | None = None
    message: str | None = None


def _build_artist_bio(name: str, genres: list[str] | None = None) -> str:
    """
    Build a neutral artist bio from Spotify metadata.
    Avoids unsupported claims such as nationality.
    """
    if genres:
        top = ", ".join(genres[:3])
        return f"{name} is an artist on Spotify known for {top}."
    return f"{name} is an artist available on Spotify."


def _normalize_name(name: str) -> str:
    return " ".join((name or "").strip().lower().split())


def _pick_best_artist_match(local_name: str, rows: list[dict]) -> Optional[dict]:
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


# --- Endpoints ---

@router.get("/spotify/search/tracks", response_model=list[SpotifyTrackResult])
async def spotify_search_tracks(
    q: str = Query(..., min_length=1, description="Search query"),
    limit: int = Query(5, ge=1, le=20),
):
    """Search tracks on Spotify."""
    spotify = get_spotify_service()
    try:
        results = await spotify.search_track(q, limit=limit)
        return results
    except ValueError as e:
        raise HTTPException(status_code=503, detail=str(e))
    except Exception as e:
        logger.error("Spotify search error: %s", e)
        raise HTTPException(status_code=502, detail=f"Spotify API error: {str(e)}")


@router.get("/spotify/search/artists", response_model=list[SpotifyArtistResult])
async def spotify_search_artists(
    q: str = Query(..., min_length=1, description="Search query"),
    limit: int = Query(5, ge=1, le=20),
):
    """Search artists on Spotify."""
    spotify = get_spotify_service()
    try:
        results = await spotify.search_artist(q, limit=limit)
        return results
    except ValueError as e:
        raise HTTPException(status_code=503, detail=str(e))
    except Exception as e:
        logger.error("Spotify search error: %s", e)
        raise HTTPException(status_code=502, detail=f"Spotify API error: {str(e)}")


@router.post("/spotify/enrich/track/{track_id}", response_model=EnrichResult)
async def enrich_track_from_spotify(
    track_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Enrich a local track with Spotify metadata:
    cover image, popularity, release date, duration, etc.
    """
    result = await db.execute(
        select(Track)
        .options(selectinload(Track.artist), selectinload(Track.album))
        .where(Track.id == track_id)
    )
    track = result.scalar_one_or_none()
    if not track:
        raise HTTPException(status_code=404, detail="Track not found")

    artist_name = track.artist.name if track.artist else "Unknown"

    spotify = get_spotify_service()
    try:
        enrichment = await spotify.enrich_track(track.title, artist_name)
    except ValueError as e:
        raise HTTPException(status_code=503, detail=str(e))
    except Exception as e:
        logger.error("Spotify enrich error: %s", e)
        return EnrichResult(track_id=str(track_id), status="error", message=str(e))

    if not enrichment:
        return EnrichResult(track_id=str(track_id), status="not_found", message="Not found on Spotify")

    sp_track = enrichment["track"]
    sp_artist = enrichment.get("artist")

    # Update track
    track.popularity = sp_track.get("popularity", 0)
    track.spotify_id = sp_track.get("spotify_id")
    if sp_track.get("cover_url"):
        track.cover_url = sp_track["cover_url"]

    # Update artist with Spotify data
    if sp_artist and track.artist:
        if sp_artist.get("image_url"):
            track.artist.image_url = sp_artist["image_url"]
        if sp_artist.get("followers"):
            track.artist.monthly_listeners = sp_artist["followers"]
        if sp_artist.get("genre") and not track.artist.genre:
            track.artist.genre = sp_artist["genre"]
        candidate_spotify_id = sp_artist.get("spotify_id")
        if candidate_spotify_id:
            existing_artist = await db.execute(
                select(Artist.id).where(
                    Artist.spotify_id == candidate_spotify_id,
                    Artist.id != track.artist.id,
                )
            )
            if existing_artist.scalar_one_or_none() is None:
                track.artist.spotify_id = candidate_spotify_id
        track.artist.bio = _build_artist_bio(
            track.artist.name,
            sp_artist.get("genres") or [],
        )

    # Update or create album with Spotify data
    if sp_track.get("album_spotify_id"):
        if track.album:
            if sp_track.get("cover_url"):
                track.album.cover_url = sp_track["cover_url"]
            if sp_track.get("release_date"):
                try:
                    rd = sp_track["release_date"]
                    if len(rd) == 4:
                        track.album.release_date = date(int(rd), 1, 1)
                    elif len(rd) == 7:
                        track.album.release_date = date(int(rd[:4]), int(rd[5:7]), 1)
                    else:
                        track.album.release_date = date.fromisoformat(rd)
                except Exception:
                    pass
            if sp_track.get("album_total_tracks"):
                track.album.total_tracks = sp_track["album_total_tracks"]
            track.album.spotify_id = sp_track.get("album_spotify_id")

    await db.flush()

    return EnrichResult(
        track_id=str(track_id),
        status="enriched",
        spotify_track=SpotifyTrackResult(**{k: v for k, v in sp_track.items()
                                            if k in SpotifyTrackResult.model_fields}),
    )


@router.post("/spotify/enrich/all", response_model=list[EnrichResult])
async def enrich_all_tracks(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Enrich all tracks that don't have spotify_id yet."""
    result = await db.execute(
        select(Track)
        .options(selectinload(Track.artist), selectinload(Track.album))
        .where(Track.spotify_id.is_(None))
    )
    tracks = result.scalars().all()

    spotify = get_spotify_service()
    results = []

    for track in tracks:
        artist_name = track.artist.name if track.artist else "Unknown"
        try:
            enrichment = await spotify.enrich_track(track.title, artist_name)
            if not enrichment:
                results.append(EnrichResult(
                    track_id=str(track.id), status="not_found",
                    message=f"'{track.title}' by {artist_name} not found on Spotify"
                ))
                continue

            sp_track = enrichment["track"]
            sp_artist = enrichment.get("artist")

            # Update track
            track.popularity = sp_track.get("popularity", 0)
            track.spotify_id = sp_track.get("spotify_id")
            if sp_track.get("cover_url"):
                track.cover_url = sp_track["cover_url"]

            # Update artist
            if sp_artist and track.artist:
                if sp_artist.get("image_url"):
                    track.artist.image_url = sp_artist["image_url"]
                if sp_artist.get("followers"):
                    track.artist.monthly_listeners = sp_artist["followers"]
                if sp_artist.get("genre") and not track.artist.genre:
                    track.artist.genre = sp_artist["genre"]
                candidate_spotify_id = sp_artist.get("spotify_id")
                if candidate_spotify_id and not track.artist.spotify_id:
                    existing_artist = await db.execute(
                        select(Artist.id).where(
                            Artist.spotify_id == candidate_spotify_id,
                            Artist.id != track.artist.id,
                        )
                    )
                    if existing_artist.scalar_one_or_none() is None:
                        track.artist.spotify_id = candidate_spotify_id
                track.artist.bio = _build_artist_bio(
                    track.artist.name,
                    sp_artist.get("genres") or [],
                )

            # Update album
            if track.album:
                if sp_track.get("cover_url"):
                    track.album.cover_url = sp_track["cover_url"]
                if sp_track.get("release_date"):
                    try:
                        rd = sp_track["release_date"]
                        if len(rd) == 4:
                            track.album.release_date = date(int(rd), 1, 1)
                        elif len(rd) == 7:
                            track.album.release_date = date(int(rd[:4]), int(rd[5:7]), 1)
                        else:
                            track.album.release_date = date.fromisoformat(rd)
                    except Exception:
                        pass
                if sp_track.get("album_total_tracks"):
                    track.album.total_tracks = sp_track["album_total_tracks"]
                if not track.album.spotify_id:
                    track.album.spotify_id = sp_track.get("album_spotify_id")

            results.append(EnrichResult(
                track_id=str(track.id), status="enriched",
                spotify_track=SpotifyTrackResult(**{k: v for k, v in sp_track.items()
                                                    if k in SpotifyTrackResult.model_fields}),
            ))
            logger.info("Enriched track '%s' by '%s' from Spotify", track.title, artist_name)

        except Exception as e:
            logger.error("Error enriching track '%s': %s", track.title, e)
            results.append(EnrichResult(
                track_id=str(track.id), status="error", message=str(e)
            ))

    await db.flush()
    return results


@router.post("/spotify/enrich/artists", response_model=list[ArtistEnrichResult])
async def enrich_all_artists(
    only_missing_images: bool = Query(False, description="Enrich only artists without image"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Enrich all artists with Spotify metadata.
    Updates image, listeners, genre and optionally rewrites bio to neutral text.
    """
    query = select(Artist).order_by(Artist.name)
    if only_missing_images:
        query = query.where(Artist.image_url.is_(None))
    artists_result = await db.execute(query)
    artists = artists_result.scalars().all()
    owner_by_spotify_id = {
        artist.spotify_id: artist.id
        for artist in artists
        if artist.spotify_id
    }

    spotify = get_spotify_service()
    results: list[ArtistEnrichResult] = []

    for artist in artists:
        try:
            spotify_artist = None
            if artist.spotify_id:
                spotify_artist = await spotify.get_artist(artist.spotify_id)
            else:
                rows = await spotify.search_artist(artist.name, limit=5)
                spotify_artist = _pick_best_artist_match(artist.name, rows)

            if not spotify_artist:
                results.append(
                    ArtistEnrichResult(
                        artist_id=str(artist.id),
                        artist_name=artist.name,
                        status="not_found",
                        message="Artist not found on Spotify",
                    )
                )
                continue

            candidate_spotify_id = spotify_artist.get("spotify_id")
            spotify_id_conflict = False
            if candidate_spotify_id:
                owner = owner_by_spotify_id.get(candidate_spotify_id)
                if owner and owner != artist.id:
                    spotify_id_conflict = True
                else:
                    artist.spotify_id = candidate_spotify_id
                    owner_by_spotify_id[candidate_spotify_id] = artist.id
            if spotify_artist.get("image_url"):
                artist.image_url = spotify_artist["image_url"]
            if spotify_artist.get("followers") is not None:
                artist.monthly_listeners = spotify_artist["followers"]
            if spotify_artist.get("genre"):
                artist.genre = spotify_artist["genre"]
            artist.bio = _build_artist_bio(
                artist.name,
                spotify_artist.get("genres") or [],
            )

            results.append(
                ArtistEnrichResult(
                    artist_id=str(artist.id),
                    artist_name=artist.name,
                    status="skipped" if spotify_id_conflict else "enriched",
                    message=(
                        f"spotify_id {candidate_spotify_id} already linked to another artist"
                        if spotify_id_conflict and candidate_spotify_id
                        else None
                    ),
                    spotify_artist=SpotifyArtistResult(
                        **{
                            k: v
                            for k, v in spotify_artist.items()
                            if k in SpotifyArtistResult.model_fields
                        }
                    ),
                )
            )
        except Exception as e:
            logger.error("Error enriching artist '%s': %s", artist.name, e)
            results.append(
                ArtistEnrichResult(
                    artist_id=str(artist.id),
                    artist_name=artist.name,
                    status="error",
                    message=str(e),
                )
            )

    await db.flush()
    return results
