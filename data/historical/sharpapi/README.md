# Historical input: SharpAPI sample

Attribution: **Odds data from SharpAPI (sharpapi.io), Sports Betting Odds Sample
Dataset, 2026.** Data is reproduced unchanged under CC BY 4.0; see LICENSE and
provenance.json for the immutable upstream revision, URL and SHA-256.
[Upstream repository](https://github.com/Sharp-API/SharpAPI-Sample-Data/tree/2302a686a75ad7e1e65463d4920478c94104fd7a)

The publisher describes these as real captured odds. This is a small, static
sample; ArbEdge has not independently authenticated the events or each book's
settlement rules. It is not representative of a season or a longitudinal feed.

ArbEdge's **derived analysis** changes the representation, never the raw CSV:
it selects pregame soccer moneylines from eleven explicitly allowed traditional
sportsbooks, requires an unambiguous home/draw/away triple per event/book, maps
case-insensitive team names and draw aliases, and treats these as regulation
1X2 under an explicit settlement assumption. Exchanges, prediction contracts,
props, futures and two-way/ambiguous boards are excluded. Decimal prices are
used as recorded; rounded American/probability fields are not recomputed into
replacement prices. No inference of book identity from average/maximum columns.

60 of 6,132 rows survive: two three-way markets, ten books per market, eleven
unique books across the archive. The 15-book performance workload is synthetic
and is separate from this historical coverage. Timestamps differ between books;
only nine books are simultaneously fresh at any replay scan with the defaults.

The CSV supplies capture timestamps, not independently verified book quote-update
times. Those captures establish row availability and serve as modeled quote
age. Nanoseconds round **up** to Python microseconds. A UTC minute grid scans
chronologically at 60-second cadence, carrying observed prices forward for at
most 120 seconds, with a one-second assumed execution delay. No future row is
visible early, no backward fill is allowed, and events are removed at their
recorded start. This archive has only one capture per book; it cannot establish
real price-change frequency, continuous availability or actual arb duration.

Each market plus ordered leg-book assignment defines an episode. Consecutive
active scans belong to one episode; a missing scan closes it. Reported duration
is the span from first to last active **model** scan. Expiry boundaries are model
assumptions. All actual lifetimes are censored/unknown; no source quote survival
is established by repeating a carried price.

Each candidate independently receives an illustrative 100-unit budget, 1-unit
leg minimum, 100-unit leg/book maximum, 0.01-unit increments, zero winning-profit
commission and 0.1% fee on staked principal. The LP/MILP plan must have positive
profit in every outcome after rounding and costs and remain fresh through the
assumed execution delay. A further illustrative binary model assumes 99%
complete execution, otherwise loss of all cost; expected profit must be positive
for `modeled_feasible`. These terms and execution probabilities are assumptions,
not observations. Overlapping episodes are alternatives, not simultaneous trades.
No sum of their profits, portfolio return, settlement result or actual bet is
reported.
