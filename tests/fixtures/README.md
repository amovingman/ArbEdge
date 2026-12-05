# Recorded fixture provenance

`pregame.json` contains original synthetic odds created for ArbEdge on December 4,
2026. All event and sportsbook IDs are fictional. The fixture is dedicated to the
public domain under [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/).

Each case contains a version-1 snapshot and an expected number of arbitrage book
combinations. Prices 2.10/2.10 and 3.30/3.30/3.30 yield one combination each.
Prices 1.90/1.90 and 2.00/2.00 yield zero. Stale, incomplete, suspended,
future-observed, and incompatible-rule cases also yield zero.

The fixed replay clock is December 4, 2026 at 17:00 UTC. Quotes expire after 60
seconds. The smoke command checks the fixture with a scalar reference oracle.

`tests/synthetic.py` supplies original CC0 synthetic stream data exclusively for
isolated automated integration tests through `compose.test.yaml`. It is never
used by the default application or relabeled as real sportsbook data.

`archive-expected.json` contains scan counts copied from the frozen Milestone 5
historical backtest at reference revision `83976fb`. It is an independent golden
for the viewer, not a newly generated expectation from its implementation.
Historical source attribution: Odds data from SharpAPI (sharpapi.io), 2026,
CC BY 4.0. See [provenance](../../data/historical/sharpapi/README.md).
