from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


WINDOW_TO_DELTA = {
    "24h": timedelta(hours=24),
    "7d": timedelta(days=7),
    "30d": timedelta(days=30),
}

TRENDING_WINDOWS = {
    "3h": timedelta(hours=3),
    "24h": timedelta(hours=24),
}


def resolve_window(window: str) -> timedelta:
    return WINDOW_TO_DELTA.get(window, WINDOW_TO_DELTA["7d"])


def resolve_trending_window(window: str) -> timedelta:
    return TRENDING_WINDOWS.get(window, TRENDING_WINDOWS["24h"])


async def fetch_top_tracks(
    db: AsyncSession,
    since: datetime,
    limit: int,
    genre: str | None = None,
) -> list[dict[str, Any]]:
    genre_filter = "AND t.genre = :genre" if genre else ""
    query = text(
        f"""
        SELECT
          t.id AS track_id,
          t.title AS title,
          a.name AS artist_name,
          COUNT(*)::int AS plays,
          COUNT(DISTINCT h.user_id)::int AS unique_users,
          COALESCE(AVG(
            CASE
              WHEN t.duration > 0 THEN LEAST(h.duration_listened / t.duration, 1.0)
              ELSE 0
            END
          ), 0)::float AS avg_listen_ratio
        FROM user_listening_history h
        JOIN tracks t ON t.id = h.track_id
        JOIN artists a ON a.id = t.artist_id
        WHERE h.listened_at >= :since
          {genre_filter}
        GROUP BY t.id, t.title, a.name
        ORDER BY plays DESC
        LIMIT :limit
        """
    )
    params: dict[str, Any] = {"since": since, "limit": limit}
    if genre:
        params["genre"] = genre
    result = await db.execute(query, params)
    return [dict(row._mapping) for row in result]


async def fetch_top_artists(
    db: AsyncSession,
    since: datetime,
    limit: int,
    genre: str | None = None,
) -> list[dict[str, Any]]:
    genre_filter = "AND t.genre = :genre" if genre else ""
    query = text(
        f"""
        SELECT
          a.id AS artist_id,
          a.name AS name,
          COUNT(*)::int AS plays,
          COUNT(DISTINCT h.user_id)::int AS unique_listeners,
          COUNT(DISTINCT t.id)::int AS tracks_in_top
        FROM user_listening_history h
        JOIN tracks t ON t.id = h.track_id
        JOIN artists a ON a.id = t.artist_id
        WHERE h.listened_at >= :since
          {genre_filter}
        GROUP BY a.id, a.name
        ORDER BY plays DESC
        LIMIT :limit
        """
    )
    params: dict[str, Any] = {"since": since, "limit": limit}
    if genre:
        params["genre"] = genre
    result = await db.execute(query, params)
    return [dict(row._mapping) for row in result]


async def fetch_trending_tracks(
    db: AsyncSession,
    window_delta: timedelta,
    limit: int,
) -> list[dict[str, Any]]:
    now = datetime.now(timezone.utc)
    current_since = now - window_delta
    previous_since = current_since - window_delta

    query = text(
        """
        WITH cur AS (
          SELECT
            track_id,
            COUNT(*) AS plays_cur,
            COUNT(DISTINCT user_id) AS users_cur
          FROM user_listening_history
          WHERE listened_at >= :current_since
          GROUP BY track_id
        ),
        prev AS (
          SELECT
            track_id,
            COUNT(*) AS plays_prev
          FROM user_listening_history
          WHERE listened_at >= :previous_since
            AND listened_at < :current_since
          GROUP BY track_id
        )
        SELECT
          t.id AS track_id,
          t.title AS title,
          a.name AS artist_name,
          (
            (cur.plays_cur * 1.0 + cur.users_cur * 1.5)
            / GREATEST(COALESCE(prev.plays_prev, 1), 1)
          )::float AS trend_score,
          cur.plays_cur::int AS plays_24h,
          (
            cur.plays_cur::numeric / GREATEST(COALESCE(prev.plays_prev, 1), 1)
          )::float AS growth_vs_prev_24h
        FROM cur
        JOIN tracks t ON t.id = cur.track_id
        JOIN artists a ON a.id = t.artist_id
        LEFT JOIN prev ON prev.track_id = cur.track_id
        ORDER BY trend_score DESC
        LIMIT :limit
        """
    )
    result = await db.execute(
        query,
        {
            "current_since": current_since,
            "previous_since": previous_since,
            "limit": limit,
        },
    )
    return [dict(row._mapping) for row in result]


