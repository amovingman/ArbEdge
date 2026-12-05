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

The built-in dashboard replay in `app/demo.py` is also original synthetic data
dedicated under CC0 1.0. Its event and sportsbook names are fictional. Prices
and coverage vary deterministically with the persisted replay cursor, and each
published snapshot receives a fresh observation time. The dashboard labels
this mode as a recorded demo with fictional events and books.
