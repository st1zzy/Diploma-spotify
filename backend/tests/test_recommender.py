"""
Tests for the hybrid recommendation engine (app/ml/recommender.py).

DB access is replaced with FakeSession, which returns pre-baked query results
in the order the engine issues its queries.
"""
from datetime import datetime

import numpy as np
import pytest

from app.core.config import get_settings
from app.ml import recommender as rec
from app.ml.recommender import (
    GENRES,
    build_track_feature_vector,
    cosine_similarity,
    encode_genre,
)
from tests.helpers import FakeResult, FakeSession

pytestmark = pytest.mark.anyio


# ── Feature vectors ─────────────────────────────────────────────────


def test_encode_genre_one_hot():
    vec = encode_genre("Rock")
    assert vec.sum() == 1.0
    assert vec[GENRES.index("rock")] == 1.0


def test_encode_genre_unknown_maps_to_other_and_none_to_zeros():
    assert encode_genre("vaporwave")[GENRES.index("other")] == 1.0
    assert encode_genre(None).sum() == 0.0


def test_feature_vector_layout():
    vec = build_track_feature_vector(
        genre="jazz",
        bpm=130,
        sentiment_score=-0.4,
        topics=[{"topic": "love", "score": 0.8}, {"topic": "money", "score": 0.3}],
        duration=240,
    )
    g = len(GENRES)
    assert len(vec) == g + 13
    assert vec[GENRES.index("jazz")] == 1.0
    assert vec[g] == pytest.approx((130 - 60) / 140)   # BPM
    assert vec[g + 1] == -0.4                          # sentiment
    assert vec[g + 2] == 0.8                           # topic "love"
    assert vec[g + 10] == 0.3                          # topic "money"
    assert vec[-1] == pytest.approx(0.5)               # duration


def test_feature_vector_defaults_and_duration_clamp():
    vec = build_track_feature_vector(duration=10_000)
    g = len(GENRES)
    assert vec[g] == 0.5        # unknown BPM -> middle of range
    assert vec[g + 1] == 0.0    # unknown sentiment
    assert vec[-1] == 1.0       # clamped
    assert build_track_feature_vector(duration=30)[-1] == 0.0


def test_cosine_similarity():
    a = np.array([1.0, 0.0])
    assert cosine_similarity(a, a) == pytest.approx(1.0)
    assert cosine_similarity(a, np.array([0.0, 1.0])) == pytest.approx(0.0)
    assert cosine_similarity(a, np.array([-1.0, 0.0])) == pytest.approx(-1.0)
    assert cosine_similarity(a, np.zeros(2)) == 0.0


# ── User profile & content-based ────────────────────────────────────


def _track(genre: str, bpm: float, sentiment: float = 0.0) -> list[float]:
    return build_track_feature_vector(genre=genre, bpm=bpm, sentiment_score=sentiment, duration=200)


async def test_user_profile_weights_likes_and_listens():
    liked = [1.0, 0.0]
    listened = [0.0, 1.0]
    # like weight 2.0; listen weight min(count * 0.5, 3.0) = 1.0 for count 2
    db = FakeSession([FakeResult(rows=[liked]), FakeResult(rows=[(listened, 2)])])
    profile = await rec.get_user_profile_vector("user", db)
    assert profile == pytest.approx([2 / 3, 1 / 3])


async def test_user_profile_caps_listen_weight():
    db = FakeSession([FakeResult(rows=[[1.0, 0.0]]), FakeResult(rows=[([0.0, 1.0], 100)])])
    profile = await rec.get_user_profile_vector("user", db)
    assert profile == pytest.approx([0.4, 0.6])  # weights 2.0 vs capped 3.0


async def test_user_profile_none_without_history():
    db = FakeSession([FakeResult(rows=[]), FakeResult(rows=[])])
    assert await rec.get_user_profile_vector("user", db) is None


