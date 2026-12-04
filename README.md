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
