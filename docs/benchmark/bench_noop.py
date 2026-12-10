#!/usr/bin/env python3
"""Control run for bench_rate_limiter.py: same thread harness, but the timed call is an
empty function. Establishes this machine's ceiling for 'threads calling a function as fast
as they can', so the limiter's own cost can be separated from threading overhead."""
import json, math, os, statistics, sys, threading, time
from array import array


def percentile(sv, p):
    if not sv:
        return float("nan")
    k = max(1, math.ceil(p / 100.0 * len(sv)))
    return sv[min(k, len(sv)) - 1]


def noop(*a, **k):
    return (True, 0, 0)


def one_run(fn, n_threads, duration_s):
    barrier = threading.Barrier(n_threads + 1)
    stop = threading.Event()
    lat = [array("q") for _ in range(n_threads)]
    gap = [array("q") for _ in range(n_threads)]
    counts = [0] * n_threads

    def worker(idx):
        barrier.wait()
        deadline = time.perf_counter() + duration_s
        pcn = time.perf_counter_ns
        buf, gbuf = lat[idx], gap[idx]
        append, gappend = buf.append, gbuf.append
        prev_end = pcn()
        c = 0
        while not stop.is_set():
            for _ in range(32):
                t0 = pcn()
                fn("client-1", "/v1/completions", 1, 1, 1, 0.0)
                t1 = pcn()
                append(t1 - t0)
                gappend(t1 - prev_end)
                prev_end = t1
                c += 1
            if time.perf_counter() >= deadline:
                stop.set()
                break
        counts[idx] = c

    ts = [threading.Thread(target=worker, args=(i,), daemon=True) for i in range(n_threads)]
    for t in ts:
        t.start()
    barrier.wait()
    t0 = time.perf_counter()
    for t in ts:
        t.join()
    elapsed = time.perf_counter() - t0
    pooled = array("q")
    for b in lat:
        pooled.extend(b)
    gpooled = array("q")
    for b in gap:
        gpooled.extend(b)
    s, gs = sorted(pooled), sorted(gpooled)
    return {"threads": n_threads, "throughput_ops_s": sum(counts) / elapsed,
            "p50_us": percentile(s, 50) / 1000.0, "p95_us": percentile(s, 95) / 1000.0,
            "gap_p50_us": percentile(gs, 50) / 1000.0, "gap_p95_us": percentile(gs, 95) / 1000.0}


def main():
    out = {}
    for n in (1, 2, 4, 8, 16, 32, 64):
        one_run(noop, n, 0.4)
        reps = [one_run(noop, n, 1.5) for _ in range(3)]
        med = {k: statistics.median([r[k] for r in reps]) for k in reps[0]}
        med["threads"] = n
        out[n] = med
        print(f"[noop control] threads={n:>3}  {med['throughput_ops_s']:>10,.0f} ops/s  "
              f"p50={med['p50_us']:6.2f}us  p95={med['p95_us']:7.2f}us  "
              f"gap_p95={med['gap_p95_us']:7.2f}us", flush=True)
    dest = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results_noop.json")
    json.dump({str(k): v for k, v in out.items()}, open(dest, "w"), indent=2)
    print("wrote", dest)


if __name__ == "__main__":
    main()