async def test_content_based_precision_at_k_on_synthetic_catalog():
    """User likes rock -> top-5 recommendations should all be rock (precision@5 = 1)."""
    rng = np.random.default_rng(0)
    catalog = [(f"rock{i}", _track("rock", rng.uniform(120, 150))) for i in range(8)]
    catalog += [(f"jazz{i}", _track("jazz", rng.uniform(70, 100))) for i in range(8)]
    catalog += [(f"pop{i}", _track("pop", rng.uniform(95, 125))) for i in range(8)]
    liked = [_track("rock", 135), _track("rock", 128), _track("rock", 142)]

    db = FakeSession([FakeResult(rows=liked), FakeResult(rows=[]), FakeResult(rows=catalog)])
    recs = await rec.content_based_recommend("user", db, limit=5)

    assert len(recs) == 5
    precision = sum(tid.startswith("rock") for tid, _ in recs) / 5
    assert precision == 1.0
    scores = [s for _, s in recs]
    assert scores == sorted(scores, reverse=True)


async def test_content_based_excludes_given_tracks(monkeypatch):
    async def profile(*_):
        return np.array(_track("rock", 130))

    monkeypatch.setattr(rec, "get_user_profile_vector", profile)
    catalog = [("heard", _track("rock", 130)), ("new", _track("rock", 131)), ("empty", None)]
    db = FakeSession([FakeResult(rows=catalog)])
    recs = await rec.content_based_recommend("user", db, exclude_track_ids={"heard"})
    assert [tid for tid, _ in recs] == ["new"]


async def test_content_based_empty_for_cold_user(monkeypatch):
    async def profile(*_):
        return None

    monkeypatch.setattr(rec, "get_user_profile_vector", profile)
    assert await rec.content_based_recommend("user", FakeSession([])) == []


# ── Collaborative ───────────────────────────────────────────────────


async def test_collaborative_weights_by_overlap_and_normalises():
    db = FakeSession([
        FakeResult(rows=[("a",), ("b",)]),                 # my likes
        FakeResult(rows=[("u1", 2), ("u2", 1)]),           # similar users + overlap
        FakeResult(rows=[("x", "u1"), ("y", "u2"), ("x", "u2"), ("z", "u2")]),
    ])
    recs = dict(await rec.collaborative_recommend("me", db))

    # x: 2 + 1 = 3 -> 1.0; y, z: 1 -> 1/3
    assert recs["x"] == pytest.approx(1.0)
    assert recs["y"] == pytest.approx(1 / 3)
    assert recs["z"] == pytest.approx(1 / 3)


async def test_collaborative_empty_without_likes_or_neighbours():
    assert await rec.collaborative_recommend("me", FakeSession([FakeResult(rows=[])])) == []
    db = FakeSession([FakeResult(rows=[("a",)]), FakeResult(rows=[])])
    assert await rec.collaborative_recommend("me", db) == []


# ── Hybrid ──────────────────────────────────────────────────────────


def _hybrid_db(listens: int, likes: int, heard=(), liked=(), extra=()):
    return FakeSession([
        FakeResult(scalar=listens),
        FakeResult(scalar=likes),
        FakeResult(rows=[(t,) for t in heard]),
        FakeResult(rows=[(t,) for t in liked]),
        *extra,
    ])


def _patch_engines(monkeypatch, content, collab, seen_excludes=None):
    async def fake_content(user_id, db, limit, exclude):
        if seen_excludes is not None:
            seen_excludes.append(set(exclude))
        return content

    async def fake_collab(user_id, db, limit, exclude):
        return collab

    monkeypatch.setattr(rec, "content_based_recommend", fake_content)
    monkeypatch.setattr(rec, "collaborative_recommend", fake_collab)


async def test_hybrid_cold_start_is_pure_content(monkeypatch):
    _patch_engines(monkeypatch, content=[("c", 0.5)], collab=[("cf", 1.0)])
    recs, strategy = await rec.hybrid_recommend("u", _hybrid_db(listens=1, likes=1))

    assert strategy == "content_based"
    scores = dict(recs)
    assert scores["c"] == pytest.approx(0.5)
    assert scores["cf"] == pytest.approx(0.0)  # alpha = 1.0 ignores collaborative


