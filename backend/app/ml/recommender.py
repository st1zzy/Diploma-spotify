"""
Hybrid Recommendation Engine.

Combines:
1. Content-based filtering (track features: genre, BPM, sentiment, topics)
2. Collaborative filtering (user-track interaction matrix with ALS)

Alpha parameter adapts based on user data availability:
- New users (few interactions): alpha → 1.0 (content-based)
- Active users: alpha → configured value (balanced)
"""
import logging
import uuid
from collections import Counter
from typing import Optional

import numpy as np
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.track import Track
from app.models.listening import UserListeningHistory, UserLike
from app.models.lyrics import LyricsAnalysis, Lyrics

logger = logging.getLogger(__name__)

# Minimum interactions before collaborative filtering kicks in
MIN_INTERACTIONS_FOR_COLLAB = 5

# Genre encoding map
GENRES = [
    "pop", "rock", "hip-hop", "rap", "electronic", "dance", "r&b", "soul",
    "jazz", "classical", "country", "folk", "metal", "punk", "indie",
    "alternative", "blues", "reggae", "latin", "k-pop", "other",
]
GENRE_TO_IDX = {g: i for i, g in enumerate(GENRES)}


def encode_genre(genre: Optional[str]) -> np.ndarray:
    """One-hot encode genre."""
    vec = np.zeros(len(GENRES))
    if genre:
        idx = GENRE_TO_IDX.get(genre.lower(), len(GENRES) - 1)
        vec[idx] = 1.0
    return vec


def build_track_feature_vector(
    genre: Optional[str] = None,
    bpm: Optional[float] = None,
    sentiment_score: Optional[float] = None,
    topics: Optional[list] = None,
    duration: float = 0.0,
) -> list[float]:
    """
    Build a feature vector for a track.

    Components:
    - Genre one-hot (21 dims)
    - BPM normalized (1 dim)
    - Sentiment score (1 dim)
    - Topic scores (10 dims)
    - Duration normalized (1 dim)
    Total: 34 dims
    """
    # Genre
    genre_vec = encode_genre(genre)

    # BPM normalized to [0, 1] (typical range: 60-200)
    bpm_norm = [(bpm - 60) / 140 if bpm else 0.5]

    # Sentiment
    sentiment = [sentiment_score if sentiment_score is not None else 0.0]

    # Topics (fixed order)
    topic_names = [
        "love", "heartbreak", "party", "life", "rebellion",
        "nostalgia", "spirituality", "nature", "money", "struggle",
    ]
    topic_vec = np.zeros(10)
    if topics:
        topic_map = {t["topic"]: t["score"] for t in topics if isinstance(t, dict)}
        for i, name in enumerate(topic_names):
            topic_vec[i] = topic_map.get(name, 0.0)

    # Duration normalized (typical: 120-360 seconds)
    dur_norm = [min(max((duration - 120) / 240, 0), 1)]

    feature_vec = np.concatenate([genre_vec, bpm_norm, sentiment, topic_vec, dur_norm])
    return feature_vec.tolist()


def cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    """Compute cosine similarity between two vectors."""
    norm_a = np.linalg.norm(a)
    norm_b = np.linalg.norm(b)
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return float(np.dot(a, b) / (norm_a * norm_b))


async def get_user_profile_vector(
    user_id: uuid.UUID,
    db: AsyncSession,
) -> Optional[np.ndarray]:
    """
    Compute user preference vector as weighted average of liked/listened tracks.
    Liked tracks get weight 2.0, listened tracks get weight based on listen count.
    """
    # Get liked tracks
    liked_result = await db.execute(
        select(Track.feature_vector)
        .join(UserLike, UserLike.track_id == Track.id)
        .where(UserLike.user_id == user_id)
        .where(Track.feature_vector.isnot(None))
    )
    liked_vectors = liked_result.scalars().all()

    # Get listened tracks
    listened_result = await db.execute(
        select(Track.feature_vector, UserListeningHistory.listen_count)
        .join(UserListeningHistory, UserListeningHistory.track_id == Track.id)
        .where(UserListeningHistory.user_id == user_id)
        .where(Track.feature_vector.isnot(None))
    )
    listened_rows = listened_result.all()

    vectors = []
    weights = []

    for fv in liked_vectors:
        if fv:
            vectors.append(np.array(fv))
            weights.append(2.0)

    for fv, count in listened_rows:
        if fv:
            vectors.append(np.array(fv))
            weights.append(min(count * 0.5, 3.0))

    if not vectors:
        return None

    weights = np.array(weights)
    weights /= weights.sum()
    profile = np.average(vectors, axis=0, weights=weights)
    return profile


async def content_based_recommend(
    user_id: uuid.UUID,
    db: AsyncSession,
    limit: int = 20,
    exclude_track_ids: set = None,
) -> list[tuple[uuid.UUID, float]]:
    """
    Content-based recommendations.

    Returns list of (track_id, score) tuples sorted by relevance.
    """
    exclude_track_ids = exclude_track_ids or set()

    user_profile = await get_user_profile_vector(user_id, db)
    if user_profile is None:
        return []

    # Get all tracks with feature vectors
    result = await db.execute(
        select(Track.id, Track.feature_vector)
        .where(Track.feature_vector.isnot(None))
    )
    tracks = result.all()

    scores = []
    for track_id, fv in tracks:
        if track_id in exclude_track_ids:
            continue
        if fv:
            sim = cosine_similarity(user_profile, np.array(fv))
            scores.append((track_id, sim))

    scores.sort(key=lambda x: x[1], reverse=True)
    return scores[:limit]


