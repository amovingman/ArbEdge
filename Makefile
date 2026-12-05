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
