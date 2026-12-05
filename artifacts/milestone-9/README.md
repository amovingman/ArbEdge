# Negative ROI investigation and broader pregame replay

The Milestone 8 result remains frozen at −7.084032% mean test Kelly turnover ROI
over five prescribed execution seeds. Seed 401 loses a full 199.98979-unit
allocation under the binary execution-failure assumption. Four other seeds
return +1.427269% on two trades. The loss is modeled, not an observed bookmaker
failure. A sparse set of five scenarios is unstable at the assumed 1% failure
probability; it is not an estimate of actual execution quality.

The [exact sparse execution tree](loss-diagnosis.json) branches on actual entered
events, reruns capital allocation under every cash history, and weights each
success/failure by the unchanged 99%/1% probabilities. This avoids choosing a
favorable seed or discarding losing paths. All six Kelly paths have probability
mass summing to one. Expected profit is **1.651657 units**, expected committed
turnover **401.321561**, and their ratio **+0.411554%**. Expected pathwise ROI is
separately **+0.570486%**; different paths deploy different capital. Conditional
probability of a losing run is 1.99%. Fixed-fraction expectation is +0.285301%
on expected totals. These are model expectations, not an improved historical
strategy or realized profits, and do not replace the original five-seed result.

The investigation also identifies a conservative sizing rejection: after fees
and stake rounding, a plan may slightly exceed its recalculated Kelly budget.
The legacy allocator rejects it immediately. Milestone 9 adds an opt-in
bounded reduction/re-solve path, accepting only if the final rounded plan meets
the freshly recalculated budget and all other constraints. Legacy settings stay
unchanged for frozen evidence.

Broader evaluation uses the same pinned raw archive and official matching,
up to 24 hours before the advertised start, with 120-second quote freshness,
one-second modeled execution delay, 0.1% stake fee, 99% assumed complete fill and
full-cost failure loss. No winning/losing seeds, sportsbook identities or final
scores will select parameters. Original quote times and unavailable-state
handling remain enforced. Extra earlier quotes on already-inspected games are
**retrospective**, not a new holdout. New independent games are still needed
before promoting a broadly validated strategy.

```sh
.venv/bin/python -m app.roi_diagnostics
```

The broader replay is now complete. [Audit](expanded-audit.json): 16,858,113
original ticks in the expanded window/warmup, 473 games with usable prices out
of 475 matched games, 13 books, and 275,983 derived event frames / 331,831 market
frames. There are 382 positive candidate frames, 496 assignments and 126 games
with candidates. Only 27 games yield positions across the evaluated policies.
These are separate units; grid frames are not additional raw observations.

The protocol was published in `cb3beb7`, and allocator/replay code in `350199f`,
before earlier-window returns were evaluated. Every prescribed seed is retained:
0–99 plus 101, 211, 307, 401 and 503. The original 99% fill probability, full-cost
failure, 0.1% stake fee, 120-second freshness, one-second delay, assumed limits
and 10,000-unit bankroll are unchanged. No entry-floor or sportsbook tuning was
performed after observing these returns.

| Policy, same expanded inputs and 105 seeds | Mean net turnover ROI | Trades per run | Mean profit | Mean cost turnover | Worst run drawdown |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original quarter Kelly | **+1.117093%** | 25–27 | +55.197636 | 4,985.520063 | 3.578256% |
| Opt-in refined quarter Kelly | +0.998344% | 27 | +50.430361 | 5,003.269414 | 3.577022% |
| Fixed 1% | +0.961710% | 27 | +26.113686 | 2,701.584695 | 1.823251% |

Mean initial-bankroll growth for original Kelly is +0.551976%, distinct from
turnover ROI. The 105 scenarios reuse the same historical games; they are not
105 independent datasets. Original Kelly has **26 losing runs**, with ROI ranging
from −6.017539% to +2.253942%. Positive mean return does not make every run
profitable or establish actual sportsbook fills.