async def collaborative_recommend(
    user_id: uuid.UUID,
    db: AsyncSession,
    limit: int = 20,
    exclude_track_ids: set = None,
) -> list[tuple[uuid.UUID, float]]:
    """
    Collaborative filtering recommendations using user-track interactions.

    Simple item-based collaborative filtering:
    1. Find users with similar listening patterns
    2. Recommend tracks that similar users liked but current user hasn't heard
    """
    exclude_track_ids = exclude_track_ids or set()

    # Get current user's liked track IDs
    user_likes_result = await db.execute(
        select(UserLike.track_id).where(UserLike.user_id == user_id)
    )
    user_liked_ids = set(r[0] for r in user_likes_result.all())

    if not user_liked_ids:
        return []

    # Find users who liked the same tracks
    similar_users_result = await db.execute(
        select(UserLike.user_id, func.count(UserLike.track_id).label("overlap"))
        .where(
            UserLike.track_id.in_(user_liked_ids),
            UserLike.user_id != user_id,
        )
        .group_by(UserLike.user_id)
        .order_by(func.count(UserLike.track_id).desc())
        .limit(50)
    )
    similar_users = similar_users_result.all()

    if not similar_users:
        return []

    # Get tracks liked by similar users but not by current user
    similar_user_ids = [u[0] for u in similar_users]
    user_overlap_map = {u[0]: u[1] for u in similar_users}

    recs_result = await db.execute(
        select(UserLike.track_id, UserLike.user_id)
        .where(
            UserLike.user_id.in_(similar_user_ids),
            ~UserLike.track_id.in_(user_liked_ids | exclude_track_ids),
        )
    )
    recs = recs_result.all()

    # Score tracks by weighted count of similar users who liked them
    track_scores = {}
    for track_id, uid in recs:
        weight = user_overlap_map.get(uid, 1)
        track_scores[track_id] = track_scores.get(track_id, 0) + weight

    # Normalize scores
    max_score = max(track_scores.values()) if track_scores else 1
    scored = [
        (tid, score / max_score)
        for tid, score in track_scores.items()
    ]
    scored.sort(key=lambda x: x[1], reverse=True)
    return scored[:limit]


async def hybrid_recommend(
    user_id: uuid.UUID,
    db: AsyncSession,
    limit: int = 20,
    alpha: Optional[float] = None,
) -> tuple[list[tuple[uuid.UUID, float]], str]:
    """
    Hybrid recommendations combining content-based and collaborative.

    Returns (recommendations, strategy_used)
    """
    from app.core.config import get_settings
    settings = get_settings()

    # Count user interactions to determine alpha
    interaction_count_result = await db.execute(
        select(func.count()).select_from(UserListeningHistory)
        .where(UserListeningHistory.user_id == user_id)
    )
    interaction_count = interaction_count_result.scalar() or 0

    like_count_result = await db.execute(
        select(func.count()).select_from(UserLike)
        .where(UserLike.user_id == user_id)
    )
    like_count = like_count_result.scalar() or 0
    total_interactions = interaction_count + like_count

    # Adaptive alpha
    if alpha is None:
        if total_interactions < MIN_INTERACTIONS_FOR_COLLAB:
            alpha = 1.0  # Pure content-based for cold start
            strategy = "content_based"
        else:
            alpha = settings.RECOMMENDATION_ALPHA
            strategy = "hybrid"
    else:
        strategy = "hybrid" if alpha < 1.0 else "content_based"

    # Get user's already heard tracks
    heard_result = await db.execute(
        select(UserListeningHistory.track_id)
        .where(UserListeningHistory.user_id == user_id)
    )
    heard_ids = set(r[0] for r in heard_result.all())

    liked_result = await db.execute(
        select(UserLike.track_id).where(UserLike.user_id == user_id)
    )
    liked_ids = set(r[0] for r in liked_result.all())
    exclude_ids = heard_ids | liked_ids

    # Get recommendations from both engines
    content_recs = await content_based_recommend(user_id, db, limit * 2, exclude_ids)
    collab_recs = await collaborative_recommend(user_id, db, limit * 2, exclude_ids)

    if not content_recs and not collab_recs:
        # Fallback: return popular tracks
        popular_result = await db.execute(
            select(Track.id)
            .where(~Track.id.in_(exclude_ids) if exclude_ids else True)
            .order_by(Track.play_count.desc())
            .limit(limit)
        )
        popular_ids = [(r[0], 1.0) for r in popular_result.all()]
        return popular_ids, "popular"

    # Merge scores
    all_track_ids = set()
    content_map = {}
    collab_map = {}

    for tid, score in content_recs:
        content_map[tid] = score
        all_track_ids.add(tid)

    for tid, score in collab_recs:
        collab_map[tid] = score
        all_track_ids.add(tid)

    merged = []
    for tid in all_track_ids:
        c_score = content_map.get(tid, 0.0)
        cf_score = collab_map.get(tid, 0.0)
        final = alpha * c_score + (1 - alpha) * cf_score
        merged.append((tid, final))

    merged.sort(key=lambda x: x[1], reverse=True)
    return merged[:limit], strategy


