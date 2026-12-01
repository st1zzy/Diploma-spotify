import uuid
from datetime import datetime, timezone, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, func, desc, cast, Date
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.database import get_db
from app.models.track import Track
from app.models.artist import Artist
from app.models.listening import UserListeningHistory, UserLike
from app.models.playlist import Playlist
from app.models.user import User
from app.core.dependencies import get_current_user

router = APIRouter(prefix="/users/me", tags=["User Stats"])


@router.get("/stats")
async def get_user_stats(
    days: int = Query(30, ge=7, le=365, description="Period for activity chart"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get comprehensive user listening statistics."""
    user_id = current_user.id

    # Total listening time (seconds)
    total_time_result = await db.execute(
        select(func.coalesce(func.sum(UserListeningHistory.duration_listened), 0))
        .where(UserListeningHistory.user_id == user_id)
    )
    total_listening_seconds = float(total_time_result.scalar_one())

    # Total tracks listened count
    total_listens_result = await db.execute(
        select(func.count(UserListeningHistory.id))
        .where(UserListeningHistory.user_id == user_id)
    )
    total_listens = total_listens_result.scalar_one()

    # Unique tracks listened
    unique_tracks_result = await db.execute(
        select(func.count(func.distinct(UserListeningHistory.track_id)))
        .where(UserListeningHistory.user_id == user_id)
    )
    unique_tracks = unique_tracks_result.scalar_one()

    # Total likes
    total_likes_result = await db.execute(
        select(func.count(UserLike.id))
        .where(UserLike.user_id == user_id)
    )
    total_likes = total_likes_result.scalar_one()

    # Total playlists
    total_playlists_result = await db.execute(
        select(func.count(Playlist.id))
        .where(Playlist.user_id == user_id)
    )
    total_playlists = total_playlists_result.scalar_one()

    # Top 5 genres
    top_genres_result = await db.execute(
        select(Track.genre, func.count(UserListeningHistory.id).label("cnt"))
        .join(Track, Track.id == UserListeningHistory.track_id)
        .where(UserListeningHistory.user_id == user_id)
        .where(Track.genre.is_not(None))
        .group_by(Track.genre)
        .order_by(desc("cnt"))
        .limit(5)
    )
    top_genres = [
        {"genre": row[0], "count": row[1]}
        for row in top_genres_result.all()
    ]

    # Top 5 artists
    top_artists_result = await db.execute(
        select(Artist.id, Artist.name, Artist.image_url, func.count(UserListeningHistory.id).label("cnt"))
        .join(Track, Track.id == UserListeningHistory.track_id)
        .join(Artist, Artist.id == Track.artist_id)
        .where(UserListeningHistory.user_id == user_id)
        .group_by(Artist.id, Artist.name, Artist.image_url)
        .order_by(desc("cnt"))
        .limit(5)
    )
    top_artists = [
        {"id": str(row[0]), "name": row[1], "image_url": row[2], "count": row[3]}
        for row in top_artists_result.all()
    ]

    # Activity chart: listens per day for last N days
    since = datetime.now(timezone.utc) - timedelta(days=days)
    activity_result = await db.execute(
        select(
            cast(UserListeningHistory.listened_at, Date).label("day"),
            func.count(UserListeningHistory.id).label("cnt"),
            func.coalesce(func.sum(UserListeningHistory.duration_listened), 0).label("duration"),
        )
        .where(UserListeningHistory.user_id == user_id)
        .where(UserListeningHistory.listened_at >= since)
        .group_by("day")
        .order_by("day")
    )
    activity = [
        {
            "date": row[0].isoformat() if row[0] else None,
            "count": row[1],
            "duration": float(row[2]),
        }
        for row in activity_result.all()
    ]

    return {
        "total_listening_seconds": total_listening_seconds,
        "total_listening_minutes": round(total_listening_seconds / 60, 1),
        "total_listening_hours": round(total_listening_seconds / 3600, 1),
        "total_listens": total_listens,
        "unique_tracks": unique_tracks,
        "total_likes": total_likes,
        "total_playlists": total_playlists,
        "top_genres": top_genres,
        "top_artists": top_artists,
        "activity": activity,
    }