The original five-seed subset also remains positive on the **expanded whole
period**, at +1.438271% original Kelly ROI. Losing seed 401 is retained at
−1.824411%, with one modeled execution failure. This subset is reported for
transparency and does not replace the 105-seed primary mean.

The retry admits more trades, but its controlled mean ROI difference is
**−0.118749 percentage points** (−10.630163% relative to original Kelly).
The paired event/seed bootstrap 95% interval is [−1.301815, +0.114545] points,
with 2,000/2,000 defined replicates. It does not establish an improvement.
The retry remains opt-in and the default allocator stays unchanged. More
feasible trades are not automatically higher-return trades.

The positive research result comes from the broader pregame entry window.
It cannot be described as a controlled jump from −7.08% to +1.12%: the old
result uses only the later 204-game cohort and last-hour entries; the new result
uses all 475 matched games, 24-hour entries and 105 scenarios. The old report
remains unchanged. Same-window original/refined comparison above isolates the
rounding change; it did not improve ROI.

[Compact summary](expanded-summary.json), [all 315 policy/seed runs](expanded-comparison.json.gz),
and [attributed original candidate inputs](../../data/historical/smartstake/expanded-evaluation.json.gz)
are published. The compressed full report preserves every trade, fee, equity
curve, loss and zero/open-position count. Its uncompressed hash is recorded in
the summary; execution revision is `350199f`. Later gzip output support changes
only serialization. The six acceptance runs (seeds 101 and 401, all three
policies) reproduce in offline CI from the candidate bundle, including winning
and losing cases. The original Milestone 8 report also still reproduces exactly.

```sh
make expanded-history  # needs pinned raw files and original prepared mapping
make expanded-roi      # writes the full compressed report
.venv/bin/python -m pytest tests/test_expanded_evidence.py tests/test_mlb_evidence.py -q
```

This is a **positive retrospective paper backtest**, not a fresh holdout or a
live-profit claim. Actual accepted limits, bookmaker-specific grading, liquidity
and execution probabilities remain unmeasured. Independent future games and
measured execution data are the next requirements for a general ROI claim.

A supplemental [matched-period control](later-cohort-summary.json) uses exactly
the original 204-game later cohort and capture cutoff, the unchanged legacy
allocator, and the same 105 seeds on each window:

| Entry window, same 204 games | 105-seed mean turnover ROI | Original five-seed mean | Trades per run |
| --- | ---: | ---: | ---: |
| Original last hour | −0.194696% | −7.084032% | 2–3 |
| Expanded last 24 hours | **+0.928063%** | **+0.869248%** | 16 |

This comparison isolates the expanded entry window; it does not add the earlier
development games or change execution assumptions. The descriptive difference
is +1.122759 percentage points. Its conditional paired event/seed bootstrap 95%
interval remains very wide, [−11.704493, +9.375887] points, with 1,745 valid and
255 undefined no-turnover replicates. A positive mean is not statistically
conclusive improvement. No further parameters were chosen from these controls.

All [original-window control runs](original-window-control.json.gz) and
[expanded later-period control runs](later-cohort-control.json.gz) are published,
including losses. They use `app.mlb_experiment.split_cohorts` with the original
`selection-protocol.json`, then `run_policy` / `expanded_experiment.evaluate`
with the common config and fixed seed list. The full-window and same-period
results therefore have separate auditable inputs, denominators and scopes.

Each roadmap item passed all three hosted workflows: diagnosis `cb3beb7`,
allocator/replay `350199f`, and result release `06027cd`. Final result
[Quality](https://github.com/amovingman/ArbEdge/actions/runs/47486961593),
[Compose/browser/recovery](https://github.com/amovingman/ArbEdge/actions/runs/47486961598)
and [Performance/replay](https://github.com/amovingman/ArbEdge/actions/runs/47486961619)
passed, including 439 functional and eight browser checks. Independent accounting
reconciliation covers all 8,324 trade records in the primary 315 policy/seed
runs: exact fees, profit/turnover, unique events, pregame entry and modeled
full-loss failures.
