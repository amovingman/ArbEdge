# Historical scale and paper ROI evidence

Source attribution: **Historical odds data from The Odds Gap (theoddsgap.com),
October 19–25, 2026 sample week**, CC BY-NC 4.0 for noncommercial research.
[Pinned source](https://huggingface.co/datasets/theoddsgap/us-sports-betting-odds-sample-week/tree/b9a4988c2d052dc3511368fdaae0ff4313af3a19).
Raw files remain outside Git/Docker; the manifest permits identical downloads.

`data-audit.json` verifies:

- 2,267,666 original quote rows; 1,293,266 accepted quotes.
- 556,293 complete bookmaker boards.
- **64,273 cross-book market snapshots**, each with complete outcomes at two or
  more traditional sportsbooks. 30,366 moneylines and 33,907 half-point totals.
- 503 events and 15 source sportsbook IDs across 1,874 original scan timestamps.
- **26,786 score-qualified snapshots across 192 events**. Scores are unavailable
  or incompatible for the remainder; missing results are never filled in.

These units are different. The archive does not contain 64,273 full-feed polls,
64,273 independent games or 64,273 settled bets. Observations within games are
correlated. The publisher describes captured prices; actual fills, bookmaker
limits, quote-update times and settlement rules are not independently verified.

The protocol was frozen in `6032da5` before evaluating archive strategy results.
`roi-comparison.json` contains all primary and sensitivity results, trades and
equity curves. `run-environment.json` identifies executed source hashes and
Python/NumPy/SciPy/pandas/Arrow versions. Strategy features exclude closing prices
and outcomes. Each policy can enter at most one position per event.

The chronological split is October 23, 2026 at 04:00 UTC. The early cohort has
76 events and 6,673 market snapshots. The later cohort has 116 events and 7,498
market snapshots, using captures at/after the cutoff. Thus **14,171 market
snapshots enter this evaluation**, fewer than the score-qualified pool because
pre-cutoff observations of later events are not used. This is not a 50,000-snapshot
settled ROI comparison.

Primary assumptions: 10,000-unit initial bankroll, 99% assumed complete execution,
0.1% stake fee, cent increments, fixed 1% fraction versus quarter Kelly, 2%
per-event/10% aggregate caps, illustrative book limits, one-second execution delay,
seed 1729. Final-score settlement is modeled at scheduled start plus four hours;
actual grading times are absent. Failure loses committed cost, shared by event
between policies. Neither execution probability nor accepted limits are empirical.

| Later-period primary metric | Fixed fraction | Fractional Kelly |
| --- | ---: | ---: |
| Positions | 4 | 4 |
| Committed-cost turnover | 399.74935 | 800.20941 |
| Paper net profit | 11.98455 | 23.98996 |
| Turnover ROI | 2.998016% | 2.997960% |
| Bankroll return | 0.119846% | 0.239900% |
| Drawdown on equity carried at cost | 0.002994% | 0.005993% |

Primary ROI difference is **−0.000056 percentage points**, or **−0.001873% relative**.
The conditional paired event-bootstrap 95% interval for the difference is
[−0.000711, +0.005310] percentage points. Only four traded events support the
primary later-period calculation; this is insufficient evidence for a dependable
improvement. Thirty-six of 2,000 bootstrap samples have no turnover and are
reported as undefined rather than forced to zero.

Sensitivity is not a replacement headline. Assuming perfect execution produces
0.945081% versus 1.100367% turnover ROI (+16.430979% relative), but takes 18 versus
14 positions and its paired difference interval includes zero. At 95% execution,
both later-period policies take one position; relative difference is +0.087174%.
The early 95% scenario takes no positions and has undefined ROI. No scenario is
selected because it approaches 18%, and no measured 18% lift is established.

Reproduce from the repository root after installing `requirements.lock`:

```sh
make history-fetch
make history-audit
make roi-comparison
```

The existing keyless dashboard remains the separate small SharpAPI viewer.
This offline research pipeline does not place bets or alter that viewer.

All three implementation-item commits passed hosted CI. Release 3b33731 passed
[Quality](https://github.com/amovingman/ArbEdge/actions/runs/47478419920), [Compose/browser/recovery](https://github.com/amovingman/ArbEdge/actions/runs/47478419892) and [Performance/replay](https://github.com/amovingman/ArbEdge/actions/runs/47478419896), including 396 functional and eight browser checks. See
`release-verification.json` for all item commits and run URLs.
