# ArbEdge

A Python sportsbook arbitrage analysis engine, developed against deterministic
recorded odds. Implementation and acceptance criteria are tracked in [ROADMAP.md](ROADMAP.md).

## Watch the demo

[![ArbEdge demo: inspect a three-way paper stake allocation](artifacts/milestone-6/frames/element-0600.png)](artifacts/milestone-6/arbedge-demo.mp4)

[Watch or download the 54-second 1080p MP4](artifacts/milestone-6/arbedge-demo.mp4).
The video shows the real fictional replay dashboard, one three-way allocation,
the measured synthetic workload, and the separate historical backtest.
[Storyboard](artifacts/milestone-6/storyboard.md) · [Review](artifacts/milestone-6/review.md) ·
[Editable Remotion source](app/video/README.md)

## Measured results

| Evidence | Workload / scope | Result |
| --- | --- | --- |
| Dense synthetic scan | 1,000 markets; 500 two-way + 500 three-way; 15 simulated books per market; 37,500 quotes; 1.8 million combinations | **145.970 ms p95**, 88.752 ms p50, 160.611 ms p99 |
| Sparse synthetic scan | Same 1,000 markets/15 books; 22,888 quotes; 359,159 available combinations | **83.897 ms p95** |
| Historical static sample | 2 three-way markets; 60 accepted quotes; 11 books overall, 10 per market, at most 9 simultaneously fresh | **104 detections → 52 episodes → 50 modeled feasible episodes** |
| Release verification | Real PostgreSQL/Redis, Compose recovery and hosted browser tests | **347 functional tests + 4 browser checks**, plus performance/replay and full-video render CI |

Timing uses a clean release revision on Apple M3, 20 warmups and 200 timed
iterations per workload. It includes grouping, enumeration, filtering,
materialization and ranking. It excludes provider I/O, persistence, stake solving
and transport, which have separate probes. The 15 books are simulated.
Historical feasibility uses stated paper costs/execution assumptions; the static
sample cannot establish actual arb lifetimes, accepted bets or realized returns.

[Benchmark JSON](artifacts/milestone-5/benchmark.json) ·
[Backtest JSON](artifacts/milestone-5/backtest.json) ·
[Methodology and commands](docs/MEASUREMENTS.md) ·
[Data provenance](data/historical/sharpapi/README.md) ·
[Portfolio statement](docs/PORTFOLIO.md)

## Run the dashboard

```sh
docker compose up --build -d --wait
```

