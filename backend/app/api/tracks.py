import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Query
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.database import get_db
from app.models.track import Track
from app.models.artist import Artist
from app.models.album import Album
from app.models.listening import UserLike
from app.models.user import User
from app.schemas.music import (
    TrackCreate, TrackResponse, TrackDetail,
    ArtistCreate, ArtistResponse, ArtistDetail,
    AlbumCreate, AlbumResponse, AlbumDetail,
    TrackUpdate, ArtistUpdate, AlbumUpdate,
)
from app.core.dependencies import get_current_user, get_current_user_optional
from app.services.s3_service import S3Service

router = APIRouter(tags=["Music Catalog"])


# ==================== ARTISTS ====================

@router.get("/artists", response_model=list[ArtistResponse])
async def list_artists(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    genre: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
):
    query = select(Artist)
    if genre:
        query = query.where(Artist.genre == genre)
    query = query.offset(skip).limit(limit).order_by(Artist.name)
    result = await db.execute(query)
    return result.scalars().all()


@router.post("/artists", response_model=ArtistResponse, status_code=status.HTTP_201_CREATED)
async def create_artist(
    data: ArtistCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    artist = Artist(**data.model_dump())
    db.add(artist)
    await db.flush()
    return artist


@router.get("/artists/{artist_id}", response_model=ArtistDetail)
async def get_artist(artist_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Artist)
        .options(selectinload(Artist.albums), selectinload(Artist.tracks))
        .where(Artist.id == artist_id)
    )
    artist = result.scalar_one_or_none()
    if not artist:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Artist not found")
    return artist


@router.put("/artists/{artist_id}", response_model=ArtistResponse)
async def update_artist(
    artist_id: uuid.UUID,
    data: ArtistUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Artist).where(Artist.id == artist_id))
    artist = result.scalar_one_or_none()
    if not artist:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Artist not found")

    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(artist, field, value)

    await db.flush()
    return artist


@router.delete("/artists/{artist_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_artist(
    artist_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Artist).where(Artist.id == artist_id))
    artist = result.scalar_one_or_none()
    if not artist:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Artist not found")

    await db.delete(artist)
    await db.flush()


# ==================== ALBUMS ====================

@router.get("/albums", response_model=list[AlbumResponse])
async def list_albums(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    artist_id: Optional[uuid.UUID] = None,
    db: AsyncSession = Depends(get_db),
):
    query = select(Album)
    if artist_id:
        query = query.where(Album.artist_id == artist_id)
    query = query.offset(skip).limit(limit).order_by(Album.release_date.desc())
    result = await db.execute(query)
    return result.scalars().all()


@router.post("/albums", response_model=AlbumResponse, status_code=status.HTTP_201_CREATED)
async def create_album(
    data: AlbumCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    # Verify artist exists
    result = await db.execute(select(Artist).where(Artist.id == data.artist_id))
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Artist not found")

    album = Album(**data.model_dump())
    db.add(album)
    await db.flush()
    return album


@router.get("/albums/{album_id}", response_model=AlbumDetail)
async def get_album(album_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Album)
        .options(selectinload(Album.artist), selectinload(Album.tracks))
        .where(Album.id == album_id)
    )
    album = result.scalar_one_or_none()
    if not album:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Album not found")
    return album


@router.put("/albums/{album_id}", response_model=AlbumResponse)
async def update_album(
    album_id: uuid.UUID,
    data: AlbumUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Album).where(Album.id == album_id))
    album = result.scalar_one_or_none()
    if not album:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Album not found")

    updates = data.model_dump(exclude_unset=True)
    if updates.get("artist_id"):
        artist_result = await db.execute(select(Artist).where(Artist.id == updates["artist_id"]))
        if not artist_result.scalar_one_or_none():
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Artist not found")

    for field, value in updates.items():
        setattr(album, field, value)

    await db.flush()
    return album


@router.delete("/albums/{album_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_album(
    album_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Album).where(Album.id == album_id))
    album = result.scalar_one_or_none()
    if not album:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Album not found")

    await db.delete(album)
    await db.flush()


# ==================== TRACKS ====================

@router.get("/tracks", response_model=list[TrackResponse])
async def list_tracks(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    genre: Optional[str] = None,
    artist_id: Optional[uuid.UUID] = None,
    album_id: Optional[uuid.UUID] = None,
    db: AsyncSession = Depends(get_db),
):
    query = select(Track).options(selectinload(Track.artist))
    if genre:
        query = query.where(Track.genre == genre)
    if artist_id:
        query = query.where(Track.artist_id == artist_id)
    if album_id:
        query = query.where(Track.album_id == album_id)
    query = query.offset(skip).limit(limit).order_by(Track.created_at.desc())
    result = await db.execute(query)
    tracks = result.scalars().all()
    # Attach artist_name for the response
    for track in tracks:
        track.artist_name = track.artist.name if track.artist else None
    return tracks


