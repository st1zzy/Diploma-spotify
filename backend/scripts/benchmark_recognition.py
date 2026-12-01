"""
Noise-robustness benchmark for spectral-peak audio recognition.

Indexes real tracks from a folder, then queries short clips under realistic
degradations (white/pink noise, background music, phone band-limit, room
reverb) and reports accuracy and false-positive rate per condition.
Some tracks are held out of the index to measure false matches on unknown songs.

Usage (from backend/):
    python -m scripts.benchmark_recognition [--songs songs] [--clips 4] [--json out.json]
"""
import argparse
import json
import random
import time
from pathlib import Path

import numpy as np
from scipy.signal import butter, sosfilt

from app.ml import spectral_fingerprint as sf

SR = sf.SAMPLE_RATE
N_UNKNOWN = 4
SKIP_DUPLICATES = ("Kendrick Lamar & SZA - luther",)  # same song as "Kendrick Lamar - luther"


# ── Degradations ────────────────────────────────────────────────────


def _mix_at_snr(signal: np.ndarray, noise: np.ndarray, snr_db: float) -> np.ndarray:
    sig_p = np.mean(signal ** 2) + 1e-12
    noise_p = np.mean(noise ** 2) + 1e-12
    noise = noise * np.sqrt(sig_p / (noise_p * 10 ** (snr_db / 10)))
    out = signal + noise
    return (out / max(1.0, np.abs(out).max())).astype(np.float32)


def white(n: int, rng) -> np.ndarray:
    return rng.normal(0, 1, n)


def pink(n: int, rng) -> np.ndarray:
    spectrum = np.fft.rfft(rng.normal(0, 1, n))
    f = np.arange(len(spectrum))
    f[0] = 1
    return np.fft.irfft(spectrum / np.sqrt(f), n)


def phone(x: np.ndarray) -> np.ndarray:
    sos = butter(4, [300, 3400], btype="bandpass", fs=SR, output="sos")
    return sosfilt(sos, x)


def room(x: np.ndarray, rng) -> np.ndarray:
    ir_len = int(0.4 * SR)
    ir = rng.normal(0, 1, ir_len) * np.exp(-np.arange(ir_len) / (0.08 * SR))
    ir[0] = 4.0
    return np.convolve(x, ir / np.abs(ir).sum(), mode="full")[: len(x)] * 4


def build_conditions(background: list[np.ndarray]):
    def bg(n, rng):
        src = background[rng.integers(len(background))]
        start = rng.integers(0, len(src) - n)
        return src[start:start + n]

    return {
        "clean": lambda x, r: x,
        "white 10dB": lambda x, r: _mix_at_snr(x, white(len(x), r), 10),
        "white 5dB": lambda x, r: _mix_at_snr(x, white(len(x), r), 5),
        "white 0dB": lambda x, r: _mix_at_snr(x, white(len(x), r), 0),
        "pink 5dB": lambda x, r: _mix_at_snr(x, pink(len(x), r), 5),
        "pink 0dB": lambda x, r: _mix_at_snr(x, pink(len(x), r), 0),
        "music 5dB": lambda x, r: _mix_at_snr(x, bg(len(x), r), 5),
        "music 0dB": lambda x, r: _mix_at_snr(x, bg(len(x), r), 0),
        "phone+white 10dB": lambda x, r: _mix_at_snr(phone(x), white(len(x), r), 10),
        "room+pink 5dB": lambda x, r: _mix_at_snr(room(x, r), pink(len(x), r), 5),
    }


# ── Decision (same as app/api/recognition.py spectral path) ────────


def decide(query_hashes, index):
    """Returns (accepted track or None, top-1 candidate regardless of acceptance)."""
    if not query_hashes:
        return None, None
    top = sf.match_hashes_top_n(query_hashes, index, n=1)
    match = sf.match_hashes(query_hashes, index)
    return (match["track_id"] if match else None), (top[0]["track_id"] if top else None)


# ── Benchmark ───────────────────────────────────────────────────────


