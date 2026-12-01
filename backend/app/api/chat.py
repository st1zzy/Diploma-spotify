import logging
from textwrap import dedent

import httpx
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.dependencies import get_current_user_optional
from app.db.database import get_db
from app.ml.recommender import get_similar_tracks
from app.models.album import Album
from app.models.artist import Artist
from app.models.lyrics import Lyrics
from app.models.track import Track
from app.models.user import User
from app.schemas.music import ChatMessageRequest, ChatMessageResponse
from app.services.openrouter_service import get_openrouter_service

router = APIRouter(prefix="/chat", tags=["AI Chat"])
logger = logging.getLogger(__name__)


async def _build_catalog_context(db: AsyncSession) -> str:
    tracks_result = await db.execute(
        select(Track)
        .options(selectinload(Track.artist), selectinload(Track.album))
        .order_by(Track.play_count.desc(), Track.created_at.desc())
        .limit(30)
    )
    tracks = tracks_result.scalars().all()

    artists_result = await db.execute(
        select(Artist).order_by(Artist.monthly_listeners.desc(), Artist.created_at.desc()).limit(20)
    )
    artists = artists_result.scalars().all()

    albums_result = await db.execute(
        select(Album).options(selectinload(Album.artist)).order_by(Album.created_at.desc()).limit(20)
    )
    albums = albums_result.scalars().all()

    lyrics_result = await db.execute(
        select(Lyrics.text, Track.title, Artist.name)
        .join(Track, Track.id == Lyrics.track_id)
        .join(Artist, Artist.id == Track.artist_id)
        .limit(20)
    )
    lyrics_rows = lyrics_result.all()

    lines: list[str] = []
    lines.append("Top tracks in catalog:")
    for t in tracks:
        artist_name = t.artist.name if t.artist else "Unknown"
        album_title = t.album.title if t.album else "Unknown album"
        lines.append(
            f"- {t.title} — {artist_name}; album={album_title}; genre={t.genre or 'unknown'}; "
            f"play_count={t.play_count}; bpm={t.bpm or 'unknown'}"
        )

    lines.append("\nArtists:")
    for a in artists:
        lines.append(
            f"- {a.name}; genre={a.genre or 'unknown'}; monthly_listeners={a.monthly_listeners}"
        )

    lines.append("\nAlbums:")
    for a in albums:
        artist_name = a.artist.name if a.artist else "Unknown"
        lines.append(
            f"- {a.title} — {artist_name}; release_date={a.release_date or 'unknown'}; genre={a.genre or 'unknown'}"
        )

    lines.append("\nLyrics samples:")
    for text, track_title, artist_name in lyrics_rows:
        excerpt = (text or "").replace("\n", " ").strip()[:220]
        if excerpt:
            lines.append(f"- {track_title} — {artist_name}: {excerpt}")

    return "\n".join(lines)


async def _similar_tracks_hint(db: AsyncSession, user_message: str) -> str:
    if "похож" not in user_message.lower():
        return ""

    lookup = await db.execute(
        select(Track.id, Track.title, Artist.name)
        .join(Artist, Artist.id == Track.artist_id)
        .limit(100)
    )
    rows = lookup.all()
    lowered = user_message.lower()
    matched_track_id = None
    for track_id, title, artist_name in rows:
        if title and title.lower() in lowered:
            matched_track_id = track_id
            break
        if artist_name and artist_name.lower() in lowered:
            matched_track_id = track_id

    if not matched_track_id:
        return ""

    similar = await get_similar_tracks(matched_track_id, db=db, limit=5)
    if not similar:
        return ""

    track_ids = [tid for tid, _ in similar]
    similar_tracks_result = await db.execute(
        select(Track).options(selectinload(Track.artist)).where(Track.id.in_(track_ids))
    )
    track_map = {t.id: t for t in similar_tracks_result.scalars().all()}

    lines = ["\nSimilar tracks from recommendation engine:"]
    for track_id, score in similar:
        t = track_map.get(track_id)
        if t is None:
            continue
        artist_name = t.artist.name if t.artist else "Unknown"
        lines.append(f"- {t.title} — {artist_name} (score={score:.3f})")
    return "\n".join(lines)


@router.post("", response_model=ChatMessageResponse)
async def chat_with_assistant(
    data: ChatMessageRequest,
    current_user: User | None = Depends(get_current_user_optional),
    db: AsyncSession = Depends(get_db),
):
    try:
        logger.info("Chat request from %s: %.80s…", current_user.username if current_user else "guest", data.message)
        catalog_context = await _build_catalog_context(db)
        similar_hint = await _similar_tracks_hint(db, data.message)
        user_name = current_user.username if current_user else "guest"

        system_prompt = dedent(
            """
            You are a music assistant inside a music app.
            Answer in Russian in a concise and helpful way.
            You can help with:
            - album release info
            - song meaning and lyrics interpretation
            - simple guitar-playing guidance (beginner-friendly)
            - short artist biography
            - similar songs from catalog context
            If exact data is missing, say it clearly and provide best effort.
            Keep answers practical and structured.
            """
        ).strip()

        prompt = dedent(
            f"""
            User: {user_name}
            User question:
            {data.message}

            Internal catalog context:
            {catalog_context}
            {similar_hint}
            """
        ).strip()

        answer = await get_openrouter_service().chat(system_prompt=system_prompt, user_prompt=prompt)
        logger.info("Chat response OK, %d chars", len(answer))
        return ChatMessageResponse(answer=answer)
    except ValueError as exc:
        logger.warning("Chat config error: %s", exc)
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except httpx.HTTPStatusError as exc:
        logger.error("OpenRouter HTTP %s: %s", exc.response.status_code, exc.response.text[:200])
        raise HTTPException(status_code=502, detail="AI provider error") from exc
    except httpx.TimeoutException as exc:
        logger.error("OpenRouter timeout: %s", exc)
        raise HTTPException(status_code=504, detail="AI provider timeout") from exc
    except Exception as exc:
        logger.exception("Chat assistant failed: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to generate chat response") from exc
