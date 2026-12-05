# Paper ROI comparison protocol

The comparison extends Milestone 7. It measures a paper portfolio under declared
assumptions; it does not establish actual fills, executable limits or investment
returns. An 18% improvement is not a target or a filter for accepting results.

The free [The Odds Gap archive](../data/historical/oddsgap/README.md) passes the
50,000 cross-book market-snapshot acquisition target. Its compatible outcome
coverage is smaller. Count source capture timestamps, complete bookmaker boards,
cross-book market snapshots, unique games and score-qualified observations
separately. Replaying a price more often does not create new source observations.

`app.roi.compare(packets, settlements, config)` is the accounting engine. A packet
holds all compatible markets for one event at one original observation time.
Packets must be chronological. The archive runner orders equal-time events by
stable game ID, and ranks compatible market choices within each event packet. Repeated IDs are idempotent; conflicting content
or regressing time fails. Each policy takes at most one position per event, using
at least two distinct books. It cannot repeatedly bet the same carried arb.

The policies differ only in allocation mode: fixed-fraction versus fractional
Kelly-style budgeting. Both use the existing constrained SciPy allocator,
identical quotes, fee/limit/increment assumptions, exposure caps and a positive
modeled expected-profit gate after rounding. Return upper bounds reject clearly
ineligible candidates before solving. Future quotes, expired prices, prices that
cross event start/freshness during execution delay and single-book underrounds
cannot enter. Final scores are used for settlement, not sizing or ranking.

Cash pays principal and stake fees at entry. Pending principal is carried at
cost; fees immediately reduce equity. Capital remains locked until the supplied
settlement time, then the winning leg's actual rounded payout (net of modeled
commission) returns to cash. A two-way moneyline tie refunds principal, with stake
fees retained. Half-point totals have no integer-score push outcome. The binary
execution-failure scenario loses its configured fraction of committed cost.
Per-event SHA-256 draws share the same seed/outcome across both policies; they
are simulated failures, not empirical execution measurements.

The metrics use distinct denominators:

- ROI on turnover = settled net profit / cumulative committed cost (including
  stake fees). Principal-only turnover is also reported.
- Bankroll return = net profit / initial bankroll.
- Drawdown = maximum peak-to-trough decline in cash plus pending principal.
  This carries positions at cost and does not mark unhedged risk to market.
- Relative ROI improvement = (Kelly ROI − fixed ROI) / fixed ROI. It is undefined
  when either policy has no turnover or the baseline ROI is nonpositive.
  Percentage-point difference is reported separately when defined.

A hand-checked test demonstrates why these distinctions matter: doubling a
10-unit, 5%-return stake to 20 units doubles profit but leaves turnover ROI at 5%.
That is increased capital deployment, not a 100% improvement in ROI.

The [protocol](../data/historical/oddsgap/comparison-protocol.json) was frozen in
6032da5 before evaluating archive strategy results. `make roi-comparison` runs
the primary 99%-execution case and fixed 100%/95% sensitivities across early and
later event cohorts. The later cohort uses only captures at/after the cutoff;
no parameters are fitted to either cohort. Scores settle at the result file's scheduled
start plus a modeled four hours because verified grading times are absent.

The [complete results](../artifacts/milestone-7/README.md) show almost identical
primary holdout turnover ROI, based on four positions per policy. They do not
establish an 18% improvement. The event-level paired bootstrap includes zero-trade
events and reports zero-turnover replicates as undefined. Its interval is
conditional on one week and the chosen execution scenario/seed; it is not a
confidence statement about achievable real-world fills or profits.

Milestone 8 adds a separate, larger [MLB experiment](../artifacts/milestone-8/README.md)
with causal return-floor/persistence hypotheses and development-only selection.
Its protocol and code were committed before archive returns were evaluated.
The archive has 149.7 million raw rows and 461 games with usable fresh complete
prices. Sparse actionable trades prevent any variant from qualifying; the
baseline is retained. Mean test Kelly turnover ROI across five frozen execution
seeds is −7.084032%, based on only 2–3 trades per seed. One modeled full-cost
failure dominates that mean. This is not a robust improvement or an update to
the frozen Milestone 7 result. Full variants, per-seed returns and compact
reproduction inputs are published alongside the report.

Milestone 9 [attributes the sparse losses and tests a broader entry window](../artifacts/milestone-9/README.md).
Exact execution-tree expectation under the unchanged risk model is positive;
this does not replace the negative five-seed observation. A separately frozen
24-hour retrospective replay yields +1.117093% mean original-Kelly turnover ROI
across 105 fixed seeds and 25–27 trades per run, with 26 losing scenarios.
The opt-in smaller-stake retry yields +0.998344%; it does not improve controlled
ROI and is not promoted. Expanded quotes and whole-period coverage are distinct
from the old holdout, so the two headlines are not a controlled strategy lift.
