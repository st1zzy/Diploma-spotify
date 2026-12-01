import uuid

from fastapi import APIRouter, Depends, HTTPException, status, Request
from fastapi.responses import StreamingResponse, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.models.track import Track
from app.models.artist import Artist
from app.models.album import Album
from app.models.listening import UserListeningHistory
from app.models.user import User
from app.schemas.music import ListeningEvent, ListeningHistoryResponse
from app.core.dependencies import get_current_user, get_current_user_optional
from app.services.s3_service import S3Service

router = APIRouter(tags=["Streaming"])


@router.get("/tracks/{track_id}/stream")
async def stream_track(
    track_id: uuid.UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user_optional),
):
    """Stream audio file with Range request support (HTTP 206)."""
    result = await db.execute(select(Track).where(Track.id == track_id))
    track = result.scalar_one_or_none()

    if not track or not track.audio_key:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Track or audio file not found",
        )

    s3 = S3Service()

    # Get file size
    try:
        file_size = s3.get_file_size(track.audio_key)
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Audio file not found in storage",
        )

    # Parse Range header
    range_header = request.headers.get("range")

    if range_header:
        # Parse "bytes=start-end"
        range_spec = range_header.replace("bytes=", "")
        parts = range_spec.split("-")
        start = int(parts[0]) if parts[0] else 0
        end = int(parts[1]) if parts[1] else file_size - 1

        if start >= file_size:
            raise HTTPException(
                status_code=status.HTTP_416_REQUESTED_RANGE_NOT_SATISFIABLE,
                detail="Range not satisfiable",
            )

        end = min(end, file_size - 1)
        content_length = end - start + 1
        range_str = f"bytes={start}-{end}"

        try:
            s3_response = s3.get_file_stream(track.audio_key, range_str)
        except Exception:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Error streaming audio",
            )

        def iterfile():
            body = s3_response["Body"]
            while chunk := body.read(8192):
                yield chunk

        # Increment play count
        track.play_count += 1
        if current_user:
            db.add(UserListeningHistory(
                user_id=current_user.id,
                track_id=track_id,
                duration_listened=0.0,
            ))
        await db.flush()

        return StreamingResponse(
            iterfile(),
            status_code=206,
            media_type="audio/mpeg",
            headers={
                "Content-Range": f"bytes {start}-{end}/{file_size}",
                "Accept-Ranges": "bytes",
                "Content-Length": str(content_length),
            },
        )
    else:
        # Full file response
        try:
            s3_response = s3.get_file(track.audio_key)
        except Exception:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Error streaming audio",
            )

        def iterfile():
            body = s3_response["Body"]
            while chunk := body.read(8192):
                yield chunk

        track.play_count += 1
        if current_user:
            db.add(UserListeningHistory(
                user_id=current_user.id,
                track_id=track_id,
                duration_listened=0.0,
            ))
        await db.flush()

        return StreamingResponse(
            iterfile(),
            media_type="audio/mpeg",
            headers={
                "Accept-Ranges": "bytes",
                "Content-Length": str(file_size),
            },
        )


@router.post("/listening/event", status_code=status.HTTP_201_CREATED)
async def record_listening_event(
    data: ListeningEvent,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Record a listening event for analytics and recommendations."""
    # Check track exists
    result = await db.execute(select(Track).where(Track.id == data.track_id))
    track = result.scalar_one_or_none()
    if not track:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Track not found")

    event = UserListeningHistory(
        user_id=current_user.id,
        track_id=data.track_id,
        duration_listened=data.duration_listened,
    )
    db.add(event)
    await db.flush()
    return {"detail": "Listening event recorded"}


@router.get("/listening/history", response_model=list[ListeningHistoryResponse])
async def get_listening_history(
    limit: int = 50,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get user's listening history."""
    from sqlalchemy.orm import selectinload

    result = await db.execute(
        select(UserListeningHistory)
        .options(selectinload(UserListeningHistory.track))
        .where(UserListeningHistory.user_id == current_user.id)
        .order_by(UserListeningHistory.listened_at.desc())
        .limit(limit)
    )
    return result.scalars().all()


@router.get("/artists/{artist_id}/image")
async def get_artist_image(artist_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    """Serve artist photo from S3."""
    result = await db.execute(select(Artist).where(Artist.id == artist_id))
    artist = result.scalar_one_or_none()
    if not artist:
        raise HTTPException(status_code=404, detail="Artist not found")

    s3 = S3Service()
    key = f"artists/{artist_id}/photo.jpg"
    try:
        s3_response = s3.get_file(key)
        data = s3_response["Body"].read()
        return Response(content=data, media_type="image/jpeg",
                        headers={"Cache-Control": "public, max-age=86400"})
    except Exception:
        raise HTTPException(status_code=404, detail="Image not found")


@router.get("/albums/{album_id}/cover")
async def get_album_cover(album_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    """Serve album cover from S3."""
    result = await db.execute(select(Album).where(Album.id == album_id))
    album = result.scalar_one_or_none()
    if not album:
        raise HTTPException(status_code=404, detail="Album not found")

    s3 = S3Service()
    key = f"albums/{album_id}/cover.jpg"
    try:
        s3_response = s3.get_file(key)
        data = s3_response["Body"].read()
        return Response(content=data, media_type="image/jpeg",
                        headers={"Cache-Control": "public, max-age=86400"})
    except Exception:
        raise HTTPException(status_code=404, detail="Cover not found")
