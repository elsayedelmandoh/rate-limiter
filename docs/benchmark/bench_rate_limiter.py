#!/usr/bin/env python3
"""
Concurrency benchmark for the RateLimiter in github.com/elsayedelmandoh/rate-limiter (main @ 5616062).

Measures one shared RateLimiter instance hit by N concurrent threads, all using the
same key, calling check() as fast as possible.

Reported per thread count (median of RUNS repeats, after a warm-up pass):
  - throughput  : total check() calls per second
  - p50 / p95   : latency of a single check() call in microseconds
  - allowed / rejected : counted from the returned decision (cross-checked vs limiter.stats())

Run:  python3 bench_rate_limiter.py --out results.json
"""

import argparse
import json
import math
import os
import platform
import statistics
import sys
import threading
import time
from array import array

HERE = os.path.dirname(os.path.abspath(__file__))
# repo root = two levels up (docs/benchmark/ -> repo)
REPO = os.environ.get("RATE_LIMITER_REPO", os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, REPO)
from rate_limiter import RateLimiter  # noqa: E402

CLIENT_ID = "client-1"
ENDPOINT = "/v1/completions"

# Policy B (token bucket) is configured so it never throttles the benchmark:
# capacity 1e6 and a refill rate of 1e6 tokens/s are far above what the loop can consume,
# so the limiter always takes the "allow" path. What is left being measured is the cost of
# the limiter itself (one global lock + bookkeeping), not the policy rejecting requests.
POLICY_B_CFG = dict(capacity=1_000_000, refill_rate=1_000_000.0)
# Policy A (sliding window) sanity check config: a realistic window that does throttle.
POLICY_A_CFG = dict(limit=5000, window_ms=1000)


