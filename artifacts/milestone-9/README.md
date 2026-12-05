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
The legacy allocator rejects it immediately. Milestone 9 will add an opt-in
bounded reduction/re-solve path, accepting only if the final rounded plan meets
the freshly recalculated budget and all other constraints. Legacy settings stay
unchanged for frozen evidence.

Broader evaluation will use the same pinned raw archive and official matching,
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
