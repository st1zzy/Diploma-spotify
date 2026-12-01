"""
Tests for Shazam-style spectral-peak fingerprinting (app/ml/spectral_fingerprint.py).

Unit tests check the matching logic on hand-made hash lists; end-to-end tests
build an index from synthetic songs and recognise short (noisy) clips of them.
"""
import pytest

from app.ml.spectral_fingerprint import (
    MAX_QUERY_HASHES,
    MIN_COHERENT_RATIO,
    MIN_TIME_COHERENT,
    _cap_query_hashes,
    generate_hashes,
    match_hashes,
    match_hashes_top_n,
)
from tests.helpers import add_noise, requires_ffmpeg, synth_track, to_wav_bytes

SR = 22050


def _index_from(tracks: dict[str, list[tuple[int, float]]]) -> dict:
    index: dict[int, list[tuple[str, float]]] = {}
    for track_id, hashes in tracks.items():
        for h, t in hashes:
            index.setdefault(h, []).append((track_id, t))
    return index


# ── Matching logic (no audio) ───────────────────────────────────────


def test_match_returns_none_for_empty_input():
    assert match_hashes([], {1: [("a", 0.0)]}) is None
    assert match_hashes([(1, 0.0)], {}) is None
    assert match_hashes_top_n([], {1: [("a", 0.0)]}) == []


def test_match_finds_track_with_constant_time_offset():
    # Clip taken from 12 s into track "a": every hash is shifted by +12 s.
    stored = [(h, h * 0.1 + 12.0) for h in range(40)]
    query = [(h, h * 0.1) for h in range(40)]
    result = match_hashes(query, _index_from({"a": stored}))

    assert result is not None
    assert result["track_id"] == "a"
    assert result["n_coherent"] == 40
    assert result["confidence"] == 1.0  # strong and no competitor


def test_time_coherence_beats_raw_hash_count():
    # "noisy" shares more hashes with the query, but at random offsets;
    # "true" shares fewer, all aligned to the same offset -> "true" must win.
    query = [(h, h * 0.1) for h in range(60)]
    true_track = [(h, h * 0.1 + 5.0) for h in range(30)]
    noisy_track = [(h, (h * 7.3) % 40) for h in range(60)]
    result = match_hashes(query, _index_from({"true": true_track, "noisy": noisy_track}))

    assert result["track_id"] == "true"


def test_too_few_coherent_votes_is_rejected():
    n = MIN_TIME_COHERENT - 1
    stored = [(h, h * 0.1 + 3.0) for h in range(n)]
    query = [(h, h * 0.1) for h in range(n)]
    assert match_hashes(query, _index_from({"a": stored})) is None


def test_ambiguous_winner_is_rejected():
    # Runner-up is close to the winner -> refuse to answer rather than guess.
    query = [(h, h * 0.1) for h in range(60)]
    a = [(h, h * 0.1 + 1.0) for h in range(30)]
    b = [(h, h * 0.1 + 7.0) for h in range(30, 30 + int(30 / MIN_COHERENT_RATIO) + 2)]
    assert match_hashes(query, _index_from({"a": a, "b": b})) is None
    assert match_hashes_top_n(query, _index_from({"a": a, "b": b}))[0]["track_id"] == "a"


def test_clear_winner_over_weak_runner_up_is_accepted():
    query = [(h, h * 0.1) for h in range(60)]
    a = [(h, h * 0.1 + 1.0) for h in range(30)]
    b = [(h, h * 0.1 + 7.0) for h in range(30, 30 + int(30 / MIN_COHERENT_RATIO) - 2)]
    result = match_hashes(query, _index_from({"a": a, "b": b}))
    assert result["track_id"] == "a"
    assert 0 < result["confidence"] < 1  # lowered by the runner-up


