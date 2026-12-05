# Keyless historical viewer acceptance

The default viewer reads the included SharpAPI archive, recorded July 13, 2026,
without provider credentials or network downloads. This is historical inspection,
not a live sportsbook feed. The publisher describes real captured odds; event
authenticity and individual settlement rules are not independently verified.

The source contains 60 accepted quotes, two 1X2 markets and 11 sportsbook names.
The initial selected tick (01:46 UTC) contains 48 eligible quotes from nine books
and 52 alternative assignments. Thirteen replay ticks reproduce all 104 detections
from the frozen Milestone 5 backtest. Original quote prices and observation times
are preserved; rows are neither revealed early nor retimestamped to the present.

Local verification:

- 358 functional tests passed in the release container with real PostgreSQL/Redis.
- Eight browser checks passed: five existing stream/setup checks and three archive
  viewport checks (1440, 768 and 390 pixels).
- Archive checks cover keyboard seeking in both directions, empty/expired ticks,
  independent selections, raw sportsbook boards, all three outcome columns,
  UTC timestamps, paused-clock survival, paper stakes and reload at the chosen tick.
- Recorded stream WebSocket/reconnect/history and Redis/worker/PostgreSQL/API
  recovery pass separately (`compose-results.json`, `recovery-results.json`).
- Ruff, JavaScript syntax and whitespace checks pass.

The archive PNGs show the actual default historical viewer. The two Compose JSON
files use the isolated **synthetic stream regression** project on port 8089 and
are not evidence of live sportsbook coverage. No live HTTP request was made.

Visual review preserved the dark market-monitor direction, local Public Sans/IBM
Plex Mono fonts and paper stake ladder. Source details use native disclosure and
the price table scrolls horizontally on phones. Labels formerly at 11px now use
12px. Two font-family detector tokenization false positives have narrow recorded
ignores; existing design-token advisories were left unchanged. The responsive
inspector reported no failures, with small-secondary-text and slider-as-chart
warnings. Its JPEG capture was corrupted by this environment, so visual review
uses the Playwright PNGs. See `inspection-summary.json`.

Final review: clear historical date and selected UTC time, no page overflow,
visible keyboard focus, readable prices and accessible replay controls. The
52 assignments make a long opportunity table; filters and price inspection remain
available. No further visual changes are pending.

Hosted release d91b8dacdb21b8126d77b7d55599992564219cba passed
[Quality](https://github.com/amovingman/ArbEdge/actions/runs/47473648397), [Compose/browser/recovery](https://github.com/amovingman/ArbEdge/actions/runs/47473648365) and [Performance/replay](https://github.com/amovingman/ArbEdge/actions/runs/47473648404). Machine-readable run URLs and conclusions are in `verification.json`.
