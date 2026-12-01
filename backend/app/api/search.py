import re
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, func, or_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.database import get_db
from app.models.track import Track
from app.models.artist import Artist
from app.models.album import Album
from app.models.lyrics import Lyrics
from app.schemas.music import SearchResult, TrackResponse, ArtistResponse, AlbumResponse

router = APIRouter(prefix="/search", tags=["Search"])

KZ_TO_RU_APPROX = str.maketrans({
    "ә": "а",
    "ғ": "г",
    "қ": "к",
    "ң": "н",
    "ө": "о",
    "ұ": "у",
    "ү": "у",
    "һ": "х",
    "і": "и",
})

KZ_CYR_TO_LAT = {
    "а": "a", "ә": "a", "б": "b", "в": "v", "г": "g", "ғ": "g", "д": "d",
    "е": "e", "ё": "e", "ж": "zh", "з": "z", "и": "i", "й": "i", "к": "k",
    "қ": "k", "л": "l", "м": "m", "н": "n", "ң": "ng", "о": "o", "ө": "o",
    "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ұ": "u", "ү": "u",
    "ф": "f", "х": "h", "һ": "h", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sh",
    "ы": "y", "і": "i", "э": "e", "ю": "yu", "я": "ya", "ь": "", "ъ": "",
}


def normalize_for_search(text: str) -> str:
    normalized = text.lower().replace("ё", "е").strip()
    normalized = normalized.translate(KZ_TO_RU_APPROX)
    normalized = re.sub(r"\s+", " ", normalized)
    return normalized


def to_latin_translit(text: str) -> str:
    chars = []
    for ch in text.lower():
        chars.append(KZ_CYR_TO_LAT.get(ch, ch))
    return "".join(chars)


def query_variants(query: str) -> list[str]:
    base = normalize_for_search(query)
    variants = {
        base,
        to_latin_translit(base),
        base.replace("h", "x"),
        base.replace("x", "h"),
    }
    return [variant for variant in variants if variant]


def lexical_match_score(query_norm: str, text: str) -> float:
    source = normalize_for_search(text)
    if not source:
        return 0.0
    if source == query_norm:
        return 3.0
    if source.startswith(query_norm):
        return 2.0
    if query_norm in source:
        return 1.0

    source_latin = to_latin_translit(source)
    query_latin = to_latin_translit(query_norm)
    if query_latin and query_latin in source_latin:
        return 0.7
    return 0.0


def semantic_scores(query: str, docs: list[str]) -> list[float]:
    if not docs:
        return []
    try:
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.metrics.pairwise import linear_kernel
    except Exception:
        return [0.0 for _ in docs]

    vectorizer = TfidfVectorizer(ngram_range=(1, 2), min_df=1)
    matrix = vectorizer.fit_transform([query, *docs])
    query_vec = matrix[0:1]
    doc_vecs = matrix[1:]
    similarities = linear_kernel(query_vec, doc_vecs).flatten()
    return [float(value) for value in similarities]


def _ilike_any(column, search_terms: list[str]):
    return or_(*[column.ilike(term) for term in search_terms])


def _dedupe_tracks(tracks: list[Track]) -> list[Track]:
    seen: set[str] = set()
    deduped: list[Track] = []
    for track in tracks:
        key = str(track.id)
        if key in seen:
            continue
        seen.add(key)
        deduped.append(track)
    return deduped


