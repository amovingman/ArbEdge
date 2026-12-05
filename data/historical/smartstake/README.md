# Wider MLB tick archive

Attribution: **SmartStake (2026). SmartStake MLB Mainline Odds (2026). Hugging
Face, CC BY 4.0.** [Pinned public source](https://huggingface.co/datasets/SmartStake/mlb-mainlines/tree/2f2bbc6e315e93a32bf417fc2e53be7bc84e14d8).
Official final scores and game timing: [MLB Stats API](https://statsapi.mlb.com).
The manifest records every downloaded file's URL, size and SHA-256. Raw files
and generated caches are ignored and excluded from Docker.

The publisher's 67-book/mixed-market archive covers June 30–August 7, 2026.
The 37 Parquet partitions contain 149,734,016 original rows. This experiment
selects full-game moneylines and totals from an explicit 15-traditional-book
allowlist. Exchanges, contract markets, first-five-inning/first-inning markets
and run lines are excluded. Half-point totals require identical lines and both
sides; moneylines require both home/away sides. Main-line movements replace the
previous side's line rather than leaving stale old-line prices available.

Matching requires exact normalized home/away team identity and a unique official
scheduled start within 30 minutes of a recorded schedule. Multiple source IDs
for the same official game fail closed. Only final regular-season games with
official first-pitch/duration fields and non-tied final scores are used. Of 507
source game IDs in selected markets/books, 475 uniquely match; 461 have usable
complete price frames. The independent result source is pinned by response hash;
future official corrections require a new explicit audit.

Replay uses a fixed UTC minute grid in the last hour before the currently
advertised start, with a 120-second quote-age bound. Every update through each
clock tick is applied first. Suspensions, deletions, alternate-status changes,
zero limits and conflicting equal-time records cannot leave old prices active.
Unrelated alternate-line updates do not remove a valid main line. Both sides of
a bookmaker board must be complete and compatible, and at least two such books
must be present in a market. Original decimal prices and capture times remain
unchanged. No interpolation, backward fill or indefinite carry is used.

The [audit](../../../artifacts/milestone-8/data-audit.json) records 22,249 event
frames / 28,035 market frames across 461 games, with 13 books actually present.
These are **derived grid evaluations**, not new independent observations. Raw
source rows, matched games, usable games, grid ticks and cross-book frames are
separate units. A price-only opportunity cache contains 42 candidate event
frames / 51 assignments and never includes final scores or closing features.

Settlement uses official first pitch plus game duration, reported delays and a
fixed five-minute grading proxy. This is better tied to game timing than the
earlier generic four-hour delay, but actual bookmaker grading remains unknown.
Posted limits are retained for audit; cross-book currencies and accepted limits
are unverified, so common paper stake caps remain assumptions. The modeled 99%
complete-execution probability is not estimated from these records.

`selection-protocol.json` fixes chronological cohorts, a small entry-control
grid, minimum sample/retention rules and separate development/test seeds before
returns are evaluated. `comparison-config.json` freezes the common bankroll,
fee, solver, limit and risk settings. The earlier Milestone 7 week has already
been inspected and is not reused as an untouched test set.

`experiment-plan.json` fixes validation acceptance before inspecting these
returns: at least 20 trades in every seed, conservative 50% trade retention,
higher mean net turnover ROI, and a paired bootstrap lower bound above zero.
It also fixes capture gating at cohort boundaries and the event/seed bootstrap.
The four net-return floors (0/2/3/4%) and one/two-tick confirmations form eight
development variants. Only the development winner can enter validation; failure
retains neutral controls. Test returns never choose parameters. All variants
and seeds are reported, including undefined ROI when no capital is deployed.
The model uses the same fees, limits and execution assumptions for both sides.
Higher return floors and persistence are hypotheses, not measured improvements.

The [executed experiment](../../../artifacts/milestone-8/README.md) retains the
baseline: no variant met the frozen trade-count and selection requirements.
`evaluation-input.json` redistributes only the 42 derived positive candidate
frames and 475 official score/timing records needed to reproduce every reported
scenario. SmartStake price facts retain the source attribution and CC BY 4.0
license; MLB score/timing facts are attributed separately to the official API.
This is not a complete copy of the raw feed. Its expected canonical report hash
is checked by `tests/test_mlb_evidence.py` in CI without a network download.

```sh
.venv/bin/python -m app.mlb_history fetch
.venv/bin/python -m app.mlb_history prepare
.venv/bin/python -m app.mlb_cache
.venv/bin/python -m app.mlb_experiment
```

Milestone 9's `expanded-protocol.json` separately freezes an opt-in 24-hour
pregame expansion and conservative Kelly budget refinement. It retains the
original risk/cost/freshness settings and all 105 prescribed execution seeds,
including the original five. The expanded games have already been inspected;
this is retrospective research and does not promote the default paper policy.
Commands: `make expanded-history`, then `make expanded-roi`. Raw/cache files
remain ignored; attributed positive-frame inputs and all seed results will be
published after evaluation.

The expanded replay is executed: 16,858,113 original ticks in the 24-hour
window/warmup, 473 usable games, 331,831 derived market frames and 496 candidate
assignments. `expanded-evaluation.json.gz` publishes every positive candidate
frame and the original settlement facts with source attribution.
`expanded-acceptance.json` pins its SHA-256 and six full winning/losing acceptance
runs, reproduced by `tests/test_expanded_evidence.py`. The result is positive
on average (+1.117093% original Kelly across 105 fixed seeds), with 26 losing
scenarios. The retry's +0.998344% does not improve ROI, so it stays opt-in.
Full results and scope: [Milestone 9](../../../artifacts/milestone-9/README.md).