@router.get("/tracks/genres", response_model=list[str])
async def list_track_genres(db: AsyncSession = Depends(get_db)):
    """Distinct non-empty genres that exist on at least one track."""
    result = await db.execute(
        select(Track.genre)
        .where(Track.genre.isnot(None))
        .where(Track.genre != "")
        .distinct()
    )
    genres = sorted({row[0] for row in result.all() if row[0]})
    return genres


@router.get("/tracks/liked", response_model=list[TrackResponse])
async def get_liked_tracks(
    limit: int = Query(100, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Track)
        .join(UserLike, UserLike.track_id == Track.id)
        .options(selectinload(Track.artist))
        .where(UserLike.user_id == current_user.id)
        .order_by(UserLike.created_at.desc())
        .limit(limit)
    )
    tracks = result.scalars().all()
    for track in tracks:
        track.artist_name = track.artist.name if track.artist else None
    return tracks


@router.post("/tracks", response_model=TrackResponse, status_code=status.HTTP_201_CREATED)
async def create_track(
    data: TrackCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    # Verify artist exists
    result = await db.execute(select(Artist).where(Artist.id == data.artist_id))
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Artist not found")

    track = Track(**data.model_dump())
    db.add(track)
    await db.flush()
    return track


@router.get("/tracks/{track_id}", response_model=TrackDetail)
async def get_track(track_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Track)
        .options(
            selectinload(Track.artist),
            selectinload(Track.album),
            selectinload(Track.lyrics),
        )
        .where(Track.id == track_id)
    )
    track = result.scalar_one_or_none()
    if not track:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Track not found")
    track.artist_name = track.artist.name if track.artist else None
    return track


@router.put("/tracks/{track_id}", response_model=TrackResponse)
async def update_track(
    track_id: uuid.UUID,
    data: TrackUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Track).options(selectinload(Track.artist)).where(Track.id == track_id))
    track = result.scalar_one_or_none()
    if not track:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Track not found")

    updates = data.model_dump(exclude_unset=True)

    if updates.get("artist_id"):
        artist_result = await db.execute(select(Artist).where(Artist.id == updates["artist_id"]))
        if not artist_result.scalar_one_or_none():
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Artist not found")

    if "album_id" in updates and updates["album_id"] is not None:
        album_result = await db.execute(select(Album).where(Album.id == updates["album_id"]))
        if not album_result.scalar_one_or_none():
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Album not found")

    for field, value in updates.items():
        setattr(track, field, value)

    await db.flush()
    track.artist_name = track.artist.name if track.artist else None
    return track


@router.delete("/tracks/{track_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_track(
    track_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Track).where(Track.id == track_id))
    track = result.scalar_one_or_none()
    if not track:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Track not found")

    await db.delete(track)
    await db.flush()


@router.post("/tracks/{track_id}/upload-audio", response_model=TrackResponse)
async def upload_audio(
    track_id: uuid.UUID,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Track).where(Track.id == track_id))
    track = result.scalar_one_or_none()
    if not track:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Track not found")

    # Validate file type
    if not file.content_type or not file.content_type.startswith("audio/"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File must be an audio file",
        )

    s3 = S3Service()
    key = f"tracks/{track_id}/{file.filename}"

    content = await file.read()
    await s3.upload_file(key, content, file.content_type)

    track.audio_key = key
    track.audio_url = f"/tracks/{track_id}/stream"
    await db.flush()

    # Trigger background tasks: fingerprint generation
    from app.celery_app import generate_fingerprint_task
    generate_fingerprint_task.delay(str(track_id))

    return track


@router.post("/tracks/{track_id}/like", status_code=status.HTTP_201_CREATED)
async def like_track(
    track_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    # Check track exists
    result = await db.execute(select(Track).where(Track.id == track_id))
    track = result.scalar_one_or_none()
    if not track:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Track not found")

    # Check if already liked
    existing = await db.execute(
        select(UserLike).where(
            UserLike.user_id == current_user.id,
            UserLike.track_id == track_id,
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Already liked")

    like = UserLike(user_id=current_user.id, track_id=track_id)
    db.add(like)
    track.like_count += 1
    await db.flush()
    return {"detail": "Track liked"}


@router.delete("/tracks/{track_id}/like", status_code=status.HTTP_200_OK)
async def unlike_track(
    track_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(UserLike).where(
            UserLike.user_id == current_user.id,
            UserLike.track_id == track_id,
        )
    )
    like = result.scalar_one_or_none()
    if not like:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Like not found")

    await db.delete(like)

    track_result = await db.execute(select(Track).where(Track.id == track_id))
    track = track_result.scalar_one_or_none()
    if track and track.like_count > 0:
        track.like_count -= 1

    await db.flush()
    return {"detail": "Like removed"}
