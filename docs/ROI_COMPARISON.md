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
Packets must be chronological. Repeated IDs are idempotent; conflicting content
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

The archive runner will freeze the configuration and chronological evaluation
cutoff before inspecting strategy results, use exact game/team identities for
outcomes, disclose missing labels and model settlement delay (the archive does
not provide verified grading times). Report early and later evaluation periods,
execution sensitivity and event-level paired uncertainty. Do not tune these
choices until an attractive percentage appears.
