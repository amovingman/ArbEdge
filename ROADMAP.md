# ArbEdge roadmap

ArbEdge is a sportsbook odds analysis engine for detecting two-way and three-way arbitrage, modeling stake allocations, and replaying historical odds. The portfolio target is a reproducible **p95 scan time below 200 ms** on a defined workload covering **15 sportsbooks**, alongside a historical backtest that reports the opportunities actually observed.

**Status as of December 4, 2026.** Milestones 0–5 remain verified. The user retired Milestone 6's video, which has been deleted along with its tooling. The user chose a keyless historical sportsbook viewer: the default application now reads the attributed July 13, 2026 archive, preserves original prices/timestamps and exposes a paused replay clock. Optional current NBA odds configuration remains available for DraftKings, FanDuel, BetMGM and BetRivers, but live HTTP is unverified without a key. The 15-book latency measurements remain synthetic; historical coverage is measured separately. The keyless historical viewer is complete, with local and hosted acceptance passing on d91b8da.

**Stack.** Python, FastAPI, pandas, NumPy, SciPy, PostgreSQL, Redis, WebSockets, Docker Compose, pytest, and GitHub Actions. Keep application code under `app/`. Use pandas for offline replay and analysis and NumPy for the scan path.

## Milestone 0 · Project skeleton and replay contract

- [x] Set up the ArbEdge repository, dependency lock, `app/` package, pytest, and an initial GitHub Actions workflow. Define a local smoke command and a separate benchmark command.
- [x] Define the canonical market key from event ID, market type, period and settlement rules, and line where applicable. Define outcome IDs, sportsbook IDs, UTC quote and observation timestamps, and suspension status. Establish a schema version for recorded fixtures.
- [x] Create a small, deterministic, shareable fixture with a two-way arb, a three-way arb, a non-arb, and stale, incomplete, and mismatched markets. Record the fixture provenance and license. Scope the first pass to pregame full-game two-outcome moneylines and regulation-time three-outcome moneylines.

**Acceptance.** A fresh checkout can run the fixture smoke test without credentials. Every fixture has an expected outcome checked by pytest.

## Milestone 1 · Odds ingestion and normalization

