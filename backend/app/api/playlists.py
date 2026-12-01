import uuid

from fastapi import APIRouter, Depends, HTTPException, status, Query, UploadFile, File
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.database import get_db
from app.models.playlist import Playlist, PlaylistTrack
from app.models.track import Track
from app.models.user import User
from app.services.s3_service import S3Service
from app.schemas.music import (
    PlaylistCreate, PlaylistUpdate, PlaylistResponse,
    PlaylistAddTrack,
)
from app.core.dependencies import get_current_user

router = APIRouter(prefix="/playlists", tags=["Playlists"])


@router.get("/featured", response_model=list[PlaylistResponse])
async def list_featured_playlists(
    db: AsyncSession = Depends(get_db),
):
    """Public curated/editorial playlists — no auth required."""
    result = await db.execute(
        select(Playlist)
        .options(
            selectinload(Playlist.tracks)
            .selectinload(PlaylistTrack.track)
            .selectinload(Track.artist)
        )
        .where(Playlist.is_public.is_(True), Playlist.description.contains("[featured]"))
        .order_by(Playlist.created_at)
    )
    playlists = result.scalars().all()
    for playlist in playlists:
        for item in playlist.tracks:
            if item.track and item.track.artist:
                item.track.artist_name = item.track.artist.name
    return playlists


@router.get("", response_model=list[PlaylistResponse])
async def list_my_playlists(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Playlist)
        .options(
            selectinload(Playlist.tracks)
            .selectinload(PlaylistTrack.track)
            .selectinload(Track.artist)
        )
        .where(Playlist.user_id == current_user.id)
        .order_by(Playlist.updated_at.desc())
    )
    playlists = result.scalars().all()
    for playlist in playlists:
        for item in playlist.tracks:
            if item.track and item.track.artist:
                item.track.artist_name = item.track.artist.name
    return playlists


@router.post("", response_model=PlaylistResponse, status_code=status.HTTP_201_CREATED)
async def create_playlist(
    data: PlaylistCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    playlist = Playlist(
        user_id=current_user.id,
        **data.model_dump(),
    )
    db.add(playlist)
    await db.flush()
    await db.refresh(playlist, attribute_names=["tracks"])
    return playlist


@router.get("/{playlist_id}", response_model=PlaylistResponse)
async def get_playlist(
    playlist_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Playlist)
        .options(
            selectinload(Playlist.tracks)
            .selectinload(PlaylistTrack.track)
            .selectinload(Track.artist)
        )
        .where(Playlist.id == playlist_id)
    )
    playlist = result.scalar_one_or_none()
    if not playlist:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Playlist not found")

    # Check access
    if not playlist.is_public and playlist.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

    for item in playlist.tracks:
        if item.track and item.track.artist:
            item.track.artist_name = item.track.artist.name
    return playlist


@router.put("/{playlist_id}", response_model=PlaylistResponse)
async def update_playlist(
    playlist_id: uuid.UUID,
    data: PlaylistUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Playlist).where(Playlist.id == playlist_id, Playlist.user_id == current_user.id)
    )
    playlist = result.scalar_one_or_none()
    if not playlist:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Playlist not found")

    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(playlist, field, value)

    await db.flush()
    await db.refresh(playlist, attribute_names=["tracks"])
    return playlist


@router.post("/{playlist_id}/upload-cover", response_model=PlaylistResponse)
async def upload_playlist_cover(
    playlist_id: uuid.UUID,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Playlist).where(Playlist.id == playlist_id, Playlist.user_id == current_user.id)
    )
    playlist = result.scalar_one_or_none()
    if not playlist:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Playlist not found")

    if not file.content_type or not file.content_type.startswith("image/"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File must be an image",
        )

    s3 = S3Service()
    key = f"playlists/{playlist_id}/cover.jpg"
    content = await file.read()
    await s3.upload_file(key, content, file.content_type)
    playlist.cover_url = f"/playlists/{playlist_id}/cover"
    await db.flush()
    await db.refresh(playlist, attribute_names=["tracks"])
    return playlist


@router.delete("/{playlist_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_playlist(
    playlist_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Playlist).where(Playlist.id == playlist_id, Playlist.user_id == current_user.id)
    )
    playlist = result.scalar_one_or_none()
    if not playlist:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Playlist not found")

    await db.delete(playlist)
    await db.flush()


@router.post("/{playlist_id}/tracks", status_code=status.HTTP_201_CREATED)
async def add_track_to_playlist(
    playlist_id: uuid.UUID,
    data: PlaylistAddTrack,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    # Verify playlist ownership
    result = await db.execute(
        select(Playlist).where(Playlist.id == playlist_id, Playlist.user_id == current_user.id)
    )
    playlist = result.scalar_one_or_none()
    if not playlist:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Playlist not found")

    # Verify track exists
    track_result = await db.execute(select(Track).where(Track.id == data.track_id))
    if not track_result.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Track not found")

    # Check if track already in playlist
    existing = await db.execute(
        select(PlaylistTrack).where(
            PlaylistTrack.playlist_id == playlist_id,
            PlaylistTrack.track_id == data.track_id,
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Track already in playlist")

    # Get next position
    if data.position is not None:
        position = data.position
    else:
        max_pos_result = await db.execute(
            select(PlaylistTrack.position)
            .where(PlaylistTrack.playlist_id == playlist_id)
            .order_by(PlaylistTrack.position.desc())
            .limit(1)
        )
        max_pos = max_pos_result.scalar_one_or_none()
        position = (max_pos or 0) + 1

    pt = PlaylistTrack(
        playlist_id=playlist_id,
        track_id=data.track_id,
        position=position,
    )
    db.add(pt)
    await db.flush()
    return {"detail": "Track added to playlist"}


@router.delete("/{playlist_id}/tracks/{track_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_track_from_playlist(
    playlist_id: uuid.UUID,
    track_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Playlist).where(Playlist.id == playlist_id, Playlist.user_id == current_user.id)
    )
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Playlist not found")

    pt_result = await db.execute(
        select(PlaylistTrack).where(
            PlaylistTrack.playlist_id == playlist_id,
            PlaylistTrack.track_id == track_id,
        )
    )
    pt = pt_result.scalar_one_or_none()
    if not pt:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Track not in playlist")

    await db.delete(pt)
    await db.flush()


@router.get("/{playlist_id}/cover")
async def get_playlist_cover(
    playlist_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Playlist).where(Playlist.id == playlist_id))
    playlist = result.scalar_one_or_none()
    if not playlist:
        raise HTTPException(status_code=404, detail="Playlist not found")

    s3 = S3Service()
    key = f"playlists/{playlist_id}/cover.jpg"
    try:
        s3_response = s3.get_file(key)
        data = s3_response["Body"].read()
        return Response(
            content=data,
            media_type="image/jpeg",
            headers={"Cache-Control": "public, max-age=86400"},
        )
    except Exception:
        raise HTTPException(status_code=404, detail="Cover not found")
