import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.database import get_db
from app.models.lyrics import Lyrics, LyricsAnalysis
from app.models.track import Track
from app.models.user import User
from app.schemas.music import LyricsCreate, LyricsUpdate, LyricsResponse, LyricsAnalysisResponse
from app.core.dependencies import get_current_user

router = APIRouter(tags=["Lyrics"])


@router.get("/tracks/{track_id}/lyrics", response_model=LyricsResponse)
async def get_lyrics(
    track_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Lyrics).where(Lyrics.track_id == track_id)
    )
    lyrics = result.scalar_one_or_none()
    if not lyrics:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Lyrics not found for this track",
        )
    return lyrics


@router.post("/tracks/{track_id}/lyrics", response_model=LyricsResponse, status_code=status.HTTP_201_CREATED)
async def add_lyrics(
    track_id: uuid.UUID,
    data: LyricsCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    # Check track exists
    result = await db.execute(select(Track).where(Track.id == track_id))
    track = result.scalar_one_or_none()
    if not track:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Track not found")

    # Check if lyrics already exist
    existing = await db.execute(select(Lyrics).where(Lyrics.track_id == track_id))
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Lyrics already exist for this track. Use PUT to update.",
        )

    lyrics = Lyrics(
        track_id=track_id,
        text=data.text,
        language=data.language,
    )
    db.add(lyrics)
    await db.flush()

    # Trigger NLP analysis in background
    from app.celery_app import analyze_lyrics_task
    analyze_lyrics_task.delay(str(lyrics.id))

    return lyrics


@router.put("/tracks/{track_id}/lyrics", response_model=LyricsResponse)
async def update_lyrics(
    track_id: uuid.UUID,
    data: LyricsUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Lyrics).where(Lyrics.track_id == track_id))
    lyrics = result.scalar_one_or_none()
    if not lyrics:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lyrics not found")

    if data.text is not None:
        lyrics.text = data.text
    if data.language is not None:
        lyrics.language = data.language
    if data.synced_lyrics is not None:
        lyrics.synced_lyrics = data.synced_lyrics
        lyrics.is_synced = bool(data.synced_lyrics and data.synced_lyrics.strip())
    if data.sync_offset_ms is not None:
        lyrics.sync_offset_ms = data.sync_offset_ms
    await db.flush()

    # Re-trigger NLP analysis
    from app.celery_app import analyze_lyrics_task
    analyze_lyrics_task.delay(str(lyrics.id))

    return lyrics


@router.get("/tracks/{track_id}/lyrics/analysis", response_model=LyricsAnalysisResponse)
async def get_lyrics_analysis(
    track_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(LyricsAnalysis)
        .join(Lyrics, Lyrics.id == LyricsAnalysis.lyrics_id)
        .where(Lyrics.track_id == track_id)
    )
    analysis = result.scalar_one_or_none()
    if not analysis:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Analysis not found. It may still be processing.",
        )
    return analysis


@router.post("/tracks/{track_id}/lyrics/analyze", status_code=status.HTTP_202_ACCEPTED)
async def trigger_analysis(
    track_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Manually trigger lyrics analysis."""
    result = await db.execute(select(Lyrics).where(Lyrics.track_id == track_id))
    lyrics = result.scalar_one_or_none()
    if not lyrics:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lyrics not found")

    from app.celery_app import analyze_lyrics_task
    analyze_lyrics_task.delay(str(lyrics.id))

    return {"detail": "Analysis triggered", "lyrics_id": str(lyrics.id)}
