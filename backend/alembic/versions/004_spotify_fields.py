"""add spotify fields and popularity

Revision ID: 004
Revises: 003
Create Date: 2026-03-10
"""
from alembic import op
import sqlalchemy as sa

revision = '004_spotify'
down_revision = '003_fp_index'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Track: add popularity and spotify_id
    op.add_column('tracks', sa.Column('popularity', sa.Integer(), nullable=True, server_default='0'))
    op.add_column('tracks', sa.Column('spotify_id', sa.String(100), nullable=True))
    op.create_unique_constraint('uq_tracks_spotify_id', 'tracks', ['spotify_id'])

    # Artist: add spotify_id
    op.add_column('artists', sa.Column('spotify_id', sa.String(100), nullable=True))
    op.create_unique_constraint('uq_artists_spotify_id', 'artists', ['spotify_id'])

    # Album: add spotify_id
    op.add_column('albums', sa.Column('spotify_id', sa.String(100), nullable=True))
    op.create_unique_constraint('uq_albums_spotify_id', 'albums', ['spotify_id'])


def downgrade() -> None:
    op.drop_constraint('uq_albums_spotify_id', 'albums', type_='unique')
    op.drop_column('albums', 'spotify_id')
    op.drop_constraint('uq_artists_spotify_id', 'artists', type_='unique')
    op.drop_column('artists', 'spotify_id')
    op.drop_constraint('uq_tracks_spotify_id', 'tracks', type_='unique')
    op.drop_column('tracks', 'spotify_id')
    op.drop_column('tracks', 'popularity')
