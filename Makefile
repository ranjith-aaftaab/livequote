PY ?= python
BACKEND := backend

.PHONY: e2e setup dev api web check lint types test eval backtest verify-prices frontend-check reset-demo migrate backup audit

setup:
	$(PY) -m pip install -r $(BACKEND)/requirements.txt -r $(BACKEND)/requirements-dev.txt
	cd frontend && npm ci

dev:
	$(MAKE) -j2 api web

# Local dev runs as a demo workspace with one account per role (password from DEMO_PASSWORD).
api:
	cd $(BACKEND) && APP_ENV=$${APP_ENV:-demo} COOKIE_SECURE=$${COOKIE_SECURE:-false} DEMO_PASSWORD=$${DEMO_PASSWORD:-local-demo-pass} $(PY) -m uvicorn app.api.main:app --reload --port 8000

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
	LIVEQUOTE_UI=$${LIVEQUOTE_UI:-http://localhost:3000} LIVEQUOTE_PASSWORD=$${LIVEQUOTE_PASSWORD:-$${DEMO_PASSWORD:-local-demo-pass}} $(PY) -m pytest -q e2e

migrate:
	cd $(BACKEND) && $(PY) -m alembic upgrade head

backup:
	cd $(BACKEND) && $(PY) -m app.ops.backup

audit:
	$(PY) -m pip_audit -r $(BACKEND)/requirements.txt
	cd frontend && npm audit --omit=dev --audit-level=high
	gitleaks detect --no-banner --redact
