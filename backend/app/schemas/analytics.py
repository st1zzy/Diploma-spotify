import uuid
from datetime import datetime, date

from pydantic import BaseModel


class TopTrackItem(BaseModel):
    track_id: uuid.UUID
    title: str
    artist_name: str
    plays: int
    unique_users: int
    avg_listen_ratio: float


class TopTracksResponse(BaseModel):
    window: str
    generated_at: datetime
    items: list[TopTrackItem]


class TopArtistItem(BaseModel):
    artist_id: uuid.UUID
    name: str
    plays: int
    unique_listeners: int
    tracks_in_top: int


class TopArtistsResponse(BaseModel):
    window: str
    generated_at: datetime
    items: list[TopArtistItem]


class TrendingItem(BaseModel):
    track_id: uuid.UUID
    title: str
    artist_name: str
    trend_score: float
    plays_24h: int
    growth_vs_prev_24h: float


class TrendingResponse(BaseModel):
    window: str
    algorithm_version: str
    generated_at: datetime
    items: list[TrendingItem]


class UserTotals(BaseModel):
    listening_seconds: float
    listening_minutes: float
    listening_hours: float
    listens: int
    unique_tracks: int
    likes: int
    playlists: int


class GenreCountItem(BaseModel):
    genre: str
    count: int


class UserTopArtistItem(BaseModel):
    artist_id: uuid.UUID
    name: str
    image_url: str | None = None
    count: int


class DailyActivityItem(BaseModel):
    date: date | None
    count: int
    duration: float


class UserStatsResponse(BaseModel):
    days: int
    generated_at: datetime
    totals: UserTotals
    top_genres: list[GenreCountItem]
    top_artists: list[UserTopArtistItem]
    activity_daily: list[DailyActivityItem]


class GenreDistributionItem(BaseModel):
    genre: str
    plays: int
    share: float


class GenreDistributionResponse(BaseModel):
    window: str
    scope: str
    generated_at: datetime
    items: list[GenreDistributionItem]
