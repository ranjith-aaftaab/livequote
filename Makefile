PY ?= python
BACKEND := backend

.PHONY: e2e setup dev api web check lint types test eval backtest verify-prices frontend-check reset-demo

setup:
	$(PY) -m pip install -r $(BACKEND)/requirements.txt -r $(BACKEND)/requirements-dev.txt
	cd frontend && npm ci

dev:
	$(MAKE) -j2 api web

api:
	cd $(BACKEND) && $(PY) -m uvicorn app.api.main:app --reload --port 8000

web:
	cd frontend && npm run dev

lint:
	cd $(BACKEND) && $(PY) -m ruff check . && $(PY) -m ruff format --check .

types:
	cd $(BACKEND) && $(PY) -m mypy --strict app

test:
	cd $(BACKEND) && $(PY) -m pytest -q --cov=app --cov-fail-under=85 --json-report --json-report-file=../reports/pytest.json

eval:
	cd $(BACKEND) && $(PY) -m app.eval.runner

backtest:
	cd $(BACKEND) && $(PY) -m app.pricing.backtest

verify-prices:
	cd $(BACKEND) && $(PY) -m app.pricing.verify_prices

frontend-check:
	cd frontend && npm run lint && npm run typecheck && npm run build

check: lint types test eval backtest frontend-check

e2e:
	LIVEQUOTE_UI=$${LIVEQUOTE_UI:-http://localhost:3000} $(PY) -m pytest -q e2e