Open [ArbEdge](http://localhost:8088). The default stack runs the API, recorded
replay worker, PostgreSQL, and Redis. Events and books in this demo are fictional.
The dashboard uses actual detector and optimizer results from that replay.
The API binds to localhost. PostgreSQL data persists in the project's Compose
volume, and Redis is disposable.

`docker compose down` stops the stack. Installations with standalone Compose
can use `docker-compose` for the same commands.

## Development

Install Python 3.12, then run from the repository root.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.lock
make smoke
make test
.venv/bin/python -m uvicorn app.main:app --reload
```

The health endpoint is available at `/health` and API documentation at `/docs`.
The lockfile pins application and development dependencies.

## Benchmark and historical replay

```sh
make release-benchmark   # 20 warmups + 200 measured full scans per workload
make backtest            # pinned historical data, no credentials or downloads
make performance-smoke   # correctness + short diagnostic benchmark
```

The reference Apple M3 run measures the complete normalized-input-to-ranked-output
boundary across 1,000 markets and 15 simulated books per market. Raw timings,
fixture/output hashes, memory, hardware and source revision/hash are recorded in
[benchmark.json](artifacts/milestone-5/benchmark.json).
[Measurement methodology](docs/MEASUREMENTS.md) documents timing boundaries and
the separate component probes. `make benchmark` retains the tiny development
microbenchmarks. Hosted performance CI uploads short-run evidence without a
hardware-dependent latency gate.

The attributed historical static sample covers **11 books overall, 10 per market,
two three-way markets**. Replay finds **104 raw detections, 52 unique assignment
episodes and 50 modeled feasible episodes** under explicit costs, freshness and
execution assumptions. [Backtest result](artifacts/milestone-5/backtest.json) and
[data provenance/limitations](data/historical/sharpapi/README.md) record exclusions
and per-scan coverage. Static captures cannot establish real arb lifetimes or
realized returns. Overlapping candidates are alternative paper allocations.

## Replay smoke

`make smoke` loads `tests/fixtures/pregame.json`, validates the versioned quote
contracts, compares all nine synthetic scenarios with their expected counts,
and runs the functional tests. The fixture uses fictional books and events,
with provenance and its CC0 dedication in `tests/fixtures/README.md`.

The scalar reference evaluator supports these small correctness fixtures.
The NumPy detector is checked against the scalar oracle in every fixture.
Quote schema and round-trip tests also run
through `make test`.

## Ingestion sources

`RecordedSource(paths)` reads version-1 snapshot JSON files in the supplied order.
`OddsAPISource(config, api_key=..., client=...)` returns the same `Snapshot`
contract. The caller owns the HTTP client. HTTP requests have a configurable
timeout. API keys travel in a header.

The optional provider implementation targets The Odds API's pregame `h2h`
endpoint, including soccer's draw. It filters selected books, excludes started
events, and requires explicit period, settlement rules, and outcome count for
each configured book. Verify those rules for the selected sport and books.
Actual coverage is determined by the returned quotes. The 15-book latency measurement uses synthetic workloads; historical and live
coverage are reported independently.

Provider review on December 4, 2026 found quota headers and market/region-based
credits. Historical snapshots require a paid plan and have five-minute cadence
from September 2022. Raw data redistribution is restricted, while analytical
applications and derived values are permitted. Public fixtures use original
synthetic data. [API documentation](https://the-odds-api.com/liveapi/guides/v4/),
[market coverage](https://the-odds-api.com/sports-odds-data/betting-markets.html),
[provider terms](https://the-odds-api.com/terms-and-conditions.html)

Both sources are verified with local files and mocked HTTP responses.

### Replay and polling commands

```sh
.venv/bin/python -m app.ingest replay snapshot-1.json snapshot-2.json
.venv/bin/python -m app.ingest --max-age-seconds 30 replay snapshot-1.json
.venv/bin/python -m app.ingest live live-config.json --polls 3 --interval-seconds 10
```

Live polling reads `ODDS_API_KEY` from the environment. A configuration has this
shape. Replace the fictional sport/book values and confirm settlement rules
before using live data.

```json
{
  "sport_key": "soccer_test",
  "books": {
    "book-a": {
      "period": "regulation",
      "settlement_rules": "regulation_only",
      "outcomes": 3
    }
  },
  "timeout_seconds": 10
}
```

Each output line includes a normalized `snapshot`, sportsbook and market counts,
and implied probabilities in quote order. Save the `snapshot` field as a JSON
file to replay it through the recorded source.

Current state belongs to one configured source coverage. Every successful poll
is a full snapshot, so missing legs are removed. A failed poll preserves the
prior state, whose quotes still expire as the clock advances. Suspensions and
quote versions prevent delayed older prices from becoming current again.
Duplicate snapshot IDs are idempotent, and conflicting ID reuse fails atomically.
The standalone ingestion command holds state in memory. The worker persists ingestion checkpoints and exposure in PostgreSQL.

Polling retries transport failures, 429s, and server errors up to three attempts
by default. It respects numeric or HTTP-date `Retry-After` values within the
configured delay budget. Longer waits return an error so the caller can
reschedule. Exhausted credits and permanent HTTP errors stop retries. The CLI
also stops after a successful response reports zero credits.

## Arbitrage scanning

```sh
.venv/bin/python -m app.ingest --scan replay snapshot-1.json snapshot-2.json
.venv/bin/python -m app.ingest --scan --batch-size 4096 live live-config.json
```

The optional `candidates` array is ranked by increasing implied-probability sum,
which is equivalent to decreasing theoretical return. Ties use canonical market
identity followed by sportsbook IDs in canonical outcome order. Every qualifying
combination remains available for the stake allocator.

A candidate requires `sum(1 / decimal_odds) < 1 - 1e-12`. The tolerance is
absolute on the probability sum. Float64 broadcasting forms the shortlist with
an eight-epsilon error allowance, and 50-digit Decimal arithmetic confirms each
candidate. Theoretical pre-cost return is `1 / implied_sum - 1`. Original quotes,
prices, sportsbooks, and timestamps remain attached to each leg.

`--batch-size` bounds the number of combinations in each broadcast tensor.
Output memory scales with the number of qualifying combinations. Missing legs,
expired or suspended quotes, and observations unavailable at acquisition time
are excluded. Duplicate quote identities are rejected. Market identity includes
period, settlement rules, and line, so incompatible outcomes stay in separate
groups. All book assignments are enumerated, including multiple legs at a
single sportsbook. Milestone 3 applies aggregate sportsbook limits.

The scanner also has a Python entry point, `app.detection.scan(snapshot, at=...)`.
Its scalar counterpart is `app.reference.enumerate_arbitrage`.

## Paper stake optimization

`app.staking.optimize_continuous(candidate, request)` uses SciPy `linprog` to
maximize the minimum net profit across the candidate's outcomes. Stake bounds,
total cost budget, and aggregate sportsbook stake caps are enforced. Commission
applies to the winning leg's profit. Stake fees apply to all stakes upfront.

`app.staking.allocate(candidate, request)` refines that solution with integer
stake units using SciPy `milp`. This can find a valid increment allocation when
simple independent rounding would fail. Every outcome profit, increment, and
limit is then checked with Decimal arithmetic. A plan becomes `actionable` in
paper simulation only when all outcomes have positive modeled profit. Other
results carry explicit `no_profit`, `infeasible`, or `solver_error` status.
[LP reference](https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.linprog.html),
[integer optimization reference](https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.milp.html)

Requests specify a cost budget, `books` keyed by sportsbook ID, and optional
`legs` keyed by outcome ID. Book terms include `min_stake`, `max_stake`,
`max_total_stake`, `stake_increment`, `commission_rate`, and `stake_fee_rate`.
Defaults are zero minima and fees, a 0.01 increment, and caps bounded by the
request budget. Every default assumption is listed in the plan along with the
terms used. Amounts share one configured currency, and fees use the specified
rates without an additional settlement-rounding model.

`select_allocation(candidates, request)` tries ranked candidates until an
actionable allocation is found and retains the attempt results.

### Bankroll policy and paper sessions

```sh
.venv/bin/python -m app.ingest --paper-config paper.json replay snapshot-1.json snapshot-2.json
.venv/bin/python -m app.ingest --paper-config paper.json live live-config.json --polls 3
```

A paper configuration can use this illustrative model and policy.

```json
{
  "policy": {
    "bankroll": "1000",
    "execution": {
      "success_probability": "0.999",
      "failure_loss_fraction": "1"
    },
    "mode": "fractional_kelly",
    "kelly_fraction": "0.25",
    "fixed_fraction": "0.01",
    "per_event_fraction": "0.02",
    "aggregate_fraction": "0.10"
  },
  "books": {},
  "legs": {}
}
```

The execution model is binary. Complete execution earns the allocation's
worst-case net return `r`. Execution failure loses fraction `L` of committed
cost, with supplied success probability `p`. Full Kelly sizing clamps
`(p*r - (1-p)*L) / (r*L)` to [0, 1], then applies `kelly_fraction`.
Zero-loss boundaries are handled explicitly. Missing execution inputs produce
zero new exposure.

Each decision includes the fixed-fraction comparison budget. Setting `mode`
to `fixed_fraction` selects that policy. Both targets deduct existing event
exposure and obey event, aggregate, available-bankroll, and sportsbook caps.
The realized modeled return after stake increments is used to recheck the
risk budget before acceptance. All execution inputs and default book-term
assumptions accompany the output.

Selection follows detector rank and accepts one candidate per event per
evaluation. Failed candidates remain in the attempt log so lower-ranked
combinations can be considered. `PaperSession` reserves exposure across polls
and returns the original receipt for duplicate snapshot IDs. Output snapshot
IDs identify repeated receipts.

Session exposure is held in memory. Seed `existing_event_exposure` with committed
cost by event and `existing_book_stakes` with principal by sportsbook when
continuing a prior session. Reservations remain active for the session.
The persistent worker stores ingestion and paper exposure checkpoints in PostgreSQL with each committed snapshot. The sample execution probabilities above
are illustrative configuration values.

## Persistent opportunity service

PostgreSQL records each source snapshot, ingestion watermark checkpoint, replay
cursor, paper exposure checkpoint, and stream revision in one transaction.
Duplicate snapshot IDs are idempotent. Conflicting content and regressing
cursors are rejected. Expirations create durable revisions without releasing
paper reservations.

Redis caches the latest normalized odds and opportunity view with an expiry.
The durable revision is checked before a cache view is used. Cache misses and
Redis outages rebuild from PostgreSQL. Late cache writes cannot overwrite a
newer revision.

`GET /api/opportunities` returns the current view. `GET /api/history` lists
revision summaries with `limit` and `before` pagination. `GET /api/health`
reports PostgreSQL, Redis, and source freshness. `GET /health` remains the
process liveness endpoint.

`/ws/opportunities` starts with a complete snapshot, then sends numbered deltas
with upserts and removed IDs. A skipped revision, reconnect, or client
`{"type":"resync"}` request receives a complete snapshot. Heartbeats carry
source age. Redis failures preserve PostgreSQL delivery, and a database
interruption reports an unavailable state until recovery.

Integration tests run with `ARBEDGE_TEST_DATABASE_URL` and
`ARBEDGE_TEST_REDIS_URL`. The hosted Quality workflow supplies both services.

## Stack acceptance

```sh
.venv/bin/python tests/compose_acceptance.py
.venv/bin/python tests/compose_recovery.py
ARBEDGE_TEST_APP_URL=http://localhost:8088 .venv/bin/python -m pytest tests/test_dashboard.py -q
```

Install Chromium for the browser checks with
`.venv/bin/python -m playwright install chromium`.
The recovery check temporarily stops only this Compose project's services,
then starts them again. Set `ARBEDGE_COMPOSE_COMMAND="docker-compose"` when using
standalone Compose. The Compose Actions workflow runs container integration,
replay-to-WebSocket, browser, and real service recovery checks, and uploads
screenshots and machine-readable acceptance results.

The default worker publishes a synthetic snapshot every eight seconds, with a
12-second freshness window. Its cursor and ingestion/paper checkpoints resume
after restart. Standalone worker modes also accept recorded snapshot paths or
a live configuration through `python -m app.worker --help`. Use a distinct
`ARBEDGE_SOURCE` for a different recording or freshness policy, and configure
the API with the same source name.

The opportunity panel shows an illustrative 100-unit cost-budget preview.
Paper reservations use a supplied paper policy. Pass `--paper-config` to the
worker to persist those reservations. Default fee and limit assumptions are
shown with the stake preview.

## Dashboard screenshots and demo editing

[Desktop opportunity monitor](app/video/public/capture/three-way.png),
[two-way inspection](app/video/public/capture/two-way.png),
[snapshot history](app/video/public/capture/history.png), and
[mobile acceptance](artifacts/milestone-4/mobile.png) show actual fictional replay
output. The demo's figures come from the linked measurement artifacts.

The published video is pinned to the committed Milestone 5 measurement artifacts.
To compare a new measurement without replacing that baseline, pass a different
`--output` path to the benchmark/backtest CLI. Replacing the baseline requires
reviewing the data overlays, authored narration and reference checks before
rendering a new demo.

With Node 24 installed:

```sh
make demo-setup
make demo-check
make demo-preview
make demo-render
```

The final command writes `artifacts/milestone-6/arbedge-demo.mp4`. Remotion downloads
its supported render browser as needed. [Video source instructions](app/video/README.md)
cover licensing, footage recapture, local narration regeneration and editable
versus evidence-driven layers. The hosted Demo video workflow renders the entire
54-second composition and uploads a downloadable 1080p MP4 artifact.

Hosted release evidence: [Quality](https://github.com/amovingman/ArbEdge/actions/runs/47465520198), [Compose](https://github.com/amovingman/ArbEdge/actions/runs/47465520208), [Performance/replay](https://github.com/amovingman/ArbEdge/actions/runs/47465520259), and [full video render](https://github.com/amovingman/ArbEdge/actions/runs/47465520296). The [hosted video artifact](https://github.com/amovingman/ArbEdge/actions/runs/47465520296/artifacts/15910080400) is downloadable from the render run.
