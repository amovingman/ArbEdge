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