async def wave_recommend(
    user_id: uuid.UUID,
    db: AsyncSession,
    limit: int = 30,
) -> tuple[list[tuple[uuid.UUID, float]], str]:
    """
    Build a radio-like personal stream ("My Wave").

    Primary signal: listening history + likes.
    Strategy:
    1) pick top seed tracks by personal affinity
    2) expand through content-similar candidates
    3) exclude recently played tracks
    4) fill gaps with popular unseen tracks
    """
    history_result = await db.execute(
        select(
            UserListeningHistory.track_id,
            UserListeningHistory.listen_count,
            UserListeningHistory.listened_at,
        )
        .where(UserListeningHistory.user_id == user_id)
        .order_by(UserListeningHistory.listened_at.desc())
        .limit(300)
    )
    history_rows = history_result.all()

    likes_result = await db.execute(
        select(UserLike.track_id).where(UserLike.user_id == user_id)
    )
    liked_track_ids = [row[0] for row in likes_result.all()]

    if not history_rows and not liked_track_ids:
        return await hybrid_recommend(user_id=user_id, db=db, limit=limit)

    recent_track_ids = {row[0] for row in history_rows[:30]}
    affinity = Counter()

    for track_id, listen_count, _ in history_rows:
        affinity[track_id] += min(float(listen_count or 1), 6.0)
    for track_id in liked_track_ids:
        affinity[track_id] += 4.0

    seed_track_ids = [track_id for track_id, _ in affinity.most_common(12)]
    if not seed_track_ids:
        return await hybrid_recommend(user_id=user_id, db=db, limit=limit)

    scored_candidates: dict[uuid.UUID, float] = {}
    for seed_track_id in seed_track_ids:
        seed_weight = max(affinity[seed_track_id], 1.0)
        similar = await get_similar_tracks(seed_track_id, db=db, limit=14)
        for similar_track_id, similarity_score in similar:
            if similar_track_id in recent_track_ids:
                continue
            scored_candidates[similar_track_id] = max(
                scored_candidates.get(similar_track_id, 0.0),
                seed_weight * similarity_score,
            )

    ranked = sorted(scored_candidates.items(), key=lambda item: item[1], reverse=True)
    top = ranked[:limit]

    if len(top) < limit:
        selected = {track_id for track_id, _ in top}
        excluded = selected | recent_track_ids | set(seed_track_ids)
        popular_result = await db.execute(
            select(Track.id, Track.play_count)
            .where(~Track.id.in_(excluded) if excluded else True)
            .order_by(Track.play_count.desc())
            .limit(limit - len(top))
        )
        for track_id, play_count in popular_result.all():
            top.append((track_id, float(play_count or 0)))

    return top[:limit], "wave"


async def get_similar_tracks(
    track_id: uuid.UUID,
    db: AsyncSession,
    limit: int = 10,
) -> list[tuple[uuid.UUID, float]]:
    """Find tracks similar to a given track based on feature vectors."""
    result = await db.execute(
        select(Track.feature_vector).where(Track.id == track_id)
    )
    target_fv = result.scalar_one_or_none()

    if not target_fv:
        return []

    target_vec = np.array(target_fv)

    all_tracks = await db.execute(
        select(Track.id, Track.feature_vector)
        .where(Track.id != track_id, Track.feature_vector.isnot(None))
    )
    tracks = all_tracks.all()

    scores = []
    for tid, fv in tracks:
        if fv:
            sim = cosine_similarity(target_vec, np.array(fv))
            scores.append((tid, sim))

    scores.sort(key=lambda x: x[1], reverse=True)
    return scores[:limit]


async def get_mood_recommendations(
    mood: str,
    db: AsyncSession,
    limit: int = 20,
) -> list[uuid.UUID]:
    """Get track recommendations based on mood/sentiment."""
    mood_to_sentiment = {
        "happy": (0.3, 1.0),
        "sad": (-1.0, -0.3),
        "energetic": (0.1, 1.0),
        "calm": (-0.2, 0.2),
        "angry": (-1.0, -0.2),
        "romantic": (0.2, 1.0),
    }

    sentiment_range = mood_to_sentiment.get(mood.lower(), (-1.0, 1.0))

    result = await db.execute(
        select(Track.id)
        .join(Lyrics, Lyrics.track_id == Track.id)
        .join(LyricsAnalysis, LyricsAnalysis.lyrics_id == Lyrics.id)
        .where(
            LyricsAnalysis.sentiment_score >= sentiment_range[0],
            LyricsAnalysis.sentiment_score <= sentiment_range[1],
        )
        .order_by(func.random())
        .limit(limit)
    )
    return [r[0] for r in result.all()]
