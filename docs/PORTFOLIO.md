# ArbEdge portfolio statement

Built a NumPy-vectorized arbitrage engine for two-way and three-way markets,
scanning 1,000 markets across 15 **simulated** sportsbooks at **146 ms p95 on
Apple M3**; added constrained SciPy paper allocation and chronological historical
replay.

The complete scan measurement includes compatible-market grouping, quote
eligibility/duplicate checks, bounded combination enumeration, exact Decimal
confirmation, candidate objects and deterministic ranking. The dense workload
contains 37,500 quotes and 1.8 million combinations, with 718 returned candidates.
The frozen sparse workload returns 396 candidates at 83.897 ms p95. Both use
20 warmups and 200 measured iterations; the reference implementation is 83976fb.
[Machine-readable timing](../artifacts/milestone-5/benchmark.json)

The separate small historical experiment uses an attributed CC BY 4.0 SharpAPI
static board: 60 accepted quotes, two three-way markets, 11 books overall and ten
per market. It reports 104 raw detections, 52 book-assignment episodes and 50
modeled feasible episodes. These are paper analyses under stated freshness,
limit, cost and execution assumptions. One capture per book cannot demonstrate
actual arb duration, bet acceptance or realized investment returns.
[Historical results](../artifacts/milestone-5/backtest.json) ·
[Provenance and limitations](../data/historical/sharpapi/README.md)

PostgreSQL preserves snapshots, cursor and paper-exposure checkpoints. Redis is
a disposable cache; FastAPI sends initial state, sequenced WebSocket updates,
expirations and resyncs to the dark opportunity dashboard. The release verifies
347 functional tests and four hosted browser checks, including real service
recovery. The [54-second demo](../artifacts/milestone-6/arbedge-demo.mp4) shows
actual fictional replay footage and identifies measured workload types.

Reproduce with the [README quickstart](../README.md),
[measurement protocol](MEASUREMENTS.md), and [Remotion source](../app/video/README.md).
Do not shorten the performance bullet into a claim of 15 real live sportsbooks,
sub-200 ms provider-to-client delivery, risk-free profit or real trading returns.
