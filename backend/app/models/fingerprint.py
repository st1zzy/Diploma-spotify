import uuid
from datetime import datetime, timezone

from sqlalchemy import Text, DateTime, ForeignKey, Integer, BigInteger, Float, Index
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


class AudioFingerprint(Base):
    """Legacy Chromaprint-based fingerprint (one JSON blob per track)."""
    __tablename__ = "audio_fingerprints"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    track_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tracks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    fingerprint_hash: Mapped[str] = mapped_column(Text, nullable=False)
    offset: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duration: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    track = relationship("Track", back_populates="fingerprints")

    __table_args__ = ()

    def __repr__(self):
        return f"<AudioFingerprint {self.track_id}>"


class SpectralHash(Base):
    """
    Shazam-style spectral peak hash.
    Each track produces ~14 000 rows per minute of audio.  Hash lookup + time-coherence check
    gives robust recognition even from noisy phone-mic recordings.
    """
    __tablename__ = "spectral_hashes"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    hash_value: Mapped[int] = mapped_column(BigInteger, nullable=False)
    track_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tracks.id", ondelete="CASCADE"), nullable=False,
    )
    time_offset: Mapped[float] = mapped_column(Float, nullable=False)

    track = relationship("Track")

    __table_args__ = (
        Index("ix_spectral_hash_value", "hash_value"),
        Index("ix_spectral_track_id", "track_id"),
    )