def test_top_n_is_sorted_and_limited():
    query = [(h, h * 0.1) for h in range(50)]
    tracks = {f"t{k}": [(h, h * 0.1 + 1.0) for h in range(10 * k)] for k in range(1, 5)}
    top = match_hashes_top_n(query, _index_from(tracks), n=3)

    assert [c["track_id"] for c in top] == ["t4", "t3", "t2"]
    coherent = [c["n_coherent"] for c in top]
    assert coherent == sorted(coherent, reverse=True)


def test_cap_query_hashes_bounds_size_and_spans_whole_clip():
    query = [(i, i * 0.01) for i in range(5000)]
    capped = _cap_query_hashes(query)

    assert len(capped) == MAX_QUERY_HASHES
    times = [t for _, t in capped]
    assert times == sorted(times)
    assert times[0] == 0.0 and times[-1] == query[-1][1]


def test_cap_query_hashes_keeps_small_query_untouched():
    query = [(i, float(i)) for i in range(10)]
    assert _cap_query_hashes(query) == query


# ── End-to-end on synthetic audio ───────────────────────────────────


@pytest.fixture(scope="module")
def catalog():
    """Five 30-second synthetic songs, their raw samples and a hash index."""
    songs = {f"song{i}": synth_track(seed=i, seconds=30, sr=SR) for i in range(5)}
    index = _index_from({tid: generate_hashes(to_wav_bytes(s, SR)) for tid, s in songs.items()})
    return songs, index


def _clip(samples, start_s: float, length_s: float):
    return samples[int(start_s * SR): int((start_s + length_s) * SR)]


@requires_ffmpeg
def test_generate_hashes_is_deterministic():
    wav = to_wav_bytes(synth_track(seed=1, seconds=10, sr=SR), SR)
    hashes = generate_hashes(wav)
    assert len(hashes) > 50
    assert hashes == generate_hashes(wav)


@requires_ffmpeg
def test_generate_hashes_rejects_too_short_or_invalid_audio():
    assert generate_hashes(to_wav_bytes(synth_track(seed=1, seconds=0.5, sr=SR), SR)) == []
    assert generate_hashes(b"definitely not audio") == []


@requires_ffmpeg
@pytest.mark.parametrize("song_id", ["song0", "song2", "song4"])
@pytest.mark.parametrize("start", [3.0, 10.0, 18.5])
def test_recognises_clean_clip_from_any_position(catalog, song_id, start):
    songs, index = catalog
    query = generate_hashes(to_wav_bytes(_clip(songs[song_id], start, 10), SR))
    result = match_hashes(query, index)

    assert result is not None
    assert result["track_id"] == song_id


@requires_ffmpeg
def test_recognises_quieter_recording(catalog):
    songs, index = catalog
    clip = _clip(songs["song2"], 10, 10) * 0.25
    result = match_hashes(generate_hashes(to_wav_bytes(clip, SR)), index)
    assert result is not None and result["track_id"] == "song2"


@requires_ffmpeg
def test_recognises_clip_with_moderate_noise(catalog):
    songs, index = catalog
    clip = add_noise(_clip(songs["song2"], 10, 10), snr_db=20)
    result = match_hashes(generate_hashes(to_wav_bytes(clip, SR)), index)
    assert result is not None and result["track_id"] == "song2"


@requires_ffmpeg
def test_correct_song_ranks_first_even_with_heavy_noise(catalog):
    songs, index = catalog
    clip = add_noise(_clip(songs["song2"], 10, 10), snr_db=5)
    top = match_hashes_top_n(generate_hashes(to_wav_bytes(clip, SR)), index, n=3)
    assert top and top[0]["track_id"] == "song2"


@requires_ffmpeg
def test_unknown_song_is_not_matched(catalog):
    _, index = catalog
    unknown = synth_track(seed=999, seconds=10, sr=SR)
    assert match_hashes(generate_hashes(to_wav_bytes(unknown, SR)), index) is None


@requires_ffmpeg
def test_pure_noise_is_not_matched(catalog):
    import numpy as np

    _, index = catalog
    noise = np.random.default_rng(7).normal(0, 0.3, SR * 10).astype("float32")
    assert match_hashes(generate_hashes(to_wav_bytes(noise, SR)), index) is None
