# ArbEdge

A Python sportsbook arbitrage analysis engine, developed against deterministic
recorded odds. Implementation and acceptance criteria are tracked in [ROADMAP.md](ROADMAP.md).

## Measured results

| Evidence | Workload / scope | Result |
| --- | --- | --- |
| Dense synthetic scan | 1,000 markets; 500 two-way + 500 three-way; 15 simulated books per market; 37,500 quotes; 1.8 million combinations | **145.970 ms p95**, 88.752 ms p50, 160.611 ms p99 |
| Sparse synthetic scan | Same 1,000 markets/15 books; 22,888 quotes; 359,159 available combinations | **83.897 ms p95** |
| Historical static sample | 2 three-way markets; 60 accepted quotes; 11 books overall, 10 per market, at most 9 simultaneously fresh | **104 detections → 52 episodes → 50 modeled feasible episodes** |
| Release verification | Real PostgreSQL/Redis, Compose recovery and browser tests | **396 functional tests + 8 browser checks**; hosted Quality, Compose and performance/replay passed on 3b33731 |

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

## Run the keyless historical viewer

```sh
docker compose up --build -d --wait
```

Open [ArbEdge](http://localhost:8088). The default viewer needs **no account,
API key or external data downloads**. It reads the included, attributed SharpAPI archive,
recorded July 13, 2026: 60 accepted quotes, 11 sportsbook names and two soccer
1X2 markets. The publisher describes real captured odds; event authenticity and
individual settlement rules have not been independently verified.

Use Previous, Next or the keyboard-accessible time slider to inspect 13 recorded
replay times. The initial board has 48 eligible quotes from nine books and 52
alternative book assignments. The Sportsbook prices tab shows the underlying
decimal prices; Opportunities shows paper stake breakdowns with a 0.1% stake fee.
Source assumptions and attribution are visible alongside the replay controls.

The clock stays at your selected historical time, and the URL preserves your
selection. Rows appear only after their original capture time and expire after
120 replay seconds. These are historical prices, not current betting
opportunities; the static archive cannot establish actual price survival or bets.
Selections are independent between browsers. Historical mode reads local files
and keeps immutable views in process; it does not write replay selections to
PostgreSQL or call a sportsbook provider. Live/stream modes retain durable
PostgreSQL/Redis recovery.

With Python dependencies installed, `.venv/bin/python -m uvicorn app.main:app`
also serves the historical viewer directly, without database services.

## Optional current sportsbook feed

The live configuration targets NBA pregame moneylines from **DraftKings,
FanDuel, BetMGM and BetRivers** through The Odds API. To enable it, copy
`.env.example` to `.env`, set `ARBEDGE_FEED_MODE=live` and add `ODDS_API_KEY`
privately. Then run `docker compose up -d --force-recreate api worker`.
The key never reaches the browser or Git. The read-only service does not place bets.

Actual coverage and opportunities depend on returned quotes; no arbitrage is
guaranteed. Book IDs, provider titles, team names, quote times and event start
times are preserved. Started events and stale prices are removed. Live mode
without a key shows setup instructions and zero substitute quotes. Actual live
HTTP remains unverified without a key.

A paid plan is optional: [The Odds API's free Starter plan](https://the-odds-api.com/)
currently provides 500 credits per month and still requires an account/key.
At the default one-minute cadence, a one-credit poll would spend 500 credits in
about eight hours of continuous polling. Run it only when needed or adjust the
interval to your allowance.

The default interval is 60 seconds and quote age limit is 120 seconds, configurable
in `.env`. Each poll consumes provider credits according to your subscription.
Polling pauses when credits reach zero; restart the worker after replenishing
credits. Edit `app/config/nba-us.json` for a different supported sport/book set,
using a distinct `ARBEDGE_SOURCE` when changing coverage or freshness policy.
Two-way NBA moneylines are configured as full-game including overtime; confirm
rules for your jurisdiction and any replacement sport/market before grouping.

[Provider documentation](https://the-odds-api.com/liveapi/guides/v4/) ·
[Current bookmaker IDs/availability](https://the-odds-api.com/sports-odds-data/bookmaker-apis.html)

API, worker, PostgreSQL and Redis run in Compose. PostgreSQL data persists in the
project volume; Redis is disposable. `docker compose down` stops the stack.
Standalone Compose installations can use `docker-compose` for these commands.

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

## Larger historical research archive

Milestone 7 adds a free, pinned [The Odds Gap sample week](data/historical/oddsgap/README.md)
under **CC BY-NC 4.0**, for noncommercial research with attribution. It contains
64,273 complete cross-book moneyline/half-point-total market snapshots across
15 sportsbook IDs, 503 events and 1,874 source scan timestamps. These are separate
units; quote rows and bookmaker boards do not inflate the snapshot count.
Only 26,786 snapshots across 192 events have compatible score records.

```sh
make history-fetch  # immutable free files; no key, no payment
make history-audit  # hashes, exclusions, distinct counts and outcome coverage
make roi-comparison # primary and sensitivity paper comparisons; requires fetched data
```

Raw downloads stay outside Git and Docker. [Audit JSON](artifacts/milestone-7/data-audit.json)
records coverage and limitations. The [paper ROI comparison](docs/ROI_COMPARISON.md) runs with a protocol frozen
before strategy results were inspected. `make roi-comparison` evaluates 14,171
market snapshots after score matching and a strict chronological split. The
primary later-period result is approximately 2.998% turnover ROI for both modes,
with four positions each; **no 18% improvement is established**. All scenarios,
trade ledgers, drawdowns and limitations are in the
[research results](artifacts/milestone-7/README.md). The keyless viewer continues to use
the small attributed SharpAPI archive independently.

## Wider MLB evaluation

Milestone 8 adds a separately pinned [SmartStake MLB tick archive](data/historical/smartstake/README.md)
under CC BY 4.0, matched to official MLB scores and game timing. The audit finds
461 games with usable prices and 28,035 derived minute-grid market frames across
June 30–August 7, 2026. Original quote clocks, suspensions, deletions and line
changes are preserved; grid frames are not counted as new raw observations.

```sh
make mlb-history-fetch    # about 496 MB, free; raw files stay outside Git/Docker
make mlb-history-prepare  # official identity and score/timing matching
make mlb-history-audit    # causal replay and price-only opportunity cache
make mlb-roi-comparison   # frozen development selection, validation and untouched test
```

The [frozen experiment](artifacts/milestone-8/README.md) is complete. No entry
variant qualified, so the baseline was retained. Across five prescribed
execution seeds, test Kelly turnover ROI averaged −7.084032% with only 2–3
trades per seed; one modeled full-cost failure drives the negative mean. This
does not establish an improvement or actual achievable returns. The complete
report includes all variants and seed results. A compact attributed input
reproduces it without downloading the raw archive:

```sh
.venv/bin/python -m pytest tests/test_mlb_evidence.py -q
```

## Loss investigation and positive retrospective replay

Milestone 9 explains the negative sparse result and tests a separately frozen
24-hour pregame replay on the larger archive. With unchanged fees and execution
assumptions, original Kelly averages **+1.117093% net turnover ROI** across all
105 prescribed seeds, with 25–27 trades per run. Twenty-six scenarios still lose
money. The original five seeds average +1.438271% on this expanded whole period,
including losing seed 401. This does not replace the earlier −7.084032% result.

On the same original 204-game period and 105 seeds, the expanded window returns
+0.928063% versus −0.194696% for the original window. Uncertainty is wide and
this remains retrospective. The opt-in smaller-stake retry averages +0.998344%, so it does not improve
controlled ROI and is not promoted. Extra earlier quotes on inspected games are
retrospective research, not independent confirmation or live profits. See the
[loss diagnosis and complete comparison](artifacts/milestone-9/README.md),
[summary](artifacts/milestone-9/expanded-summary.json) and
[all seed/trade results](artifacts/milestone-9/expanded-comparison.json.gz).

```sh
make roi-loss-diagnosis
make expanded-history   # pinned raw files and original prepared mapping required
make expanded-roi       # full compressed comparison, all 105 seeds retained
.venv/bin/python -m pytest tests/test_expanded_evidence.py -q
```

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
Actual coverage is determined by the returned quotes. The 15-book latency measurement uses synthetic workloads; historical and live coverage are reported independently.

Provider review on December 4, 2026 found quota headers and market/region-based
credits. Historical snapshots require a paid plan and have five-minute cadence
from September 2022. Raw data redistribution is restricted, while analytical
applications and derived values are permitted. Public fixtures use original
synthetic data. [API documentation](https://the-odds-api.com/liveapi/guides/v4/),
[market coverage](https://the-odds-api.com/sports-odds-data/betting-markets.html),
[provider terms](https://the-odds-api.com/terms-and-conditions.html)

The live adapter is covered by mocked HTTP tests. A real provider request requires your key and is reported separately from those tests.

### Replay and polling commands

```sh
.venv/bin/python -m app.ingest replay snapshot-1.json snapshot-2.json
.venv/bin/python -m app.ingest --max-age-seconds 30 replay snapshot-1.json
.venv/bin/python -m app.ingest live live-config.json --polls 3 --interval-seconds 10
```

Live polling reads `ODDS_API_KEY` from the environment. The shipped configuration is `app/config/nba-us.json` and contains actual provider
bookmaker IDs and display labels. It can also be used directly:

```sh
.venv/bin/python -m app.ingest --scan --max-age-seconds 120 live app/config/nba-us.json --polls 1
```

Export your key privately in the shell before using the standalone CLI. The HTTP adapter uses the `x-api-key` header.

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

## Isolated stack acceptance

Stream regression tests use synthetic fixtures on a separate Compose project and
port 8089. A separate read-only archive service on port 8090 verifies the real
historical viewer without credentials.
They never fetch or relabel synthetic data as live sportsbook quotes.

```sh
export COMPOSE_FILE=compose.yaml:compose.test.yaml
export COMPOSE_PROJECT_NAME=arbedge-acceptance
export ARBEDGE_TEST_APP_URL=http://127.0.0.1:8089
export ARBEDGE_ARCHIVE_APP_URL=http://127.0.0.1:8090
docker compose up --build -d --wait
.venv/bin/python tests/compose_acceptance.py
.venv/bin/python tests/compose_recovery.py
.venv/bin/python -m pytest tests/test_dashboard.py tests/test_archive_dashboard.py -q
docker compose down
unset COMPOSE_FILE COMPOSE_PROJECT_NAME ARBEDGE_TEST_APP_URL ARBEDGE_ARCHIVE_APP_URL
```

The override requires Compose 2.24.4+ for port replacement. Install Chromium for
browser checks with `.venv/bin/python -m playwright install chromium`. The
recovery check stops/restarts only the selected acceptance project. Set
`ARBEDGE_COMPOSE_COMMAND="docker-compose"` for standalone Compose installations.
Hosted CI runs real PostgreSQL/Redis, replay-to-WebSocket, browser and restart
recovery checks without a provider key. Actual HTTP coverage requires your key
and is recorded separately.

The opportunity panel shows an illustrative 100-unit paper stake preview.
Pass `--paper-config` to the worker for persistent simulated reservations. Fees,
limits and execution assumptions remain explicit; the service does not place bets.
