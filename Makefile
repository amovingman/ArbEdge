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
