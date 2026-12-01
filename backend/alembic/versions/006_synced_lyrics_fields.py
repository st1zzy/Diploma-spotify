"""add synced lyrics columns

Revision ID: 006_synced_lyrics
Revises: 005_analytics_idx
Create Date: 2026-03-17
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "006_synced_lyrics"
down_revision: Union[str, None] = "005_analytics_idx"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("lyrics", sa.Column("synced_lyrics", sa.Text(), nullable=True))
    op.add_column(
        "lyrics",
        sa.Column("is_synced", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )


def downgrade() -> None:
    op.drop_column("lyrics", "is_synced")
    op.drop_column("lyrics", "synced_lyrics")