def timer_overhead_ns(iterations=200_000):
    t = time.perf_counter_ns
    samples = array("q")
    for _ in range(iterations):
        a = t()
        b = t()
        samples.append(b - a)
    samples = sorted(samples)
    return samples[len(samples) // 2]


def percentile(sorted_vals, p):
    if not sorted_vals:
        return float("nan")
    k = max(1, math.ceil(p / 100.0 * len(sorted_vals)))
    return sorted_vals[min(k, len(sorted_vals)) - 1]


def one_run(strategy, cfg, n_threads, duration_s):
    limiter = RateLimiter(strategy=strategy)
    limit = cfg.get("limit", 1)
    window_ms = cfg.get("window_ms", 1)
    capacity = cfg.get("capacity", 1)
    refill_rate = cfg.get("refill_rate", 0.0)

    barrier = threading.Barrier(n_threads + 1)
    stop = threading.Event()
    lat = [array("q") for _ in range(n_threads)]
    gap = [array("q") for _ in range(n_threads)]
    allowed = [0] * n_threads
    rejected = [0] * n_threads
    errors = []

    def worker(idx):
        try:
            barrier.wait()
            deadline = time.perf_counter() + duration_s
            pcn = time.perf_counter_ns
            buf = lat[idx]
            append = buf.append
            gbuf = gap[idx]
            gappend = gbuf.append
            check = limiter.check
            prev_end = pcn()
            a = r = 0
            while not stop.is_set():
                for _ in range(32):
                    t0 = pcn()
                    ok = check(CLIENT_ID, ENDPOINT, limit, window_ms, capacity, refill_rate)[0]
                    t1 = pcn()
                    append(t1 - t0)
                    gappend(t1 - prev_end)
                    prev_end = t1
                    if ok:
                        a += 1
                    else:
                        r += 1
                if time.perf_counter() >= deadline:
                    stop.set()
                    break
            allowed[idx] = a
            rejected[idx] = r
        except Exception as exc:  # noqa: BLE001
            errors.append(repr(exc))
            try:
                stop.set()
            except Exception:
                pass

    threads = [threading.Thread(target=worker, args=(i,), daemon=True) for i in range(n_threads)]
    for t in threads:
        t.start()
    barrier.wait()
    t_start = time.perf_counter()
    for t in threads:
        t.join()
    t_end = time.perf_counter()
    if errors:
        raise RuntimeError("worker error: " + "; ".join(errors[:3]))

    elapsed = t_end - t_start
    total_ops = sum(allowed) + sum(rejected)
    pooled = array("q")
    for buf in lat:
        pooled.extend(buf)
    s = sorted(pooled)
    gpooled = array("q")
    for buf in gap:
        gpooled.extend(buf)
    gs = sorted(gpooled)
    stats = limiter.stats()
    return {
        "threads": n_threads,
        "elapsed_s": elapsed,
        "ops": total_ops,
        "throughput_ops_s": total_ops / elapsed,
        "p50_us": percentile(s, 50) / 1000.0,
        "p95_us": percentile(s, 95) / 1000.0,
        "p99_us": percentile(s, 99) / 1000.0,
        "gap_p50_us": percentile(gs, 50) / 1000.0,
        "gap_p95_us": percentile(gs, 95) / 1000.0,
        "gap_p99_us": percentile(gs, 99) / 1000.0,
        "allowed": sum(allowed),
        "rejected": sum(rejected),
        "samples": len(s),
        "stats_total_allowed": stats["total_allowed"],
        "stats_total_rejected": stats["total_rejected"],
        "stats_active_keys": stats["active_keys"],
    }


def warmup(strategy, cfg, n_threads, duration_s=0.4):
    one_run(strategy, cfg, n_threads, duration_s)


def measure(strategy, cfg, thread_counts, duration_s, runs, label):
    out = []
    for n in thread_counts:
        warmup(strategy, cfg, n)
        reps = [one_run(strategy, cfg, n, duration_s) for _ in range(runs)]
        med = {
            "threads": n,
            "throughput_ops_s": statistics.median([r["throughput_ops_s"] for r in reps]),
            "p50_us": statistics.median([r["p50_us"] for r in reps]),
            "p95_us": statistics.median([r["p95_us"] for r in reps]),
            "p99_us": statistics.median([r["p99_us"] for r in reps]),
            "gap_p50_us": statistics.median([r["gap_p50_us"] for r in reps]),
            "gap_p95_us": statistics.median([r["gap_p95_us"] for r in reps]),
            "gap_p99_us": statistics.median([r["gap_p99_us"] for r in reps]),
            "gap_p95_min": min(r["gap_p95_us"] for r in reps),
            "gap_p95_max": max(r["gap_p95_us"] for r in reps),
            "allowed": statistics.median([r["allowed"] for r in reps]),
            "rejected": statistics.median([r["rejected"] for r in reps]),
            "throughput_min": min(r["throughput_ops_s"] for r in reps),
            "throughput_max": max(r["throughput_ops_s"] for r in reps),
            "p95_min": min(r["p95_us"] for r in reps),
            "p95_max": max(r["p95_us"] for r in reps),
            "runs": [
                {k: r[k] for k in ("threads", "throughput_ops_s", "p50_us", "p95_us", "p99_us",
                                   "gap_p50_us", "gap_p95_us", "gap_p99_us",
                                   "allowed", "rejected", "samples", "elapsed_s")}
                for r in reps
            ],
        }
        consistency = all(
            r["stats_total_allowed"] == r["allowed"] and r["stats_total_rejected"] == r["rejected"]
            for r in reps
        )
        med["counters_consistent"] = consistency
        med["active_keys"] = reps[0]["stats_active_keys"]
        out.append(med)
        print(f"[{label}] threads={n:>3}  {med['throughput_ops_s']:>10,.0f} ops/s  "
              f"p50={med['p50_us']:7.2f}us  p95={med['p95_us']:8.2f}us  "
              f"gap_p95={med['gap_p95_us']:8.2f}us  "
              f"allowed={med['allowed']:>9,.0f}  rejected={med['rejected']:>9,.0f}",
              flush=True)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(HERE, "results_b.json"))
    ap.add_argument("--duration", type=float, default=2.0, help="seconds per measured run")
    ap.add_argument("--runs", type=int, default=5, help="repeats per thread count (median reported)")
    ap.add_argument("--threads", default="1,2,4,8,16,32,64")
    ap.add_argument("--policy-a-threads", default="1,8,64")
    ap.add_argument("--only", default="both", choices=["both", "b", "a"])
    args = ap.parse_args()

    thread_counts = [int(x) for x in args.threads.split(",")]
    pa_counts = [int(x) for x in args.policy_a_threads.split(",") if x.strip()]

    cpu_model = ""
    try:
        with open("/proc/cpuinfo") as fh:
            for line in fh:
                if line.startswith("model name"):
                    cpu_model = line.split(":", 1)[1].strip()
                    break
    except OSError:
        pass

    meta = {
        "repo": "https://github.com/elsayedelmandoh/rate-limiter",
        "commit": "5616062",
        "python": platform.python_version(),
        "platform": platform.platform(),
        "cpu_model": cpu_model,
        "cpu_count_os": os.cpu_count(),
        "cpu_count_available": len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else None,
        "duration_s": args.duration,
        "runs": args.runs,
        "timer_overhead_ns": timer_overhead_ns(),
        "policy_b_cfg": POLICY_B_CFG,
        "policy_a_cfg": POLICY_A_CFG,
        "key": {"client_id": CLIENT_ID, "endpoint": ENDPOINT},
        "shared_instance": True,
        "started_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }
    print(json.dumps(meta, indent=2), flush=True)

    b = measure("policy_b", POLICY_B_CFG, thread_counts, args.duration, args.runs, "B token bucket") \
        if args.only in ("both", "b") else []
    a = measure("policy_a", POLICY_A_CFG, pa_counts, args.duration, args.runs, "A sliding window") \
        if args.only in ("both", "a") else []

    payload = {"meta": meta, "series": {"policy_b": b, "policy_a": a}}
    with open(args.out, "w") as fh:
        json.dump(payload, fh, indent=2)
    print("wrote", args.out, flush=True)


if __name__ == "__main__":
    main()