def load_songs(folder: Path) -> dict[str, np.ndarray]:
    songs = {}
    for path in sorted(folder.glob("*.mp3")):
        if path.stem.startswith(SKIP_DUPLICATES):
            continue
        samples = sf._decode_to_mono_pcm(path.read_bytes())
        if samples is not None and len(samples) > 40 * SR:
            songs[path.stem] = samples
    return songs


def run(songs: dict[str, np.ndarray], clips_per_song: int = 4, clip_seconds: float = 10.0, seed: int = 0):
    names = sorted(songs)
    rnd = random.Random(seed)
    unknown = set(rnd.sample(names, N_UNKNOWN))
    known = [n for n in names if n not in unknown]

    t0 = time.time()
    index: dict[int, list[tuple[str, float]]] = {}
    total_hashes = 0
    for name in known:
        hashes = sf.generate_hashes_from_samples(songs[name])
        total_hashes += len(hashes)
        for h, t in hashes:
            index.setdefault(h, []).append((name, t))
    index_time = time.time() - t0

    conditions = build_conditions([songs[n] for n in sorted(unknown)])
    clip_len = int(clip_seconds * SR)
    results = {}
    query_times = []
    query_sizes = []

    for cond_name, degrade in conditions.items():
        rng = np.random.default_rng(seed)
        stats = {"correct": 0, "wrong": 0, "rejected": 0, "top1": 0, "n": 0, "fp": 0, "n_unknown": 0}
        for name in names:
            audio = songs[name]
            for k in range(clips_per_song):
                start = int(rng.integers(5 * SR, len(audio) - clip_len - 5 * SR))
                clip = degrade(audio[start:start + clip_len].astype(np.float64), rng).astype(np.float32)
                tq = time.time()
                q = sf.generate_hashes_from_samples(clip)
                accepted, top1 = decide(q, index)
                query_times.append(time.time() - tq)
                query_sizes.append(len(q))
                if name in unknown:
                    stats["n_unknown"] += 1
                    stats["fp"] += accepted is not None
                    continue
                stats["n"] += 1
                stats["top1"] += top1 == name
                if accepted is None:
                    stats["rejected"] += 1
                elif accepted == name:
                    stats["correct"] += 1
                else:
                    stats["wrong"] += 1
        results[cond_name] = stats

    return {
        "results": results,
        "known": len(known),
        "unknown": len(unknown),
        "hashes_per_minute": total_hashes / (sum(len(songs[n]) for n in known) / SR / 60),
        "index_time_s": index_time,
        "avg_query_hashes": float(np.mean(query_sizes)),
        "avg_query_time_s": float(np.mean(query_times)),
    }


def print_report(report: dict) -> None:
    print(f"Indexed {report['known']} tracks, {report['unknown']} held out as unknown")
    print(f"Hashes per minute of audio: {report['hashes_per_minute']:.0f}   "
          f"avg query hashes: {report['avg_query_hashes']:.0f}   "
          f"avg query time: {report['avg_query_time_s'] * 1000:.0f} ms")
    print(f"{'condition':<18} {'accuracy':>9} {'top-1':>7} {'wrong':>6} {'reject':>7} {'FP(unk)':>8}")
    acc_all = []
    for cond, s in report["results"].items():
        acc = s["correct"] / s["n"]
        acc_all.append(acc)
        print(f"{cond:<18} {acc:>8.0%} {s['top1'] / s['n']:>7.0%} {s['wrong']:>6} "
              f"{s['rejected']:>7} {s['fp']:>4}/{s['n_unknown']}")
    print(f"{'MEAN':<18} {np.mean(acc_all):>8.0%}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--songs", default="songs", type=Path)
    parser.add_argument("--clips", default=4, type=int, help="clips per song per condition")
    parser.add_argument("--seconds", default=10.0, type=float, help="clip length")
    parser.add_argument("--json", type=Path, help="save raw report to this file")
    args = parser.parse_args()

    songs = load_songs(args.songs)
    report = run(songs, args.clips, args.seconds)
    print_report(report)
    if args.json:
        args.json.write_text(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
