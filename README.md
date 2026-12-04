# ArbEdge

A Python sportsbook arbitrage analysis engine, developed against deterministic
recorded odds. Implementation and acceptance criteria are tracked in [ROADMAP.md](ROADMAP.md).

## Development

Install Python 3.12, then run from the repository root.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.lock
make smoke
make test
.venv/bin/python -m uvicorn app.main:app --reload
```

The health endpoint is available at `/health` and API documentation at `/docs`.
The lockfile pins application and development dependencies.

## Development benchmark

```sh
make benchmark
```

This initially measures the in-process health request baseline. Milestone 5
defines the detector workload and latency measurement required for the
15-book, p95 below 200 ms target. Detector measurements are pending.

## Replay smoke

`make smoke` loads `tests/fixtures/pregame.json`, validates the versioned quote
contracts, compares all nine synthetic scenarios with their expected counts,
and runs the functional tests. The fixture uses fictional books and events,
with provenance and its CC0 dedication in `tests/fixtures/README.md`.

The scalar reference evaluator supports these small correctness fixtures.
Milestone 2 adds the NumPy detector. Quote schema and round-trip tests also run
through `make test`.

## Ingestion sources

`RecordedSource(paths)` reads version-1 snapshot JSON files in the supplied order.
`OddsAPISource(config, api_key=..., client=...)` returns the same `Snapshot`
contract. The caller owns the HTTP client. HTTP requests have a configurable
timeout. API keys travel in a header.

The optional provider implementation targets The Odds API's pregame `h2h`
endpoint, including soccer's draw. It filters selected books, excludes started
events, and requires explicit period, settlement rules, and outcome count for
each configured book. Verify those rules for the selected sport and books.
Actual coverage is determined by the returned quotes. The 15-book benchmark
remains a target.

Provider review on December 4, 2026 found quota headers and market/region-based
credits. Historical snapshots require a paid plan and have five-minute cadence
from September 2022. Raw data redistribution is restricted, while analytical
applications and derived values are permitted. Public fixtures use original
synthetic data. [API documentation](https://the-odds-api.com/liveapi/guides/v4/),
[market coverage](https://the-odds-api.com/sports-odds-data/betting-markets.html),
[provider terms](https://the-odds-api.com/terms-and-conditions.html)

Both sources are verified with local files and mocked HTTP responses.
