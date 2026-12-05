PYTHON ?= .venv/bin/python
.PHONY: smoke test benchmark
smoke:
	$(PYTHON) -m app.smoke tests/fixtures/pregame.json
	$(PYTHON) -m pytest -m "not benchmark" -q
test:
	$(PYTHON) -m ruff check app tests
	$(PYTHON) -m pytest -m "not benchmark"
benchmark:
	$(PYTHON) -m pytest -m benchmark --benchmark-only

.PHONY: up down compose-smoke
up:
	docker compose up --build -d --wait
down:
	docker compose down
compose-smoke:
	$(PYTHON) tests/compose_acceptance.py

.PHONY: release-benchmark performance-smoke backtest component-latencies
release-benchmark:
	$(PYTHON) -m app.benchmark --output artifacts/milestone-5/benchmark.json
performance-smoke:
	$(PYTHON) -m pytest tests/test_detection.py tests/test_workloads.py tests/test_backtest.py -q
	$(PYTHON) -m app.benchmark --warmup 1 --repetitions 3 --output artifacts/performance-smoke/benchmark.json
	$(PYTHON) -m app.backtest --config data/historical/sharpapi/replay-config.json --output artifacts/performance-smoke/backtest.json
backtest:
	$(PYTHON) -m app.backtest --config data/historical/sharpapi/replay-config.json --output artifacts/milestone-5/backtest.json
component-latencies:
	$(PYTHON) -m app.latencies --output artifacts/milestone-5/component-latencies.json

.PHONY: history-fetch history-audit roi-comparison
history-fetch:
	$(PYTHON) -m app.history_data fetch
history-audit:
	$(PYTHON) -m app.history_data audit
roi-comparison:
	$(PYTHON) -m app.roi_backtest

.PHONY: mlb-history-fetch mlb-history-prepare mlb-history-audit
mlb-history-fetch:
	$(PYTHON) -m app.mlb_history fetch
mlb-history-prepare:
	$(PYTHON) -m app.mlb_history prepare
mlb-history-audit:
	$(PYTHON) -m app.mlb_cache

.PHONY: mlb-roi-comparison
mlb-roi-comparison:
	$(PYTHON) -m app.mlb_experiment

.PHONY: roi-loss-diagnosis expanded-history expanded-roi
roi-loss-diagnosis:
	$(PYTHON) -m app.roi_diagnostics
expanded-history:
	$(PYTHON) -m app.expanded_history
expanded-roi:
	$(PYTHON) -m app.expanded_experiment
