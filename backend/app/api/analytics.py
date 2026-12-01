from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.encoders import jsonable_encoder
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, get_current_user_optional
from app.db.database import get_db
from app.models.user import User
from app.schemas.analytics import (
    GenreDistributionResponse,
    TopArtistsResponse,
    TopTracksResponse,
    TrendingResponse,
    UserStatsResponse,
    UserTotals,
)
from app.services.analytics_service import (
    fetch_genre_distribution,
    fetch_top_artists,
    fetch_top_tracks,
    fetch_trending_tracks,
    fetch_user_activity_daily,
    fetch_user_top_artists,
    fetch_user_top_genres,
    fetch_user_totals,
    resolve_trending_window,
    resolve_window,
)
from app.services.cache_service import get_cache_service

router = APIRouter(prefix="/analytics", tags=["Analytics"])


@router.get("/top-tracks", response_model=TopTracksResponse)
async def top_tracks(
    window: str = Query("7d", pattern="^(24h|7d|30d)$"),
    limit: int = Query(20, ge=1, le=100),
    genre: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
):
    cache = get_cache_service()
    cache_key = f"analytics:top-tracks:{window}:{limit}:{genre or 'all'}"
    cached = await cache.get_json(cache_key)
    if cached:
        return cached

    since = datetime.now(timezone.utc) - resolve_window(window)
    items = await fetch_top_tracks(db, since=since, limit=limit, genre=genre)
    payload = TopTracksResponse(
        window=window,
        generated_at=datetime.now(timezone.utc),
        items=items,
    )
    encoded = jsonable_encoder(payload)
    await cache.set_json(cache_key, encoded, ttl_seconds=600)
    return payload


@router.get("/top-artists", response_model=TopArtistsResponse)
async def top_artists(
    window: str = Query("7d", pattern="^(24h|7d|30d)$"),
    limit: int = Query(20, ge=1, le=100),
    genre: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
):
    cache = get_cache_service()
    cache_key = f"analytics:top-artists:{window}:{limit}:{genre or 'all'}"
    cached = await cache.get_json(cache_key)
    if cached:
        return cached

    since = datetime.now(timezone.utc) - resolve_window(window)
    items = await fetch_top_artists(db, since=since, limit=limit, genre=genre)
    payload = TopArtistsResponse(
        window=window,
        generated_at=datetime.now(timezone.utc),
        items=items,
    )
    encoded = jsonable_encoder(payload)
    await cache.set_json(cache_key, encoded, ttl_seconds=600)
    return payload


@router.get("/trending", response_model=TrendingResponse)
async def trending(
    window: str = Query("24h", pattern="^(3h|24h)$"),
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    cache = get_cache_service()
    algo_version = "v1"
    cache_key = f"analytics:trending:{window}:{algo_version}:{limit}"
    cached = await cache.get_json(cache_key)
    if cached:
        return cached

    items = await fetch_trending_tracks(
        db,
        window_delta=resolve_trending_window(window),
        limit=limit,
    )
    payload = TrendingResponse(
        window=window,
        algorithm_version=algo_version,
        generated_at=datetime.now(timezone.utc),
        items=items,
    )
    encoded = jsonable_encoder(payload)
    await cache.set_json(cache_key, encoded, ttl_seconds=90)
    return payload


@router.get("/user-stats", response_model=UserStatsResponse)
async def user_stats(
    days: int = Query(30, ge=7, le=365),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    cache = get_cache_service()
    cache_key = f"analytics:user-stats:{current_user.id}:{days}"
    cached = await cache.get_json(cache_key)
    if cached:
        return cached

    totals = await fetch_user_totals(db, current_user.id)
    top_genres = await fetch_user_top_genres(db, current_user.id)
    top_artists = await fetch_user_top_artists(db, current_user.id)
    since = datetime.now(timezone.utc) - timedelta(days=days)
    activity_daily = await fetch_user_activity_daily(db, current_user.id, since=since)

    listening_seconds = float(totals["listening_seconds"])
    payload = UserStatsResponse(
        days=days,
        generated_at=datetime.now(timezone.utc),
        totals=UserTotals(
            listening_seconds=listening_seconds,
            listening_minutes=round(listening_seconds / 60, 1),
            listening_hours=round(listening_seconds / 3600, 1),
            listens=int(totals["listens"]),
            unique_tracks=int(totals["unique_tracks"]),
            likes=int(totals["likes"]),
            playlists=int(totals["playlists"]),
        ),
        top_genres=top_genres,
        top_artists=top_artists,
        activity_daily=activity_daily,
    )
    encoded = jsonable_encoder(payload)
    await cache.set_json(cache_key, encoded, ttl_seconds=180)
    return payload


@router.get("/genre-distribution", response_model=GenreDistributionResponse)
async def genre_distribution(
    window: str = Query("7d", pattern="^(24h|7d|30d)$"),
    scope: str = Query("global", pattern="^(global|user)$"),
    current_user: User | None = Depends(get_current_user_optional),
    db: AsyncSession = Depends(get_db),
):
    if scope == "user" and current_user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required for user scope",
        )

    user_id_str = str(current_user.id) if current_user else "none"
    cache = get_cache_service()
    cache_key = f"analytics:genre-distribution:{scope}:{window}:{user_id_str}"
    cached = await cache.get_json(cache_key)
    if cached:
        return cached

    since = datetime.now(timezone.utc) - resolve_window(window)
    items = await fetch_genre_distribution(
        db,
        since=since,
        scope=scope,
        user_id=current_user.id if current_user else None,
    )
    payload = GenreDistributionResponse(
        window=window,
        scope=scope,
        generated_at=datetime.now(timezone.utc),
        items=items,
    )
    encoded = jsonable_encoder(payload)
    await cache.set_json(cache_key, encoded, ttl_seconds=900)
    return payload