async def fetch_user_totals(db: AsyncSession, user_id: UUID) -> dict[str, Any]:
    query = text(
        """
        WITH listening AS (
          SELECT
            COALESCE(SUM(duration_listened), 0) AS listening_seconds,
            COUNT(*) AS listens,
            COUNT(DISTINCT track_id) AS unique_tracks
          FROM user_listening_history
          WHERE user_id = :user_id
        ),
        likes AS (
          SELECT COUNT(*) AS likes
          FROM user_likes
          WHERE user_id = :user_id
        ),
        playlists AS (
          SELECT COUNT(*) AS playlists
          FROM playlists
          WHERE user_id = :user_id
        )
        SELECT
          listening.listening_seconds::float AS listening_seconds,
          listening.listens::int AS listens,
          listening.unique_tracks::int AS unique_tracks,
          likes.likes::int AS likes,
          playlists.playlists::int AS playlists
        FROM listening, likes, playlists
        """
    )
    result = await db.execute(query, {"user_id": user_id})
    row = result.one()
    return dict(row._mapping)


async def fetch_user_top_genres(db: AsyncSession, user_id: UUID, limit: int = 5) -> list[dict[str, Any]]:
    query = text(
        """
        SELECT
          t.genre AS genre,
          COUNT(*)::int AS count
        FROM user_listening_history h
        JOIN tracks t ON t.id = h.track_id
        WHERE h.user_id = :user_id
          AND t.genre IS NOT NULL
        GROUP BY t.genre
        ORDER BY count DESC
        LIMIT :limit
        """
    )
    result = await db.execute(query, {"user_id": user_id, "limit": limit})
    return [dict(row._mapping) for row in result]


async def fetch_user_top_artists(db: AsyncSession, user_id: UUID, limit: int = 5) -> list[dict[str, Any]]:
    query = text(
        """
        SELECT
          a.id AS artist_id,
          a.name AS name,
          a.image_url AS image_url,
          COUNT(*)::int AS count
        FROM user_listening_history h
        JOIN tracks t ON t.id = h.track_id
        JOIN artists a ON a.id = t.artist_id
        WHERE h.user_id = :user_id
        GROUP BY a.id, a.name, a.image_url
        ORDER BY count DESC
        LIMIT :limit
        """
    )
    result = await db.execute(query, {"user_id": user_id, "limit": limit})
    return [dict(row._mapping) for row in result]


async def fetch_user_activity_daily(
    db: AsyncSession,
    user_id: UUID,
    since: datetime,
) -> list[dict[str, Any]]:
    query = text(
        """
        SELECT
          DATE(h.listened_at) AS date,
          COUNT(*)::int AS count,
          COALESCE(SUM(h.duration_listened), 0)::float AS duration
        FROM user_listening_history h
        WHERE h.user_id = :user_id
          AND h.listened_at >= :since
        GROUP BY DATE(h.listened_at)
        ORDER BY date
        """
    )
    result = await db.execute(query, {"user_id": user_id, "since": since})
    return [dict(row._mapping) for row in result]


async def fetch_genre_distribution(
    db: AsyncSession,
    since: datetime,
    scope: str,
    user_id: UUID | None = None,
) -> list[dict[str, Any]]:
    user_filter = "AND h.user_id = :user_id" if scope == "user" and user_id else ""
    query = text(
        f"""
        WITH grouped AS (
          SELECT
            t.genre AS genre,
            COUNT(*)::int AS plays
          FROM user_listening_history h
          JOIN tracks t ON t.id = h.track_id
          WHERE h.listened_at >= :since
            AND t.genre IS NOT NULL
            {user_filter}
          GROUP BY t.genre
        ),
        totals AS (
          SELECT COALESCE(SUM(plays), 0) AS total_plays
          FROM grouped
        )
        SELECT
          g.genre,
          g.plays,
          CASE
            WHEN totals.total_plays > 0 THEN (g.plays::float / totals.total_plays::float)
            ELSE 0
          END AS share
        FROM grouped g, totals
        ORDER BY g.plays DESC
        """
    )
    params: dict[str, Any] = {"since": since}
    if scope == "user" and user_id:
        params["user_id"] = user_id
    result = await db.execute(query, params)
    return [dict(row._mapping) for row in result]