@router.get("", response_model=SearchResult)
async def search(
    q: str = Query(..., min_length=1, max_length=500),
    type: Optional[str] = Query(None, description="Filter by type: track, artist, album, lyrics"),
    ai: bool = Query(False, description="Use AI-relevance hybrid ranking"),
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    """
    Combined search across tracks, artists, albums, and lyrics.
    Supports translit-aware matching and optional AI relevance ranking.
    """
    result = SearchResult()
    normalized_query = normalize_for_search(q)
    variants = query_variants(q)
    search_terms = [f"%{variant}%" for variant in variants]

    # Search tracks
    if type is None or type == "track":
        tracks_query = (
            select(Track)
            .options(selectinload(Track.artist))
            .outerjoin(Lyrics, Lyrics.track_id == Track.id)
            .where(
                or_(
                    _ilike_any(Track.title, search_terms),
                    _ilike_any(Track.genre, search_terms),
                    _ilike_any(Lyrics.text, search_terms),
                    _ilike_any(Lyrics.synced_lyrics, search_terms),
                )
            )
            .limit(limit * 5 if ai else limit)
        )
        tracks_result = await db.execute(tracks_query)
        track_candidates = _dedupe_tracks(tracks_result.scalars().all())
        for track in track_candidates:
            track.artist_name = track.artist.name if track.artist else None

        if ai and track_candidates:
            docs = [f"{track.title} {track.genre or ''} {track.artist_name or ''}" for track in track_candidates]
            sem = semantic_scores(normalized_query, docs)
            scored = []
            for idx, track in enumerate(track_candidates):
                lex = lexical_match_score(normalized_query, docs[idx])
                scored.append((track, lex * 0.55 + sem[idx] * 0.45))
            scored.sort(key=lambda row: row[1], reverse=True)
            track_candidates = [row[0] for row in scored[:limit]]

        result.tracks = [TrackResponse.model_validate(track) for track in track_candidates[:limit]]

    # Search artists
    if type is None or type == "artist":
        artists_query = (
            select(Artist)
            .where(
                or_(
                    _ilike_any(Artist.name, search_terms),
                    _ilike_any(Artist.genre, search_terms),
                )
            )
            .limit(limit * 5 if ai else limit * 3)
        )
        artists_result = await db.execute(artists_query)
        artists = artists_result.scalars().all()

        deduped_artists: list[Artist] = []
        seen_names: set[str] = set()
        for artist in artists:
            normalized_name = (artist.name or "").strip().lower()
            if not normalized_name or normalized_name in seen_names:
                continue
            seen_names.add(normalized_name)
            deduped_artists.append(artist)
            if len(deduped_artists) >= limit * 3:
                break

        ranked_artists = deduped_artists
        if ai and deduped_artists:
            docs = [f"{artist.name} {artist.genre or ''}" for artist in deduped_artists]
            sem = semantic_scores(normalized_query, docs)
            scored = []
            for idx, artist in enumerate(deduped_artists):
                lex = lexical_match_score(normalized_query, docs[idx])
                scored.append((artist, lex * 0.6 + sem[idx] * 0.4))
            scored.sort(key=lambda row: row[1], reverse=True)
            ranked_artists = [row[0] for row in scored]

        result.artists = [ArtistResponse.model_validate(artist) for artist in ranked_artists[:limit]]

    # Search albums
    if type is None or type == "album":
        albums_query = (
            select(Album)
            .where(_ilike_any(Album.title, search_terms))
            .limit(limit * 5 if ai else limit)
        )
        albums_result = await db.execute(albums_query)
        album_candidates = albums_result.scalars().all()

        if ai and album_candidates:
            docs = [f"{album.title} {album.genre or ''}" for album in album_candidates]
            sem = semantic_scores(normalized_query, docs)
            scored = []
            for idx, album in enumerate(album_candidates):
                lex = lexical_match_score(normalized_query, docs[idx])
                scored.append((album, lex * 0.6 + sem[idx] * 0.4))
            scored.sort(key=lambda row: row[1], reverse=True)
            album_candidates = [row[0] for row in scored]

        result.albums = [AlbumResponse.model_validate(album) for album in album_candidates[:limit]]

    # Lyrics search
    if type is None or type == "lyrics":
        lyrics_query = (
            select(Track)
            .join(Lyrics, Lyrics.track_id == Track.id)
            .where(
                or_(
                    _ilike_any(Lyrics.text, search_terms),
                    _ilike_any(Lyrics.synced_lyrics, search_terms),
                    Lyrics.text_search_vector.op("@@")(func.plainto_tsquery("russian", q)),
                    Lyrics.text_search_vector.op("@@")(func.plainto_tsquery("english", q)),
                )
            )
            .limit(limit * 5 if ai else limit)
        )
        try:
            lyrics_result = await db.execute(lyrics_query)
            lyric_candidates = _dedupe_tracks(lyrics_result.scalars().all())
        except Exception:
            fallback_query = (
                select(Track)
                .join(Lyrics, Lyrics.track_id == Track.id)
                .where(
                    or_(
                        _ilike_any(Lyrics.text, search_terms),
                        _ilike_any(Lyrics.synced_lyrics, search_terms),
                    )
                )
                .limit(limit * 5 if ai else limit)
            )
            lyrics_result = await db.execute(fallback_query)
            lyric_candidates = _dedupe_tracks(lyrics_result.scalars().all())

        if ai and lyric_candidates:
            lyric_text_result = await db.execute(
                select(Lyrics.track_id, Lyrics.text).where(
                    Lyrics.track_id.in_([track.id for track in lyric_candidates])
                )
            )
            lyrics_map = {track_id: text for track_id, text in lyric_text_result.all()}
            docs = [f"{track.title} {lyrics_map.get(track.id, '')}" for track in lyric_candidates]
            sem = semantic_scores(normalized_query, docs)
            scored = []
            for idx, track in enumerate(lyric_candidates):
                lex = lexical_match_score(normalized_query, docs[idx])
                scored.append((track, lex * 0.5 + sem[idx] * 0.5))
            scored.sort(key=lambda row: row[1], reverse=True)
            lyric_candidates = [row[0] for row in scored]

        result.lyrics_matches = [
            TrackResponse.model_validate(track) for track in lyric_candidates[:limit]
        ]

    return result
