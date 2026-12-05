"""Reproducible full-boundary scan timing, separate from pytest microbenchmarks."""

import argparse
import gc
import hashlib
import json
import os
import platform
import resource
import subprocess
import sys
import tracemalloc
from pathlib import Path
from time import perf_counter_ns

import numpy as np

from app.detection import scan
from app.workloads import coverage, fixture_hash, workload


def command(*args: str) -> str:
    try:
        return subprocess.check_output(args, text=True, stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.CalledProcessError):
        return "unavailable"


def source_hash() -> str:
    digest = hashlib.sha256()
    for path in sorted(Path("app").rglob("*.py")):
        digest.update(str(path).encode() + b"\0" + path.read_bytes() + b"\0")
    digest.update(Path("requirements.lock").read_bytes())
    return digest.hexdigest()


def environment() -> dict:
    if sys.platform == "darwin":
        memory = command("sysctl", "-n", "hw.memsize")
        memory = int(memory) if memory.isdigit() else memory
        cpu = command("sysctl", "-n", "machdep.cpu.brand_string")
    else:
        pages, size = command("getconf", "_PHYS_PAGES"), command("getconf", "PAGE_SIZE")
        memory = int(pages) * int(size) if pages.isdigit() and size.isdigit() else "unavailable"
        cpu = platform.processor()
        if not cpu and Path("/proc/cpuinfo").exists():
            cpu = next((line.split(":", 1)[1].strip() for line in Path("/proc/cpuinfo").read_text().splitlines()
                        if line.startswith("model name")), "unavailable")
    return {
        "base_revision": command("git", "rev-parse", "HEAD"),
        "worktree_status": command("git", "status", "--porcelain"),
        "python_source_and_lock_sha256": source_hash(),
        "python": sys.version, "numpy": np.__version__, "platform": platform.platform(),
        "machine": platform.machine(), "logical_cpus": os.cpu_count(),
        "cpu": cpu, "memory_bytes": memory,
        "gc_enabled": gc.isenabled(),
    }


def percentiles(values: list[float]) -> dict:
    return {key: float(np.percentile(values, p)) for key, p in (("p50", 50), ("p95", 95), ("p99", 99))}


def measure(*, warmup: int, repetitions: int, groups: int = 1000) -> dict:
    if warmup < 0 or repetitions < 1:
        raise ValueError("Warmup must be nonnegative and repetitions positive")
    runs = {}
    for name, sparse in (("dense", False), ("sparse", True)):
        snapshot = workload(sparse=sparse, groups=groups)
        for _ in range(warmup):
            scan(snapshot, at=snapshot.captured_at)
        timings = []
        for _ in range(repetitions):
            start = perf_counter_ns()
            result = scan(snapshot, at=snapshot.captured_at)
            timings.append((perf_counter_ns() - start) / 1_000_000)
        digest = hashlib.sha256("\n".join(c.model_dump_json() for c in result).encode()).hexdigest()
        count = len(result)
        del result
        gc.collect()
        tracemalloc.start()
        traced_result = scan(snapshot, at=snapshot.captured_at)
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        assert len(traced_result) == count
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        runs[name] = {
            "fixture_sha256": fixture_hash(snapshot),
            "coverage": coverage(snapshot), "candidates": count, "output_sha256": digest,
            "milliseconds": percentiles(timings), "individual_milliseconds": timings,
            "peak_scan_traced_bytes": peak,
            "process_rss_high_water_bytes": rss if sys.platform == "darwin" else rss * 1024,
        }
        print(f"{name}: {count} candidates; p95={runs[name]['milliseconds']['p95']:.3f} ms", file=sys.stderr)
    release = groups == 1000 and warmup >= 20 and repetitions >= 200
    return {
        "schema_version": 1, "environment": environment(),
        "config": {"warmup": warmup, "repetitions": repetitions, "groups": groups,
                   "batch_size": 32768, "max_age_seconds": 60, "clock": "perf_counter_ns",
                   "boundary": "normalized Snapshot -> all ranked Candidate objects",
                   "rss_scope": "process lifetime including inputs, warmups and earlier workloads",
                   "traced_scope": "separate untimed scan; excludes preexisting input objects"},
        "release_protocol": release,
        "target_met": release and all(r["milliseconds"]["p95"] < 200 for r in runs.values()),
        "workloads": runs,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--warmup", type=int, default=20)
    parser.add_argument("--repetitions", type=int, default=200)
    parser.add_argument("--groups", type=int, default=1000)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = measure(warmup=args.warmup, repetitions=args.repetitions, groups=args.groups)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
