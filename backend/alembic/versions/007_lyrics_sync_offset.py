"""lyrics sync_offset_ms for LRC vs audio alignment

Revision ID: 007_lyrics_sync_offset
Revises: 006_synced_lyrics
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "007_lyrics_sync_offset"
down_revision: Union[str, None] = "006_synced_lyrics"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "lyrics",
        sa.Column("sync_offset_ms", sa.Integer(), nullable=False, server_default="0"),
    )
    op.execute(
        """
        UPDATE lyrics AS l
        SET sync_offset_ms = 1400
        FROM tracks AS t
        JOIN artists AS a ON t.artist_id = a.id
        WHERE l.track_id = t.id
          AND lower(t.title) = 'levitating'
          AND (lower(a.name) LIKE '%dua lipa%' OR lower(a.name) LIKE '%dualipa%');
        """
    )


def downgrade() -> None:
    op.drop_column("lyrics", "sync_offset_ms")
