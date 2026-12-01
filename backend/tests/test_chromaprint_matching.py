"""
Tests for Chromaprint fingerprint matching (app/ml/fingerprint.py) and
candidate merging in the recognition API.

fpcalc is not needed: fingerprints are synthetic lists of 32-bit ints.
"""
import json
import random

from app.api.recognition import _merge_candidate_lists
from app.ml.fingerprint import (
    MAX_BIT_ERROR,
    _chromaprint_match,
    _parse_fp_ints,
    match_fingerprints,
    score_all_fingerprints,
)


def _random_fp(seed: int, length: int) -> list[int]:
    rng = random.Random(seed)
    return [rng.getrandbits(32) for _ in range(length)]


def _flip_bits(values: list[int], n_bits: int, seed: int = 0) -> list[int]:
    rng = random.Random(seed)
    out = []
    for v in values:
        for bit in rng.sample(range(32), n_bits):
            v ^= 1 << bit
        out.append(v)
    return out


def _stored(track_id: str, fp: list[int], duration: int | None = None) -> dict:
    return {"track_id": track_id, "fingerprint_hash": json.dumps(fp), "duration": duration}


def test_exact_fragment_from_middle_of_song_scores_1():
    song = _random_fp(1, 1500)
    fragment = song[700:800]
    assert _chromaprint_match(fragment, song) == 1.0


def test_tolerates_bit_errors_up_to_limit():
    song = _random_fp(1, 1000)
    fragment = _flip_bits(song[300:400], MAX_BIT_ERROR)
    assert _chromaprint_match(fragment, song) == 1.0


def test_too_many_bit_errors_are_not_counted():
    song = _random_fp(1, 1000)
    fragment = _flip_bits(song[300:400], MAX_BIT_ERROR + 1)
    assert _chromaprint_match(fragment, song) == 0.0


def test_unrelated_fingerprints_score_near_zero():
    assert _chromaprint_match(_random_fp(1, 100), _random_fp(2, 1000)) < 0.05


def test_query_longer_than_stored_is_handled():
    short_song = _random_fp(3, 50)
    long_query = _random_fp(4, 20) + short_song + _random_fp(5, 20)
    assert _chromaprint_match(long_query, short_song) == 1.0


def test_empty_fingerprints_score_zero():
    assert _chromaprint_match([], [1, 2, 3]) == 0.0
    assert _chromaprint_match([1, 2, 3], []) == 0.0


def test_parse_fp_ints():
    assert _parse_fp_ints("[1, 2, 3]") == [1, 2, 3]
    assert _parse_fp_ints("not json") is None
    assert _parse_fp_ints("[]") is None
    assert _parse_fp_ints('{"a": 1}') is None


def test_score_all_ranks_correct_track_first():
    songs = {f"t{i}": _random_fp(i, 800) for i in range(5)}
    query = _flip_bits(songs["t3"][200:300], 2)
    scores = score_all_fingerprints(json.dumps(query), [_stored(t, fp) for t, fp in songs.items()])

    assert scores[0]["track_id"] == "t3"
    assert scores[0]["score"] > 0.9
    assert all(s["score"] < 0.1 for s in scores[1:])


def test_score_all_skips_tracks_shorter_than_query():
    song = _random_fp(1, 800)
    stored = [_stored("short", song, duration=5), _stored("long", song, duration=200)]
    scores = score_all_fingerprints(json.dumps(song[:100]), stored, query_duration_sec=12)
    assert [s["track_id"] for s in scores] == ["long"]


def test_score_all_skips_unparseable_stored_fingerprints():
    song = _random_fp(1, 300)
    stored = [{"track_id": "bad", "fingerprint_hash": "sha256:abc"}, _stored("ok", song)]
    scores = score_all_fingerprints(json.dumps(song[:50]), stored)
    assert [s["track_id"] for s in scores] == ["ok"]


def test_match_fingerprints_respects_threshold():
    song = _random_fp(1, 500)
    stored = [_stored("a", song)]
    unrelated = json.dumps(_random_fp(42, 100))

    assert match_fingerprints(json.dumps(song[10:110]), stored)["track_id"] == "a"
    assert match_fingerprints(unrelated, stored, threshold=0.5) is None


def test_merge_candidates_keeps_best_confidence_per_track():
    primary = [{"track_id": "a", "confidence": 0.4}, {"track_id": "b", "confidence": 0.9}]
    secondary = [{"track_id": "a", "confidence": 0.7}, {"track_id": "", "confidence": 1.0}]
    merged = _merge_candidate_lists(primary, secondary)

    assert [(c["track_id"], c["confidence"]) for c in merged] == [("b", 0.9), ("a", 0.7)]


def test_merge_candidates_limit():
    items = [{"track_id": str(i), "confidence": i / 10} for i in range(10)]
    merged = _merge_candidate_lists(items, [], limit=3)
    assert [c["track_id"] for c in merged] == ["9", "8", "7"]