- [x] Add a recorded-snapshot adapter and an optional live polling adapter behind the same ingestion interface. Verify book and market coverage, quota, historical access, and redistribution terms before choosing a provider. [The Odds API v4 documentation](https://the-odds-api.com/liveapi/guides/v4/)
- [x] Convert American, decimal, and fractional odds to decimal odds and implied probabilities. Reject invalid or nonfinite values and preserve the source price and format. Use UTC and apply freshness rules against the replay or live clock.
- [x] Make snapshot ingestion idempotent. Reject out-of-order updates to current state, suppress stale or suspended quotes, and exercise timeout, quota, retry, and recovery paths with mocked responses.

**Acceptance.** Equivalent prices across all three formats produce equivalent probabilities. Mismatched rules, lines, or periods cannot be paired. Replaying the same input twice yields the same normalized state and output.

## Milestone 2 · Vectorized two-way and three-way detector

- [x] Build a small scalar enumeration oracle. Group normalized quotes by market key, then use NumPy broadcasting in bounded batches to evaluate available book combinations. Mask missing quotes and define deterministic ranking and tie-breaking.
- [x] Flag candidates when `Σ(1 / decimal_odds) < 1`, apply a documented floating-point tolerance near the boundary, and calculate theoretical pre-cost return as `1 / Σ(1 / decimal_odds) − 1`. Retain the quoted price, sportsbook, and timestamp for each leg.
- [x] Compare detector results against the scalar oracle for both market shapes, including randomized small cases, shuffled book and outcome order, sparse quotes, exact break-even, and missing draws. Return ranked candidates so the staking stage can try a feasible alternative when the highest-return combination cannot be placed in the simulation.

**Acceptance.** Candidate sets and ordering agree with the oracle across the test corpus. Every emitted candidate covers compatible, mutually exclusive and exhaustive outcomes.

## Milestone 3 · Stake optimization and bankroll policy

- [x] Implement a SciPy `linprog` model that maximizes minimum net payout across all outcomes. Enforce the total stake budget, per-leg bounds, and aggregate sportsbook caps. Use fees and limits when supplied and record the assumptions used when replay inputs omit them.
- [x] Round to valid stake increments and recalculate every outcome's net profit. Surface infeasible allocations explicitly and require positive worst-case profit after rounding and modeled costs before labeling a candidate actionable in simulation.
- [x] Add a configurable fractional Kelly-style budget for paper allocation using explicit assumptions for execution failure and its payoff. Cap per-event and aggregate exposure. Compare to a fixed-fraction baseline and surface model assumptions with the output.

**Acceptance.** Small cases match hand calculations or exhaustive grids. Every accepted allocation obeys caps, stake increments, and budget. Tests cover binding limits, rounding loss, missing limits, higher-ranked infeasible combinations, and zero exposure when the execution-risk model supplies insufficient inputs.

## Milestone 4 · Persistence, API, and live dashboard

- [x] Store timestamped odds snapshots and replay checkpoints in PostgreSQL. Cache latest odds and opportunity state in Redis with freshness and expiry rules. Verify duplicate writes, restart recovery, and state rebuild.
- [x] Add FastAPI endpoints for current opportunities, history, and service health. Send an initial snapshot and sequenced deltas over WebSockets, including expirations. Verify reconnection, a missed-update resync, and independent recovery when Redis or a client disconnects.
- [x] Design an opportunity table with filters, an expandable stake breakdown, data-source and freshness indicators, and distinct connected, stale, reconnecting, and empty states. Validate desktop and mobile layouts, keyboard use, and readable numerical displays against real replay output.
- [x] Wire API, worker, PostgreSQL, and Redis through Docker Compose. Add pytest integration and Compose smoke jobs to GitHub Actions, including a replay-to-WebSocket test. Record the CI run for the release revision.

**Acceptance.** One local Compose workflow brings up the stack and streams recorded opportunities into the dashboard. Reconnect and expiry behavior pass integration tests. Dashboard screenshots and hosted CI runs are captured for the release.

## Milestone 5 · Benchmark and historical backtest

- [x] Freeze a seeded benchmark workload with 1,000 unique event-market groups, split evenly between two-way and three-way markets, and 15 distinct simulated sportsbooks represented per group. Include a second sparse-quote workload. Record fixture hashes, optimizer settings where relevant, revision, machine, Python and NumPy versions, warmup, and repetitions.
- [x] Time the normalized-input-to-ranked-output scan loop with a monotonic clock, including grouping, vectorized enumeration, filtering, and result materialization. Report p50, p95, p99, peak memory, sportsbook and market counts, quote counts, and evaluated combinations. Use at least 20 warmup and 200 timed iterations for the release run. Measure provider, persistence, optimization, and WebSocket latencies separately.
- [x] Replay a real historical dataset chronologically with a fixed scan cadence, freshness window, and execution assumptions. Use only quotes available at each replay time. Record dataset provenance and realized coverage, including per-market sportsbook coverage. Report raw detections, unique opportunity episodes, modeled feasible episodes, and duration and margin distributions. Deduplicate by market and leg sportsbooks over continuous observations, and report dataset cadence when interpreting episode duration.
- [x] Publish benchmark and replay commands, configurations, and machine-readable summaries. Label paper return and execution assumptions in the backtest. Leave the 15-book and below-200-ms portfolio claim pending until the measured evidence supports it, and identify the type of workload the claim describes.

**Acceptance.** The documented full workload meets p95 <200 ms on the recorded reference machine. The historical run independently reports actual sportsbook and market counts and reproducible opportunity counts. Performance CI runs a correctness and benchmark smoke check on hosted runners. The release timing comes from the documented reference run.

## Milestone 6 · Portfolio video (retired)

The user requested deletion of the demo on December 4, 2026. The video, narration,
Remotion source/dependencies, editor session, render CI and demo commands are
removed. Earlier work and CI remain historical records in Git; no video is an
active deliverable.

## Actual sportsbook feed follow-up

- [x] Replace the fictional production feed with a concrete real-bookmaker configuration, remove the retired video, and preserve metadata and pregame expiry through storage/API/dashboard. Show missing-key setup without inventing quotes; verify regressions in an isolated synthetic test stack.
- [x] Ship the user-selected keyless historical viewer with original quote timestamps, independent replay seeking, source attribution, sportsbook prices and paper stakes; verify availability/expiry, mobile/keyboard behavior and hosted CI.

Optional future live activation needs a privately supplied provider key and separately measured returned event/book/quote coverage. It is not required for the user-selected historical viewer. Configured book counts and mocked tests are not observed live coverage.

## Milestone 7 · Historical scale and ROI comparison

- [x] Verify a free historical archive with at least 50,000 distinct usable market-board observations. Pin its revision, hashes and license; report quote rows, bookmaker-board snapshots, cross-book market snapshots and scan timestamps separately. Exclude prediction markets/exchanges and audit chronology, outcomes, duplicates and settlement assumptions before claiming coverage.
- [x] Build a reproducible paper portfolio comparison of fixed-fraction and fractional Kelly-style allocation using the same information, constraints and execution scenarios. Track cash, reserved capital, settlements, fees, ROI on turnover, bankroll return and drawdown. Verify accounting and no-lookahead behavior against hand-calculated cases.
- [ ] Run the comparison on the audited archive with a frozen chronological evaluation split, report exclusions and sensitivity, and publish measured results and hosted CI. No 18% improvement is an acceptance target; report the result actually measured.

**Status.** Data audit complete: The Odds Gap free sample week (October 19–25, 2026), pinned Hugging Face revision b9a4988c2d052dc3511368fdaae0ff4313af3a19. 2,267,666 raw quote rows → 1,293,266 accepted quotes → 556,293 complete bookmaker boards → **64,273 cross-book market snapshots** at 1,874 distinct scan timestamps, across 503 events and 15 source sportsbook IDs. Moneylines: 30,366 frames; half-point totals: 33,907. Score-matched subset: **26,786 frames / 192 events**. This is not 50,000 full-feed polls or 50,000 settled games. CC BY-NC 4.0 permits noncommercial research with attribution; raw files remain outside Git. The tested accounting engine and pre-result comparison protocol are implemented; the archive evaluation runner is next. No archive ROI improvement is measured.

## Project skills

The GitHub skills below are installed for ArbEdge under `.agents/skills`. The source links point to the installed revisions.

| Work | Installed skills | Source |
| --- | --- | --- |
| Backend and testing, Milestones 0–5 | `fastapi-templates`, `python-testing-patterns` | [FastAPI patterns](https://github.com/wshobson/agents/tree/e66c24f24d475dff3d34cc3042038b4003ced44e/plugins/api-scaffolding/skills/fastapi-templates), [pytest patterns](https://github.com/wshobson/agents/tree/e66c24f24d475dff3d34cc3042038b4003ced44e/plugins/python-development/skills/python-testing-patterns) |
| Dashboard design and browser checks, Milestone 4 | `frontend-design`, `webapp-testing` | [Frontend design](https://github.com/anthropics/skills/tree/c82f95bc9d46711013adb11f692bcd915f559ce0/skills/frontend-design), [Playwright workflow](https://github.com/anthropics/skills/tree/c82f95bc9d46711013adb11f692bcd915f559ce0/skills/webapp-testing) |
| Code-based video editing, Milestone 6 | `remotion-best-practices` | [Remotion skills and references](https://github.com/remotion-dev/skills/tree/10b5cd071dbddba63e0cf14f651a0dea529eae53/skills/remotion-best-practices) |

## Decision and work log

| Date | Decision or work | Reason |
| --- | --- | --- |
| 2026-12-04 | Created the ArbEdge roadmap with a replay-first, pregame MVP. | Repeatable tests and demos can begin before live provider access or historical data acquisition. |
| 2026-12-04 | Defined the latency target at p95 and specified the full benchmark workload. | The résumé claim needs a reproducible scan boundary, workload, and percentile. |
| 2026-12-04 | Scoped bankroll sizing and stake allocation to paper simulation. | Accepted prices, aggregate limits, and execution risk must be explicit to interpret modeled allocations. |
| 2026-12-04 | Installed five project-local skills from pinned GitHub revisions and verified their files. | Backend, dashboard, and coded video work have project-specific references. |
| 2026-12-04 | Completed Milestone 0 repository skeleton with Python 3.12, a pinned requirements lock, FastAPI health endpoint, pytest, and GitHub Actions. | Local smoke, lint, and development benchmark checks passed. Each verified checklist item will be committed and pushed to amovingman/ArbEdge. |
| 2026-12-04 | Completed Milestone 0 versioned market, quote, and snapshot contracts. | 20 functional tests passed, including invalid prices, timezone handling, market boundaries, and schema round trips. |
| 2026-12-04 | Completed Milestone 0 synthetic replay corpus and smoke entry point. | Nine CC0 synthetic scenarios match the scalar reference. All 32 functional tests pass in the development environment and a fresh isolated environment. Lint passes. |
| 2026-12-04 | Verified hosted CI for all three Milestone 0 item commits, 9437444, f682977, and 6851263. | All Quality runs passed. Milestone 1 is the next implementation step. |
| 2026-12-04 | Completed Milestone 1 normalization before adapters so both sources share conversion and freshness rules. | 60 functional tests and lint passed. Decimal precision is fixed at 34 digits, original source values are preserved, and inconsistent normalized prices are rejected. |
| 2026-12-04 | Completed Milestone 1 source adapters with a shared SnapshotSource interface. | 75 functional tests and lint passed. Reviewed The Odds API coverage, quota, historical access, and terms. HTTP responses are mocked and live access is optional. Book settlement rules are explicit configuration. |
| 2026-12-04 | Completed Milestone 1 current state, bounded retries, and replay/live CLI entry points. | 108 functional tests, nine replay cases, lint, and benchmark smoke passed. Full snapshots remove missing legs. Quote high-water marks, suspension tombstones, duplicate detection, and atomic application protect current state. Live HTTP remains mock-verified. |
| 2026-12-04 | Verified hosted CI for Milestone 1 item commits dd55fd2, 59a0b67, and cc47102. | All three Quality runs passed. Milestone 1 acceptance is complete. Milestone 2 is next. |
| 2026-12-04 | Completed Milestone 2 bounded NumPy enumeration and scalar candidate oracle. | 140 functional tests and lint passed. Nine recorded cases agree across batch sizes 1, 8, and 32768. Missing quotes use infinity masks and results retain every qualifying book combination. |
| 2026-12-04 | Completed Milestone 2 candidate metrics, numerical boundary policy, and optional replay/live scan output. | 150 functional tests and lint passed. Probability sums must be below 1 minus 1e-12. A float64 shortlist is confirmed at 50-digit Decimal precision, and each candidate retains its original legs. |
| 2026-12-04 | Completed Milestone 2 differential acceptance and detector smoke integration. | 243 functional tests pass. Eighty seeded market-shape cases match the independent scalar oracle at batch sizes 1, 7, and 64, with shuffled-input serialization checks. Golden ranking, broadcast bounds, sparse/future quotes, market boundaries, extreme finite prices, and CLI freshness also pass. |
| 2026-12-04 | Verified hosted CI for all Milestone 2 item commits, 3dc7939, 8c0cf3f, and 76709c5. | All three Quality runs passed. Milestone 2 acceptance is complete and Milestone 3 is next. |
| 2026-12-04 | Completed Milestone 3 continuous maximin stake model with SciPy linprog. | 257 functional tests and lint passed. Hand calculations cover two-way/three-way splits, binding book caps, repeated-book aggregate caps, stake fees, commissions, and infeasible minima. Missing replay terms are recorded as explicit defaults. |
| 2026-12-04 | Completed Milestone 3 increment refinement and exact post-solver validation. | 289 functional tests and lint passed, including 24 exhaustive grid comparisons. A mixed-integer refinement preserves valid increments, exact checks reject constraint violations, and ranked selection falls back when leading combinations cannot produce positive profit. |
| 2026-12-04 | Completed Milestone 3 binary execution-risk sizing, fixed-fraction comparison, and paper sessions. | 314 functional tests, lint, nine replay smoke cases, and both development benchmark checks passed. Ranked selection accepts one candidate per event per evaluation. Existing exposure is deducted from policy targets, and replay/concurrent reservations are idempotent. Execution assumptions are explicit, with zero new exposure when missing. |
| 2026-12-04 | Verified hosted CI for Milestone 3 item commits ad084ad, f219319, and feb74c9. | All three Quality runs passed. Milestone 3 acceptance is complete and Milestone 4 is next. |
| 2026-12-04 | Completed Milestone 4 durable snapshots, ingestion and paper checkpoints, revisions, and disposable Redis cache. | 321 functional tests pass with real PostgreSQL and Redis. Seven new persistence tests cover duplicate/concurrent writes, conflicts, cursor and tombstone recovery, paper exposure after restart, expiry revisions, cache loss, and late cache writers. |
| 2026-12-04 | Completed Milestone 4 REST opportunity/history/health views and sequenced WebSocket delivery. | 327 functional tests and lint passed with PostgreSQL and Redis. Socket tests cover initial state, expiry removals, reconnect/missed-update resync, Redis loss, database failure/recovery, and independent clients. The dashboard will prioritize opportunity inspection with the user-selected darker monitor direction. |
| 2026-12-04 | Completed Milestone 4 dark opportunity monitor with the user-confirmed inspection workflow. | 330 functional tests and four browser checks pass. Desktop/tablet/mobile captures, keyboard/filter/stake/history/reconnect checks, and outage-to-stale recovery are recorded under artifacts/milestone-4. Independent review scored both requested fixes resolved. |
| 2026-12-04 | Completed Milestone 4 Compose stack and end-to-end acceptance workflow. | 331 functional tests pass inside the release container. Four browser checks pass against Compose. Replay-to-WebSocket and real Redis, worker, PostgreSQL, API, and cursor recovery checks pass. Shared images build once through the API service to support classic Docker builders. |
| 2026-12-04 | Verified all Milestone 4 item commits, 9608a8b, 595c1f4, 84c2d97, and 6dc73f8. | Hosted Quality passed for each item. Release Compose passed with 331 container tests, four browser checks, replay-to-WebSocket, Redis/worker/PostgreSQL/API recovery, and uploaded artifact 15906483879. Milestone 4 acceptance is complete. |

| 2026-12-04 | Froze Milestone 5 dense and sparse synthetic workloads with exact hashes and per-market coverage. | Both contain 1,000 markets (500 of each shape) and 15 books per market. Dense covers 37,500 quotes/1,800,000 combinations; sparse covers 22,888/359,159. Four new workload/hash/oracle checks and 321 local functional tests pass; 18 service/browser tests await integration runs. Reference machine and release settings are recorded. |

| 2026-12-04 | Completed Milestone 5 full-boundary scan benchmark and separate local component probes. | 20 warmups and 200 timed iterations on Apple M3: dense p95 153.862 ms and sparse p95 83.498 ms; all 718/396 candidates materialized and ranked. 339 functional tests pass with real PostgreSQL/Redis. Market identity/serialization reuse is local to each scan; scalar and boundary parity remain verified. Workload commit 8f06cb9 passed hosted Quality 47462211691 and Compose 47462211703. |

| 2026-12-04 | Completed Milestone 5 chronological replay of the attributed CC BY 4.0 SharpAPI static historical sample. | 60 compatible rows, two 1X2 markets, 11 unique books (10 per market; maximum 9 simultaneously fresh), 104 raw detections, 52 assignment episodes, 50 modeled feasible episodes. No lookahead; static-board freshness and duration assumptions are explicit. Source has one capture per book, so actual arb lifetimes and realized returns remain unknown. Replay correctness and deterministic CLI checks pass. |

| 2026-12-04 | Published Milestone 5 reproduction commands, complete protocol/results and hosted performance-smoke workflow. | Local performance smoke passes 148 correctness/replay tests plus a full-size short benchmark; nine original replay scenarios pass. Synthetic versus historical coverage and paper execution assumptions are explicit. Hosted Quality/Compose passed for timing item 1dd4f30; historical item b100ffe passed Quality with Compose acceptance being finalized. Final release workflows and clean-revision reference measurements remain to verify. |

| 2026-12-04 | Verified all four Milestone 5 item commits, 8f06cb9, 1dd4f30, b100ffe and 83976fb. | Quality and Compose passed on each published implementation; release 83976fb also passed Performance and historical replay (148 correctness checks and uploaded short-run evidence). Clean-revision reference run: dense p95 145.970 ms, sparse p95 83.897 ms. All 347 functional and four hosted browser checks passed. Milestone 5 acceptance is complete; user requested Milestone 6 next. |

| 2026-12-04 | Completed Milestone 6 replay capture and 54-second storyboard. | Captured 23.43 seconds from the real fictional replay dashboard, revisions 460–463, three-way/two-way/history screenshots, and the selected Eastport stake panel. No browser page errors. File hashes, source labels and storyboard are recorded under artifacts/milestone-6 and app/video/public/capture. Remotion 4.0.548 is installed and Studio preview opened. |

| 2026-12-04 | Completed Milestone 6 Remotion edit and local 1080p MP4 acceptance. | 54-second H.264/AAC render, 1,620 frames, 17 cut/scene review captures, independent scene renders, and decoded audio level/timing checks pass. Fresh npm lock install, TypeScript/ESLint, metric/stake/caption/narration integrity checks, and zero-vulnerability audit pass. Capture item 4356b77 passed hosted Quality, Compose and Performance/replay. Hosted video rendering is included for release verification. |

| 2026-12-04 | Completed Milestone 6 portfolio README, linked demo/screenshots, and scoped résumé statement. | Quickstart and demo commands, benchmark/backtest JSON, provenance, screenshots and Remotion source are linked. Documentation link checks pass. The portfolio bullet explicitly identifies simulated books, full-scan p95, reference machine and paper scope. Final hosted demo render and release verification remain in progress. |

| 2026-12-04 | Verified all Milestone 6 item commits, 4356b77, deec15f and 3d1618f. | Hosted Quality, Compose (347 functional/four browser checks plus real recovery), Performance/replay and full Demo video rendering passed. Downloaded hosted artifact 15910080400 independently verifies 1920×1080 H.264/AAC, 1,620 frames and 54-second video duration. Milestones 0–6 have no remaining required implementation, measurement or demo acceptance work. |

| 2026-12-04 | Retired the demo and replaced the fictional production feed at the user’s request. | Removed Remotion/video/audio/render CI and stopped the editor. Default Compose now selects actual DraftKings/FanDuel/BetMGM/BetRivers NBA odds; absent credentials produce an explicit setup state and zero quotes. Metadata survives checkpoints and events expire at start. Synthetic streaming is test-only. Live HTTP acceptance awaits a provider key; implementation and hosted regression checks are being verified. |

| 2026-12-04 | Verified the actual-book configuration and keyless setup locally; reviewed no-key alternatives. | 353 functional tests pass against real PostgreSQL/Redis; five browser checks, WebSocket/reconnect and service recovery pass. Production without a key shows zero observed quotes/books. A free provider account offers 500 monthly credits; the included real historical archive needs no account. ESPN's exclusive DraftKings feed is insufficient by itself for independent cross-book comparisons. No live provider coverage has been measured. |

| 2026-12-04 | User selected the keyless historical sportsbook viewer; default mode now reads the included archive. | Local 358 functional/eight browser checks pass. Thirteen independently selectable replay times match all 104 frozen backtest detections, with unchanged original prices/timestamps and 120-second modeled freshness. Default board has 48 quotes, nine fresh books and 52 alternative assignments. Attribution, historical labels, raw price inspection and paper assumptions are visible. Final UI acceptance, UTC quote labels and isolated Compose recovery pass. Hosted acceptance is pending publication. |

| 2026-12-04 | Published and verified the keyless historical viewer on d91b8da. | Hosted [Quality](https://github.com/amovingman/ArbEdge/actions/runs/47473648397), [Compose/browser/recovery](https://github.com/amovingman/ArbEdge/actions/runs/47473648365) and [Performance/replay](https://github.com/amovingman/ArbEdge/actions/runs/47473648404) all passed, including 358 functional and eight browser checks. Final screenshots, golden scan counts and verification metadata are in artifacts/historical-viewer. The retired-demo follow-up and user-selected historical viewer are complete; optional current odds remain unverified without a key. |

| 2026-12-04 | Completed Milestone 7 pinned free archive acquisition and audit. | Immutable public files pass SHA-256 validation; 13 new tests cover snapshot units, duplicate rejection, incomplete/soccer boards, total-line boundaries, pregame availability, schedule revisions, mirrored score validation and bounded/idempotent downloads. Audit verifies 64,273 cross-book snapshots; only 26,786 have compatible score records. Raw data is ignored and Docker-excluded. Larger counts do not establish 18% ROI or current odds. Hosted publishing verification is pending. |

| 2026-12-04 | Verified hosted CI for Milestone 7 acquisition/audit commit 3a4ec4d. | [Quality](https://github.com/amovingman/ArbEdge/actions/runs/47476819054), [Compose](https://github.com/amovingman/ArbEdge/actions/runs/47476819065) and [Performance/replay](https://github.com/amovingman/ArbEdge/actions/runs/47476819043) passed. All 371 functional tests and eight hosted browser checks pass; raw licensed downloads are not committed. |

| 2026-12-04 | Completed the Milestone 7 matched-policy paper ROI accounting engine. | Twenty new tests check hand-calculated turnover ROI versus bankroll growth, locked capital and settlement ordering, fees/rounding, actual score payouts, two-way voids, half-point totals, deterministic shared execution failures, expected-profit gates, idempotency, chronology, future data and undefined relative lift. Both modes use the same solver/limits/fees; one position per event. comparison-protocol.json freezes seed 1729, 99% assumed complete execution, 0.1% stake fee, 4-hour modeled settlement delay and October 23 04:00 UTC evaluation cutoff before archive results are inspected. |

## Evidence

| Evidence | Current result |
| --- | --- |
| Milestone 0 skeleton | Local smoke and lint passed. Health request development benchmark passed. Hosted [Quality run 47449148748](https://github.com/amovingman/ArbEdge/actions/runs/47449148748) passed for skeleton commit 9437444. |
| Milestone 0 schema | 20 functional tests and lint passed locally. Hosted [Quality run 47449268861](https://github.com/amovingman/ArbEdge/actions/runs/47449268861) passed for schema commit f682977. |
| Milestone 0 replay acceptance | Nine synthetic scenarios and 32 functional tests passed, including a fresh environment installed from requirements.lock. Two dependency deprecation warnings remain in FastAPI/Starlette. Hosted [Quality run 47449480131](https://github.com/amovingman/ArbEdge/actions/runs/47449480131) passed for fixture commit 6851263, including smoke, lint, tests, and benchmark smoke. |
| Milestone 1 normalization | 60 functional tests and lint passed locally. Hosted [Quality run 47450095866](https://github.com/amovingman/ArbEdge/actions/runs/47450095866) passed for dd55fd2. |
| Milestone 1 source adapters | 75 functional tests and lint passed locally, including recorded-file recovery and mocked live response boundaries. Hosted [Quality run 47450350762](https://github.com/amovingman/ArbEdge/actions/runs/47450350762) passed for 59a0b67. |
| Milestone 1 acceptance | 108 functional tests, nine fixture cases, lint, and health benchmark smoke passed locally. Includes CLI replay determinism, mocked live polling, failed-poll recovery, quota handling, stale/future filtering, market boundaries, and atomic concurrent ingestion. Hosted [Quality run 47450880121](https://github.com/amovingman/ArbEdge/actions/runs/47450880121) passed for cc47102, including all 108 functional tests and benchmark smoke. |
| Milestone 2 enumeration | 140 functional tests and lint passed locally. Hosted [Quality run 47451748965](https://github.com/amovingman/ArbEdge/actions/runs/47451748965) passed for 3dc7939. |
| Milestone 2 candidate metrics | 150 functional tests and lint passed locally, including near-boundary two-way/three-way cases and scan CLI output. Hosted [Quality run 47451954343](https://github.com/amovingman/ArbEdge/actions/runs/47451954343) passed for 8c0cf3f. |
| Detector correctness and integration CI | Milestone 2 local acceptance passes with 243 functional tests and two development benchmark smoke checks. All nine replay fixtures compare vectorized results with the scalar oracle. Hosted [Quality run 47452226455](https://github.com/amovingman/ArbEdge/actions/runs/47452226455) passed for 76709c5, including 243 functional tests, smoke, lint, and both development benchmarks. |
| Milestone 3 continuous allocation | 257 functional tests and lint passed locally. Hosted [Quality run 47452823249](https://github.com/amovingman/ArbEdge/actions/runs/47452823249) passed for ad084ad. |
| Milestone 3 rounded allocation | 289 functional tests and lint passed locally, including rounding loss, shared-book limits, infeasible increments, fallback selection, and solver failure paths. Hosted [Quality run 47453082918](https://github.com/amovingman/ArbEdge/actions/runs/47453082918) passed for f219319. |
| Milestone 3 acceptance | 314 functional tests and lint passed locally. Tests include 24 exhaustive stake grids, binary log-growth sizing, cap accounting, missing risk inputs, rounding rechecks, and replay/live CLI paper sessions. Hosted [Quality run 47453882186](https://github.com/amovingman/ArbEdge/actions/runs/47453882186) passed for feb74c9, including 314 functional tests, smoke, lint, and both development benchmarks. |
| Milestone 4 persistence | 321 functional tests and lint passed against real local PostgreSQL and Redis. Hosted [Quality run 47454998849](https://github.com/amovingman/ArbEdge/actions/runs/47454998849) passed for 9608a8b. |
| Milestone 4 API and WebSockets | 327 functional tests and lint passed locally with real storage. Hosted [Quality run 47455563633](https://github.com/amovingman/ArbEdge/actions/runs/47455563633) passed for 595c1f4. |
| Milestone 4 dashboard | 330 functional tests and four browser checks pass locally. Visual captures and review evidence are in artifacts/milestone-4. Hosted [Quality run 47457959937](https://github.com/amovingman/ArbEdge/actions/runs/47457959937) passed for 84c2d97. |
| Milestone 4 Compose acceptance | Local release-container tests, four browser checks, replay-to-WebSocket, and service-recovery checks pass. Machine-readable evidence is in artifacts/milestone-4. Hosted [Quality run 47459247818](https://github.com/amovingman/ArbEdge/actions/runs/47459247818) and [Compose run 47459247902](https://github.com/amovingman/ArbEdge/actions/runs/47459247902) passed for release implementation 6dc73f8. The [hosted evidence artifact](https://github.com/amovingman/ArbEdge/actions/runs/47459247902/artifacts/15906483879) contains screenshots and acceptance results. |
| Scan latency on 15-book benchmark | Reference Apple M3 release protocol passes: dense p95 145.970 ms, sparse p95 83.897 ms. Full raw timings, counts, memory and source hash: artifacts/milestone-5/benchmark.json. Separate recorded adapter/PostgreSQL/optimization/WebSocket probes: component-latencies.json. Live provider network unmeasured. |
| Historical data coverage and opportunity counts | Pinned SharpAPI CC BY 4.0 sample: 2 three-way markets, 60 accepted quotes, 11 books overall/10 per market, maximum 9 simultaneously fresh. 104 detections → 52 episodes → 50 modeled feasible. Full provenance, exclusions, scan coverage and assumptions: data/historical/sharpapi and artifacts/milestone-5/backtest.json. Static capture cannot measure actual durations or returns. |
| Milestone 5 release | Hosted [Quality](https://github.com/amovingman/ArbEdge/actions/runs/47463320752), [Compose acceptance](https://github.com/amovingman/ArbEdge/actions/runs/47463320857), and [Performance/replay](https://github.com/amovingman/ArbEdge/actions/runs/47463320754) passed on 83976fb. Reference timing uses that clean revision; short hosted timing is diagnostic, with no latency threshold. |
| Portfolio video | Retired and deleted at the user’s request. No active video deliverable. |
| Actual sportsbook configuration | Local 353 functional/five browser checks and real Compose recovery pass. Setup screenshot, public metadata and synthetic acceptance results are scoped in artifacts/live-feed/README.md. Hosted [Quality](https://github.com/amovingman/ArbEdge/actions/runs/47472250116), [Compose](https://github.com/amovingman/ArbEdge/actions/runs/47472250172) and [Performance/replay](https://github.com/amovingman/ArbEdge/actions/runs/47472250154) passed for 34c7bfa; configured books are not observed live coverage. |

| Keyless historical viewer | Complete on d91b8da. Hosted [Quality](https://github.com/amovingman/ArbEdge/actions/runs/47473648397), [Compose/browser/recovery](https://github.com/amovingman/ArbEdge/actions/runs/47473648365) and [Performance/replay](https://github.com/amovingman/ArbEdge/actions/runs/47473648404) passed. Thirteen historical ticks reproduce the frozen backtest; 358 functional/eight browser checks and real stream recovery pass. Attribution, explicit recording date, independent seeking and paper assumptions are visible. Evidence: artifacts/historical-viewer. |

**Next action.** Publish the verified ROI accounting engine, then run the frozen archive comparison on score-qualified data and report exclusions/sensitivity. No 18% improvement is established.
