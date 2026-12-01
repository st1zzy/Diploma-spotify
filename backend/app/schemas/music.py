import uuid
from datetime import datetime, date
from pydantic import BaseModel, Field


# --- Artist ---
class ArtistCreate(BaseModel):
    name: str = Field(..., max_length=255)
    bio: str | None = None
    image_url: str | None = None
    genre: str | None = None


class ArtistUpdate(BaseModel):
    name: str | None = Field(None, max_length=255)
    bio: str | None = None
    image_url: str | None = None
    genre: str | None = None


class ArtistResponse(BaseModel):
    id: uuid.UUID
    name: str
    bio: str | None = None
    image_url: str | None = None
    genre: str | None = None
    monthly_listeners: int = 0
    created_at: datetime

    class Config:
        from_attributes = True


class ArtistDetail(ArtistResponse):
    albums: list["AlbumResponse"] = []
    tracks: list["TrackResponse"] = []


# --- Album ---
class AlbumCreate(BaseModel):
    title: str = Field(..., max_length=255)
    artist_id: uuid.UUID
    cover_url: str | None = None
    release_date: date | None = None
    genre: str | None = None


class AlbumUpdate(BaseModel):
    title: str | None = Field(None, max_length=255)
    artist_id: uuid.UUID | None = None
    cover_url: str | None = None
    release_date: date | None = None
    genre: str | None = None


class AlbumResponse(BaseModel):
    id: uuid.UUID
    title: str
    artist_id: uuid.UUID
    cover_url: str | None = None
    release_date: date | None = None
    genre: str | None = None
    total_tracks: int = 0
    created_at: datetime

    class Config:
        from_attributes = True


class AlbumDetail(AlbumResponse):
    artist: ArtistResponse | None = None
    tracks: list["TrackResponse"] = []


# --- Track ---
class TrackCreate(BaseModel):
    title: str = Field(..., max_length=255)
    artist_id: uuid.UUID
    album_id: uuid.UUID | None = None
    genre: str | None = None
    duration: float = 0.0
    bpm: float | None = None


class TrackUpdate(BaseModel):
    title: str | None = Field(None, max_length=255)
    artist_id: uuid.UUID | None = None
    album_id: uuid.UUID | None = None
    genre: str | None = None
    duration: float | None = None
    bpm: float | None = None
    cover_url: str | None = None


class TrackResponse(BaseModel):
    id: uuid.UUID
    title: str
    artist_id: uuid.UUID
    album_id: uuid.UUID | None = None
    duration: float
    audio_url: str | None = None
    cover_url: str | None = None
    genre: str | None = None
    bpm: float | None = None
    play_count: int = 0
    like_count: int = 0
    popularity: int = 0
    artist_name: str | None = None
    created_at: datetime

    class Config:
        from_attributes = True


class TrackDetail(TrackResponse):
    artist: ArtistResponse | None = None
    album: AlbumResponse | None = None
    lyrics: "LyricsResponse | None" = None


# --- Lyrics ---
class LyricsCreate(BaseModel):
    text: str
    language: str | None = None


class LyricsUpdate(BaseModel):
    text: str | None = None
    language: str | None = None
    synced_lyrics: str | None = None
    sync_offset_ms: int | None = None


class LyricsResponse(BaseModel):
    id: uuid.UUID
    track_id: uuid.UUID
    text: str
    synced_lyrics: str | None = None
    is_synced: bool = False
    language: str | None = None
    sync_offset_ms: int = 0
    created_at: datetime

    class Config:
        from_attributes = True


class LyricsAnalysisResponse(BaseModel):
    id: uuid.UUID
    lyrics_id: uuid.UUID
    sentiment_score: float | None = None
    sentiment_label: str | None = None
    topics: list[dict] | None = None
    keywords: list[dict] | None = None
    emotions: dict | None = None
    created_at: datetime

    class Config:
        from_attributes = True


# --- Playlist ---
class PlaylistCreate(BaseModel):
    title: str = Field(..., max_length=255)
    description: str | None = None
    is_public: bool = True


class PlaylistUpdate(BaseModel):
    title: str | None = None
    description: str | None = None
    is_public: bool | None = None


class PlaylistAddTrack(BaseModel):
    track_id: uuid.UUID
    position: int | None = None


class PlaylistTrackResponse(BaseModel):
    id: uuid.UUID
    track_id: uuid.UUID
    position: int
    added_at: datetime
    track: TrackResponse | None = None

    class Config:
        from_attributes = True


class PlaylistResponse(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    title: str
    description: str | None = None
    cover_url: str | None = None
    is_public: bool
    created_at: datetime
    tracks: list[PlaylistTrackResponse] = []

    class Config:
        from_attributes = True


# --- Search ---
class SearchQuery(BaseModel):
    q: str = Field(..., min_length=1, max_length=500)
    type: str | None = None  # track, artist, album, lyrics


class SearchResult(BaseModel):
    tracks: list[TrackResponse] = []
    artists: list[ArtistResponse] = []
    albums: list[AlbumResponse] = []
    lyrics_matches: list[TrackResponse] = []


# --- Recommendations ---
class RecommendationResponse(BaseModel):
    tracks: list[TrackResponse]
    strategy: str  # "content_based", "collaborative", "hybrid"


# --- Recognition ---
class RecognitionCandidate(BaseModel):
    track_id: str
    title: str | None = None
    artist: str | None = None
    score: float = 0.0


class RecognitionResult(BaseModel):
    track: TrackResponse | None = None
    confidence: float = 0.0
    matched: bool = False
    debug_top5: list[RecognitionCandidate] = []


# --- Listening ---
class ListeningEvent(BaseModel):
    track_id: uuid.UUID
    duration_listened: float = 0.0


class ListeningHistoryResponse(BaseModel):
    id: uuid.UUID
    track_id: uuid.UUID
    listened_at: datetime
    duration_listened: float
    track: TrackResponse | None = None

    class Config:
        from_attributes = True


# --- Pagination ---
class PaginatedResponse(BaseModel):
    items: list
    total: int
    page: int
    size: int


# --- AI Chat ---
class ChatMessageRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)


class ChatMessageResponse(BaseModel):
    answer: str


# Resolve forward refs
ArtistDetail.model_rebuild()
AlbumDetail.model_rebuild()
TrackDetail.model_rebuild()
