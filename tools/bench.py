#!/usr/bin/env python3
"""Simple latency benchmark (run against a live server)."""

import argparse
import statistics
import time

import httpx

from tests.helpers import wav_bytes


def _percentile(times: list[float], pct: float) -> float:
    ordered = sorted(times)
    index = min(len(ordered) - 1, max(0, int(round((len(ordered) - 1) * pct))))
    return ordered[index]


def _bench_post(url: str, headers: dict, path: str, files: dict, n: int) -> tuple[float, float]:
    times = []
    for _ in range(n):
        t0 = time.perf_counter()
        r = httpx.post(f"{url}{path}", headers=headers, files=files, timeout=60)
        r.raise_for_status()
        times.append((time.perf_counter() - t0) * 1000)
    return statistics.median(times), _percentile(times, 0.95)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8080")
    parser.add_argument("--key", required=True)
    parser.add_argument("--n", type=int, default=20)
    args = parser.parse_args()
    headers = {"Authorization": f"Bearer {args.key}"}
    data = wav_bytes(duration=3.0)
    p50, p95 = _bench_post(
        args.url,
        headers,
        "/v1/audio/gate",
        {"file": ("t.wav", data, "audio/wav")},
        args.n,
    )
    print(f"gate p50={p50:.1f}ms p95={p95:.1f}ms")
    p50, p95 = _bench_post(
        args.url,
        headers,
        "/v1/recognize/audio?mode=identify",
        {"file": ("t.wav", data, "audio/wav")},
        args.n,
    )
    print(f"identify p50={p50:.1f}ms p95={p95:.1f}ms")


if __name__ == "__main__":
    main()
