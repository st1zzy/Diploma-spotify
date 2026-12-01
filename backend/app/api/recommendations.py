import uuid
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.database import get_db
from app.models.track import Track
from app.models.user import User
from app.schemas.music import RecommendationResponse, TrackResponse
from app.core.dependencies import get_current_user_optional
from app.ml.recommender import (
    hybrid_recommend,
    get_similar_tracks,
    get_mood_recommendations,
    wave_recommend,
)

router = APIRouter(prefix="/recommendations", tags=["Recommendations"])


async def _popular_tracks(db: AsyncSession, limit: int) -> RecommendationResponse:
    result = await db.execute(
        select(Track)
        .options(selectinload(Track.artist))
        .order_by(Track.play_count.desc())
        .limit(limit)
    )
    tracks = result.scalars().all()
    for track in tracks:
        track.artist_name = track.artist.name if track.artist else None
    return RecommendationResponse(
        tracks=[TrackResponse.model_validate(t) for t in tracks],
        strategy="popular",
    )


async def _hydrate_tracks_by_ids(db: AsyncSession, track_ids: list[uuid.UUID]) -> list[TrackResponse]:
    if not track_ids:
        return []
    result = await db.execute(
        select(Track)
        .options(selectinload(Track.artist))
        .where(Track.id.in_(track_ids))
    )
    tracks_map = {t.id: t for t in result.scalars().all()}
    for track in tracks_map.values():
        track.artist_name = track.artist.name if track.artist else None
    return [
        TrackResponse.model_validate(tracks_map[track_id])
        for track_id in track_ids
        if track_id in tracks_map
    ]


@router.get("", response_model=RecommendationResponse)
async def get_recommendations(
    limit: int = Query(20, ge=1, le=100),
    current_user: Optional[User] = Depends(get_current_user_optional),
    db: AsyncSession = Depends(get_db),
):
    """Get personalized hybrid recommendations for the current user."""
    if current_user is None:
        return await _popular_tracks(db, limit)

    recs, strategy = await hybrid_recommend(
        user_id=current_user.id,
        db=db,
        limit=limit,
    )

    if not recs:
        return await _popular_tracks(db, limit)

    track_ids = [r[0] for r in recs]
    ordered_tracks = await _hydrate_tracks_by_ids(db, track_ids)

    return RecommendationResponse(tracks=ordered_tracks, strategy=strategy)


@router.get("/wave", response_model=RecommendationResponse)
async def get_wave(
    limit: int = Query(30, ge=1, le=100),
    current_user: Optional[User] = Depends(get_current_user_optional),
    db: AsyncSession = Depends(get_db),
):
    """Get personalized "My Wave" radio recommendations."""
    if current_user is None:
        return await _popular_tracks(db, limit)

    recs, strategy = await wave_recommend(
        user_id=current_user.id,
        db=db,
        limit=limit,
    )
    if not recs:
        return await _popular_tracks(db, limit)
    track_ids = [row[0] for row in recs]
    ordered_tracks = await _hydrate_tracks_by_ids(db, track_ids)
    return RecommendationResponse(tracks=ordered_tracks, strategy=strategy)


@router.get("/similar/{track_id}", response_model=RecommendationResponse)
async def get_similar(
    track_id: uuid.UUID,
    limit: int = Query(10, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
):
    """Get tracks similar to a specific track."""
    recs = await get_similar_tracks(track_id, db, limit)

    if not recs:
        return RecommendationResponse(tracks=[], strategy="content_based")

    track_ids = [r[0] for r in recs]
    ordered_tracks = await _hydrate_tracks_by_ids(db, track_ids)

    return RecommendationResponse(tracks=ordered_tracks, strategy="content_based")


@router.get("/mood", response_model=RecommendationResponse)
async def get_mood_based(
    mood: str = Query(..., description="Mood: happy, sad, energetic, calm, angry, romantic"),
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    """Get recommendations based on mood."""
    track_ids = await get_mood_recommendations(mood, db, limit)

    if not track_ids:
        return RecommendationResponse(tracks=[], strategy="mood")

    result = await db.execute(
        select(Track)
        .options(selectinload(Track.artist))
        .where(Track.id.in_(track_ids))
    )
    tracks = result.scalars().all()
    for track in tracks:
        track.artist_name = track.artist.name if track.artist else None

    return RecommendationResponse(
        tracks=[TrackResponse.model_validate(t) for t in tracks],
        strategy="mood",
    )
