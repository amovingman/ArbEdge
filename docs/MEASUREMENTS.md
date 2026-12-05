# ArbEdge measurement protocol

## Seeded scan workloads (version 1)

`python -m app.workloads` regenerates the frozen manifest in
`tests/fixtures/benchmark-workloads.json`. SHA-256 covers the exact UTF-8
`Snapshot.model_dump_json()` bytes, including shuffled quote order. Inputs are
original CC0 synthetic prices, not historical bookmaker observations.

Both workloads contain 1,000 unique events/markets: 500 two-way and 500 three-way,
with 15 distinct fictional books in every market. A seeded Python PRNG generates
nonuniform outcome weights, independent book perturbations of ±3%, and book
margins of 2–8%. Every twentieth market has explicit 2% cross-book dislocations.
The second workload removes 65% of non-anchor outcome quotes using a separate
seed, preserving each book and the shared dense prices. Dense has 37,500 quotes
and 1,800,000 available combinations; sparse has 22,888 quotes and 359,159
available combinations. Each workload visits 1,800,000 broadcast tensor cells, including missing-leg masks in the sparse case. The sparse available-combination count includes only fully present assignments. The manifest reports every market separately.

Scan configuration: `at=2026-01-01T00:00:00Z`, quote age ≤60 seconds, broadcast
batch size 32,768, strict implied sum below `1 - 1e-12`, Decimal confirmation at
50 digits. The detector returns **all** qualifying combinations with original
quote objects and deterministic ranking. No top-k pruning or precomputed scan
results. Workload generation/validation occurs before scan timing. Optimization
is outside the scan boundary; when measured separately it uses SciPy HiGHS LP,
then MILP with zero relative gap, 10-second limit, 100-unit budget and 0.01-unit
increments with exact post-validation.

Release protocol: ≥20 warmups, ≥200 timed scans per workload, `perf_counter_ns`,
normal Python GC behavior. Include duplicate validation, freshness filtering,
grouping, probability conversion, bounded vector enumeration, exact candidate
confirmation, object materialization and ranking. Separately traced memory scans
must not contaminate timing. Record individual timings, p50/p95/p99, retained
output count/hash, peak traced allocations and process RSS high-water mark,
hardware/OS/Python/NumPy, base Git revision, source-tree hash and worktree status.
The <200 ms target applies to p95 of this complete boundary on the recorded
reference machine. Hosted performance CI checks correctness and a short run;
it does not enforce a hardware-dependent release threshold.

Provider, durable persistence, stake optimization, and WebSocket delivery need
separate labeled measurements. Do not add mocked provider timings to a live
network claim. Historical coverage and results must be reported separately from
these 15-book synthetic performance workloads.

## Reference scan result

Measured on Apple M3, 8 logical CPUs, 8 GiB RAM, macOS 15.6.1, Python 3.12.8, NumPy 2.5.5. `artifacts/milestone-5/benchmark.json` records a clean worktree at published implementation `83976fb3e2dc2087694df7ab897e1256bf106010` and Python-source/lock hash `13abdc1c6721e9e4eba1ec6abcf9de9f369a859b33967d9e690b917eede91bf6`. Timing does not include I/O, solver, cache or transport.

| Workload | p50 ms | p95 ms | p99 ms | Candidates | Traced peak bytes |
| --- | ---: | ---: | ---: | ---: | ---: |
| dense | 88.752 | 145.970 | 160.611 | 718 | 6119788 |
| sparse | 55.965 | 83.897 | 96.573 | 396 | 4617210 |

Separate local component probes used 20 warmups and 200 repetitions on the fictional 14-quote demo. Recorded-file provider p95 0.074 ms; PostgreSQL transactional publish p95 13.851 ms; one-candidate LP/MILP allocation p95 31.806 ms; local WebSocket connection-to-initial-snapshot p95 8.777 ms. The socket server was the Milestone 4 Compose image; PostgreSQL ran in the isolated local Colima VM. These are separate boundaries, not an end-to-end sum or live HTTP measurement.

## Historical replay result

The unchanged, attributed [SharpAPI static sample](../data/historical/sharpapi/README.md)
is pinned by upstream revision and file hash. Replay configuration is in
`data/historical/sharpapi/replay-config.json`; complete scans, observations,
episodes, selections, assumptions and distributions are in
`artifacts/milestone-5/backtest.json`.

The run accepts 60 of 6,132 raw rows: two three-way markets, ten books per market,
and eleven unique sportsbooks across the archive. At most nine books are
simultaneously fresh at a scan. The 13 minute-grid scans yield **104 raw
detections, 52 unique book-assignment episodes and 50 modeled feasible episodes**.
Every emitted raw detection is stake-feasible under the illustrative costs;
two episodes fail the additional binary execution expected-profit criterion.
Raw theoretical return percent ranges from 0.409% to 8.208%, median 5.207%,
p95 7.750%. These are candidate observations, not realized returns.

All 52 episodes have a 60-second first-to-last **model scan** span. The source
provides a single capture per book, not a recurring sampled feed. A carried
price surviving two grid scans says nothing about its actual lifetime or
acceptance. Quote update timestamps, real limits, settlement-rule verification,
execution success rates and settled outcomes are unavailable. Explicit defaults
and these limitations travel with the machine-readable result. No overlapping
candidate profits are summed into a fictitious portfolio return.

## Reproduce from the repository root

Install the pinned requirements into Python 3.12 using the README development
instructions, then run:

```sh
make release-benchmark
make backtest
make performance-smoke
python -m app.workloads > /tmp/arbedge-workloads.json
cmp /tmp/arbedge-workloads.json tests/fixtures/benchmark-workloads.json
```

The first two commands write complete JSON into `artifacts/milestone-5`. The
short smoke command writes to `artifacts/performance-smoke`, verifies the scalar
oracle/market boundaries, frozen input hashes/counts, no-lookahead replay,
episode deduplication and deterministic historical CLI results. The hosted
`Performance and historical replay` workflow uploads those two short-run JSON
files. It deliberately has no strict wall-clock pass/fail assertion. A short
run always sets `release_protocol=false` and `target_met=false`.

After bringing up the local Compose stack and a dedicated test database:

```sh
export ARBEDGE_TEST_DATABASE_URL=postgresql://arbedge:arbedge-local@127.0.0.1:55434/arbedge
make component-latencies
```

The DSN above is an example for the isolated reference-machine test PostgreSQL
container, not a port published by the default Compose stack. Supply your own
reachable dedicated test DSN. The probe creates a unique source and cleans up
only that source's rows. `python -m app.latencies --ws-url ... --output ...`
selects another running socket server. The default is localhost:8088.

Git metadata names the base revision and worktree status at measurement time.
The SHA-256 of all `app/**/*.py` paths/bytes plus `requirements.lock` identifies
the measured Python implementation even when an item commit subsequently adds
its result JSON. A final clean-revision reference run is recorded with release
acceptance. Changing unrelated documentation cannot turn short hosted timings
into release evidence. Timing variation between runs is expected; raw samples
and percentiles remain available.

Evidence supports the scoped statement: **“Vectorized two/three-way scan across
15 simulated sportsbooks and 1,000 markets, measured p95 below 200 ms on Apple
M3.”** Historical replay counts describe the separate small attributed static
sample. No claim of 15-book real-time provider coverage, accepted bets or realized
profit follows from these measurements.
