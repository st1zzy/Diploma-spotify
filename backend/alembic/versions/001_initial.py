"""Initial migration - all tables

Revision ID: 001_initial
Revises: 
Create Date: 2026-02-22

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = '001_initial'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Users
    op.create_table(
        'users',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('email', sa.String(255), unique=True, nullable=False, index=True),
        sa.Column('username', sa.String(100), unique=True, nullable=False, index=True),
        sa.Column('password_hash', sa.String(255), nullable=False),
        sa.Column('avatar_url', sa.String(500), nullable=True),
        sa.Column('is_active', sa.Boolean(), default=True),
        sa.Column('is_admin', sa.Boolean(), default=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    )

    # Artists
    op.create_table(
        'artists',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('name', sa.String(255), nullable=False, index=True),
        sa.Column('bio', sa.Text(), nullable=True),
        sa.Column('image_url', sa.String(500), nullable=True),
        sa.Column('genre', sa.String(100), nullable=True),
        sa.Column('monthly_listeners', sa.Integer(), default=0),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    )

    # Albums
    op.create_table(
        'albums',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('title', sa.String(255), nullable=False, index=True),
        sa.Column('artist_id', postgresql.UUID(as_uuid=True),
                   sa.ForeignKey('artists.id', ondelete='CASCADE'), nullable=False),
        sa.Column('cover_url', sa.String(500), nullable=True),
        sa.Column('release_date', sa.Date(), nullable=True),
        sa.Column('genre', sa.String(100), nullable=True),
        sa.Column('total_tracks', sa.Integer(), default=0),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    )

    # Tracks
    op.create_table(
        'tracks',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('title', sa.String(255), nullable=False, index=True),
        sa.Column('artist_id', postgresql.UUID(as_uuid=True),
                   sa.ForeignKey('artists.id', ondelete='CASCADE'), nullable=False),
        sa.Column('album_id', postgresql.UUID(as_uuid=True),
                   sa.ForeignKey('albums.id', ondelete='SET NULL'), nullable=True),
        sa.Column('duration', sa.Float(), nullable=False, default=0.0),
        sa.Column('audio_url', sa.String(500), nullable=True),
        sa.Column('audio_key', sa.String(500), nullable=True),
        sa.Column('cover_url', sa.String(500), nullable=True),
        sa.Column('genre', sa.String(100), nullable=True, index=True),
        sa.Column('bpm', sa.Float(), nullable=True),
        sa.Column('play_count', sa.Integer(), default=0),
        sa.Column('like_count', sa.Integer(), default=0),
        sa.Column('feature_vector', postgresql.JSONB(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    )

    # Lyrics
    op.create_table(
        'lyrics',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('track_id', postgresql.UUID(as_uuid=True),
                   sa.ForeignKey('tracks.id', ondelete='CASCADE'), unique=True, nullable=False),
        sa.Column('text', sa.Text(), nullable=False),
        sa.Column('language', sa.String(10), nullable=True),
        sa.Column('text_search_vector', postgresql.TSVECTOR()),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index('ix_lyrics_text_search', 'lyrics', ['text_search_vector'],
                     postgresql_using='gin')

    # Lyrics Analysis
    op.create_table(
        'lyrics_analysis',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('lyrics_id', postgresql.UUID(as_uuid=True),
                   sa.ForeignKey('lyrics.id', ondelete='CASCADE'), unique=True, nullable=False),
        sa.Column('sentiment_score', sa.Float(), nullable=True),
        sa.Column('sentiment_label', sa.String(50), nullable=True),
        sa.Column('topics', postgresql.JSONB(), nullable=True),
        sa.Column('keywords', postgresql.JSONB(), nullable=True),
        sa.Column('emotions', postgresql.JSONB(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    )

    # Playlists
    op.create_table(
        'playlists',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('user_id', postgresql.UUID(as_uuid=True),
                   sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('title', sa.String(255), nullable=False),
        sa.Column('description', sa.String(1000), nullable=True),
        sa.Column('cover_url', sa.String(500), nullable=True),
        sa.Column('is_public', sa.Boolean(), default=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    )

    # Playlist Tracks
    op.create_table(
        'playlist_tracks',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('playlist_id', postgresql.UUID(as_uuid=True),
                   sa.ForeignKey('playlists.id', ondelete='CASCADE'), nullable=False),
        sa.Column('track_id', postgresql.UUID(as_uuid=True),
                   sa.ForeignKey('tracks.id', ondelete='CASCADE'), nullable=False),
        sa.Column('position', sa.Integer(), nullable=False, default=0),
        sa.Column('added_at', sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint('playlist_id', 'track_id', name='uq_playlist_track'),
    )

    # User Listening History
    op.create_table(
        'user_listening_history',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('user_id', postgresql.UUID(as_uuid=True),
                   sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('track_id', postgresql.UUID(as_uuid=True),
                   sa.ForeignKey('tracks.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('listened_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('duration_listened', sa.Float(), default=0.0),
        sa.Column('listen_count', sa.Integer(), default=1),
    )

    # User Likes
    op.create_table(
        'user_likes',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('user_id', postgresql.UUID(as_uuid=True),
                   sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('track_id', postgresql.UUID(as_uuid=True),
                   sa.ForeignKey('tracks.id', ondelete='CASCADE'), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint('user_id', 'track_id', name='uq_user_like_track'),
    )

    # Audio Fingerprints
    op.create_table(
        'audio_fingerprints',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('track_id', postgresql.UUID(as_uuid=True),
                   sa.ForeignKey('tracks.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('fingerprint_hash', sa.String(255), nullable=False, index=True),
        sa.Column('offset', sa.Integer(), nullable=False, default=0),
        sa.Column('duration', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index('ix_fingerprint_hash_offset', 'audio_fingerprints',
                     ['fingerprint_hash', 'offset'])

    # Create trigger for auto-updating tsvector on lyrics
    op.execute("""
        CREATE OR REPLACE FUNCTION lyrics_search_vector_update() RETURNS trigger AS $$
        BEGIN
            NEW.text_search_vector :=
                setweight(to_tsvector('english', COALESCE(NEW.text, '')), 'A') ||
                setweight(to_tsvector('russian', COALESCE(NEW.text, '')), 'B');
            RETURN NEW;
        END
        $$ LANGUAGE plpgsql;

        CREATE TRIGGER lyrics_search_vector_trigger
        BEFORE INSERT OR UPDATE OF text ON lyrics
        FOR EACH ROW EXECUTE FUNCTION lyrics_search_vector_update();
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS lyrics_search_vector_trigger ON lyrics")
    op.execute("DROP FUNCTION IF EXISTS lyrics_search_vector_update()")

    op.drop_table('audio_fingerprints')
    op.drop_table('user_likes')
    op.drop_table('user_listening_history')
    op.drop_table('playlist_tracks')
    op.drop_table('playlists')
    op.drop_table('lyrics_analysis')
    op.drop_index('ix_lyrics_text_search', 'lyrics')
    op.drop_table('lyrics')
    op.drop_table('tracks')
    op.drop_table('albums')
    op.drop_table('artists')
    op.drop_table('users')
