# Wider historical evaluation

The larger experiment **does not establish an ROI improvement**. No proposed
entry controls passed the frozen selection requirements, so the original Kelly
entry policy was retained. This result is separate from the approximately 3%
paper ROI in Milestone 7; the sources, dates and opportunity mix differ.

The [audit](data-audit.json) covers the free, attributed
[SmartStake MLB Mainline Odds archive](../../data/historical/smartstake/README.md),
June 30–August 7, 2026, revision `2f2bbc6e315e93a32bf417fc2e53be7bc84e14d8`.
All 37 source partitions are pinned by size and SHA-256. Official MLB final
scores, first pitch and duration fields are separately pinned and matched.

| Unit | Count |
| --- | ---: |
| Raw source rows, all source books/markets | 149,734,016 |
| Selected full-game traditional-book ticks | 17,337,403 |
| Ticks inside last-hour entry window plus freshness warmup | 1,362,312 |
| Uniquely matched regular-season games | 475 |
| Games with usable fresh complete prices | 461 |
| Derived event / market grid frames | 22,249 / 28,035 |
| Books actually present in usable frames | 13 |
| Candidate event frames / assignments | 42 / 51 |

Grid frames carry original ticks for at most 120 seconds. They are not new
independent source observations or repeated bets. Mainline changes, unavailable
updates and conflicting equal-time prices are handled before evaluation.
Thirty-two selected source game IDs lack a unique official match; 14 matched
games lack usable price frames. Matching, final-result and replay exclusions
are recorded in the audit. The 15-book allowlist is distinct from measured
13-book usable coverage.

The source protocol and common comparison settings were published in `a47e98f`.
The entry controls, full experiment runner and validation rules were published
in `f42dbc1` **before any strategy returns on this archive were evaluated**.
The audit had already exposed opportunity counts; it did not select a variant
using profits. Twenty development trades per execution seed remained required.

| Cohort, by official first pitch (UTC) | Matched games | Candidate frames | Candidate games | Baseline Kelly trades per seed |
| --- | ---: | ---: | ---: | ---: |
| Development, before July 13 | 178 | 7 | 6 | 1 |
| Validation, July 13–23 | 93 | 0 | 0 | 0 |
| Test, July 24 onward | 204 | 35 | 24 | 2–3 |

Capture times must also fall inside the cohort; zero boundary frames were
excluded in this run. Cash, exposure and confirmation history reset per cohort.
Candidate games are not necessarily actionable after execution-risk, rounding,
freshness, delay, fee and minimum-stake checks. Of 51 original assignments, 45
fail even the gross expected-return upper bound: the frozen 99% complete-fill /
full-cost-failure model requires a gross return above 1.010101%. Six assignments
across four games pass these static prechecks; they still face allocation and
net-cost checks. This diagnostic does not change the execution assumptions.

Eight development variants combine minimum net returns of 0/2/3/4% with one/two
consecutive grid confirmations. The 0% and 2% one-tick variants each produce
one trade per seed at 2.077389% turnover ROI. All other variants produce none.
No variant meets the minimum sample or improves development mean ROI.
Validation contains no candidates and cannot qualify a strategy. Thresholds
were not relaxed, and no alternatives were chosen using test results.

The [complete comparison](roi-comparison.json) includes every variant, trade,
equity curve, execution seed, selection rejection and uncertainty calculation.
Test results use the frozen seeds **101, 211, 307, 401, 503**:

| Paper policy | Mean turnover ROI across seeds | Trades per seed | Mean profit | Mean cost turnover | Worst drawdown across seeds |
| --- | ---: | ---: | ---: | ---: | ---: |
| Fixed 1% | −5.474694% | 3 | −16.351328 | 299.701402 | 1.000297% |
| Baseline quarter Kelly | −7.084032% | 2–3 | −34.645687 | 415.174760 | 2.001894% |
| Selected quarter Kelly (unchanged) | −7.084032% | 2–3 | −34.645687 | 415.174760 | 2.001894% |

Amounts are modeled bankroll units, starting at 10,000 per run. ROI is net
profit divided by committed cost turnover, including a 0.1% stake fee. It is
not bankroll growth. Means across five scenarios are not a pooled betting
history. The model assumes a 99% complete fill probability and a full-cost loss
on failure, with common event/seed draws across policies; actual execution
probabilities, accepted stakes and liquidity remain unknown.

Four Kelly seeds return **+1.427269%** on two trades each. Seed 401 has a modeled
failure, returns **−41.129236%**, and enters three positions. Capital deployment
changes after the failure; this is not a matched three-trade return in every
scenario. Its impact makes the mean negative and shows how unstable the result
is with so few trades. Neither the favorable seeds nor a perfect-fill scenario
replace the preregistered mean.

No control was promoted, so selected-minus-baseline test ROI is exactly zero
by construction. The conditional paired event/seed bootstrap gives [0, 0]
percentage points on 1,772 valid replicates; 228 have no turnover. This interval
does not prove the underlying strategy is riskless or equivalent to an
alternative. It compares identical controls. Bootstrap portfolios do not rerun
allocation, and the interval does not estimate actual fill uncertainty.

All 42 original candidate frames and the 475 validated settlement records are
included in the attributed [compact evaluation input](../../data/historical/smartstake/evaluation-input.json).
It contains no closing features. Scores enter the paper ledger at modeled
grading time only. Missing minute slots still reset confirmations; omitting
noncandidate frames does not manufacture consecutive positives. This compact
input reproduces the complete reported body, excluding environment provenance,
without downloading the large raw files:

```sh
.venv/bin/python -m pytest tests/test_mlb_evidence.py -q
```

To repeat acquisition and the full independent raw replay:

```sh
make mlb-history-fetch
make mlb-history-prepare
make mlb-history-audit
make mlb-roi-comparison
```

Settlement is official first pitch plus game duration, reported delays and a
five-minute modeled grading grace. Actual bookmaker grading and compatible
book-specific rules are not verified. The data are historical; this is not a
live feed, evidence of accepted bets or a measured 18% ROI lift. Future research
needs more independently collected **actionable games**, with a newly frozen
protocol and new holdout before choosing another strategy.

All three roadmap items were committed separately: audit `a47e98f`, frozen
experiment `f42dbc1`, and full evaluation `73d0d2e`. Each passed all three hosted
workflows. Final evaluation [Quality](https://github.com/amovingman/ArbEdge/actions/runs/47483129255),
[Compose/browser/recovery](https://github.com/amovingman/ArbEdge/actions/runs/47483129163)
and [Performance/replay](https://github.com/amovingman/ArbEdge/actions/runs/47483129151)
passed, including 432 functional tests, eight browser checks and reproduction
of the exact published report from the compact historical inputs.