async def test_hybrid_mixes_scores_with_configured_alpha(monkeypatch):
    alpha = get_settings().RECOMMENDATION_ALPHA
    _patch_engines(monkeypatch, content=[("a", 0.8), ("b", 0.2)], collab=[("b", 1.0), ("c", 0.5)])
    recs, strategy = await rec.hybrid_recommend("u", _hybrid_db(listens=10, likes=5))

    assert strategy == "hybrid"
    scores = dict(recs)
    assert scores["a"] == pytest.approx(alpha * 0.8)
    assert scores["b"] == pytest.approx(alpha * 0.2 + (1 - alpha) * 1.0)
    assert scores["c"] == pytest.approx((1 - alpha) * 0.5)
    assert [t for t, _ in recs] == sorted(scores, key=scores.get, reverse=True)


async def test_hybrid_explicit_alpha(monkeypatch):
    _patch_engines(monkeypatch, content=[("a", 1.0)], collab=[("b", 1.0)])
    recs, strategy = await rec.hybrid_recommend("u", _hybrid_db(listens=0, likes=0), alpha=0.25)
    assert strategy == "hybrid"
    assert dict(recs) == pytest.approx({"a": 0.25, "b": 0.75})


async def test_hybrid_excludes_heard_and_liked(monkeypatch):
    seen = []
    _patch_engines(monkeypatch, content=[("n", 1.0)], collab=[], seen_excludes=seen)
    await rec.hybrid_recommend("u", _hybrid_db(10, 5, heard=["h1", "h2"], liked=["l1"]))
    assert seen == [{"h1", "h2", "l1"}]


async def test_hybrid_falls_back_to_popular(monkeypatch):
    _patch_engines(monkeypatch, content=[], collab=[])
    db = _hybrid_db(0, 0, extra=[FakeResult(rows=[("top1",), ("top2",)])])
    recs, strategy = await rec.hybrid_recommend("u", db, limit=2)
    assert strategy == "popular"
    assert recs == [("top1", 1.0), ("top2", 1.0)]


async def test_hybrid_respects_limit(monkeypatch):
    content = [(f"t{i}", i / 100) for i in range(50)]
    _patch_engines(monkeypatch, content=content, collab=[])
    recs, _ = await rec.hybrid_recommend("u", _hybrid_db(0, 0), limit=7)
    assert len(recs) == 7
    assert recs[0][0] == "t49"


# ── Similar tracks & "My Wave" ──────────────────────────────────────


async def test_similar_tracks_ranked_by_cosine():
    target = _track("rock", 130)
    others = [("jazz", _track("jazz", 80)), ("rock2", _track("rock", 132)), ("pop", _track("pop", 110))]
    db = FakeSession([FakeResult(scalar=target), FakeResult(rows=others)])
    recs = await rec.get_similar_tracks("seed", db, limit=2)
    assert recs[0][0] == "rock2"
    assert len(recs) == 2


async def test_similar_tracks_empty_without_features():
    assert await rec.get_similar_tracks("seed", FakeSession([FakeResult(scalar=None)])) == []


async def test_wave_skips_recent_tracks_and_fills_with_popular(monkeypatch):
    now = datetime(2026, 1, 1)

    async def fake_similar(track_id, db, limit):
        return {"s1": [("recent", 0.99), ("fresh1", 0.9)], "s2": [("fresh2", 0.5)]}.get(track_id, [])

    monkeypatch.setattr(rec, "get_similar_tracks", fake_similar)
    db = FakeSession([
        FakeResult(rows=[("s1", 5, now), ("recent", 1, now), ("s2", 1, now)]),  # history
        FakeResult(rows=[("s2",)]),                                             # likes
        FakeResult(rows=[("popular", 1000)]),                                   # fill-up
    ])
    recs, strategy = await rec.wave_recommend("u", db, limit=3)

    assert strategy == "wave"
    ids = [t for t, _ in recs]
    assert "recent" not in ids
    assert ids == ["fresh1", "fresh2", "popular"]


async def test_wave_without_history_uses_hybrid(monkeypatch):
    async def fake_hybrid(user_id, db, limit):
        return [("x", 1.0)], "popular"

    monkeypatch.setattr(rec, "hybrid_recommend", fake_hybrid)
    db = FakeSession([FakeResult(rows=[]), FakeResult(rows=[])])
    assert await rec.wave_recommend("u", db) == ([("x", 1.0)], "popular")
