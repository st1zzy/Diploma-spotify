"""add analytics and search performance indexes

Revision ID: 005_analytics_idx
Revises: 004_spotify
Create Date: 2026-03-16
"""
from typing import Sequence, Union

from alembic import op


revision: str = "005_analytics_idx"
down_revision: Union[str, None] = "004_spotify"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")

    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_ulh_user_listened_at "
        "ON user_listening_history (user_id, listened_at DESC)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_ulh_track_listened_at "
        "ON user_listening_history (track_id, listened_at DESC)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_ulh_listened_at "
        "ON user_listening_history (listened_at DESC)"
    )

    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_user_likes_track_id "
        "ON user_likes (track_id)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_user_likes_user_created_at "
        "ON user_likes (user_id, created_at DESC)"
    )

    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_tracks_play_count_desc "
        "ON tracks (play_count DESC)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_tracks_like_count_desc "
        "ON tracks (like_count DESC)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_tracks_artist_created "
        "ON tracks (artist_id, created_at DESC)"
    )

    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_tracks_title_trgm "
        "ON tracks USING gin (title gin_trgm_ops)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_artists_name_trgm "
        "ON artists USING gin (name gin_trgm_ops)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_albums_title_trgm "
        "ON albums USING gin (title gin_trgm_ops)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_albums_title_trgm")
    op.execute("DROP INDEX IF EXISTS ix_artists_name_trgm")
    op.execute("DROP INDEX IF EXISTS ix_tracks_title_trgm")

    op.execute("DROP INDEX IF EXISTS ix_tracks_artist_created")
    op.execute("DROP INDEX IF EXISTS ix_tracks_like_count_desc")
    op.execute("DROP INDEX IF EXISTS ix_tracks_play_count_desc")

    op.execute("DROP INDEX IF EXISTS ix_user_likes_user_created_at")
    op.execute("DROP INDEX IF EXISTS ix_user_likes_track_id")

    op.execute("DROP INDEX IF EXISTS ix_ulh_listened_at")
    op.execute("DROP INDEX IF EXISTS ix_ulh_track_listened_at")
    op.execute("DROP INDEX IF EXISTS ix_ulh_user_listened_at")
