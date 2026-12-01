import uuid
from datetime import datetime, timezone

from sqlalchemy import String, DateTime, Text, ForeignKey, Float, Index, Boolean, Integer
from sqlalchemy.dialects.postgresql import UUID, JSONB, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import Column

from app.db.database import Base


class Lyrics(Base):
    __tablename__ = "lyrics"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    track_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tracks.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    text: Mapped[str] = mapped_column(Text, nullable=False)
    synced_lyrics: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_synced: Mapped[bool] = mapped_column(Boolean, default=False)
    language: Mapped[str | None] = mapped_column(String(10), nullable=True)
    # Added to playback position when matching LRC lines (lyrics ahead of audio → positive).
    sync_offset_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Full-text search vector
    text_search_vector = Column(TSVECTOR)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    # Relationships
    track = relationship("Track", back_populates="lyrics")
    analysis = relationship("LyricsAnalysis", back_populates="lyrics", uselist=False, lazy="selectin")

    __table_args__ = (
        Index("ix_lyrics_text_search", "text_search_vector", postgresql_using="gin"),
    )

    def __repr__(self):
        return f"<Lyrics for track {self.track_id}>"


class LyricsAnalysis(Base):
    __tablename__ = "lyrics_analysis"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    lyrics_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("lyrics.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    sentiment_score: Mapped[float | None] = mapped_column(Float, nullable=True)  # -1.0 to 1.0
    sentiment_label: Mapped[str | None] = mapped_column(String(50), nullable=True)  # positive/negative/neutral
    topics: Mapped[dict | None] = mapped_column(JSONB, nullable=True)  # [{"topic": "love", "score": 0.85}]
    keywords: Mapped[dict | None] = mapped_column(JSONB, nullable=True)  # [{"word": "heart", "score": 0.9}]
    emotions: Mapped[dict | None] = mapped_column(JSONB, nullable=True)  # {"joy": 0.7, "sadness": 0.2, ...}
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    # Relationships
    lyrics = relationship("Lyrics", back_populates="analysis")

    def __repr__(self):
        return f"<LyricsAnalysis {self.sentiment_label}>"
