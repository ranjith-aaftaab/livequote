# LiveQuote progress log

## Resume on another laptop

```bash
git clone https://github.com/ranjith-aaftaab/livequote && cd livequote
git checkout v3
cp .env.example .env                   # values stay local, never committed
make setup
make check
make dev                               # http://localhost:3000, API :8000
# sign in: owner@demo.livequote.app / DEMO_PASSWORD (Makefile default local-demo-pass)
make e2e                               # second terminal, servers running
```

Environment variable names (values never in the repo): `APP_ENV`, `DATABASE_URL`, `SECRET_KEY`,
`CORS_ORIGINS`, `SESSION_TTL_HOURS`, `COOKIE_SECURE`, `MAX_JSON_BYTES`, `MAX_UPLOAD_BYTES`,
`DEMO_PASSWORD`, `LOG_LEVEL`, `SENTRY_DSN`, `UPLOAD_DIR`, `BACKUP_DIR`, `BACKUP_RETENTION_DAYS`,
`GEMINI_API_KEY`, `GEMINI_MODEL`, `GEMINI_MODEL_REASONING`, `AI_SEND_CUSTOMER_DATA`, `STT_PROVIDER`,
`ANTHROPIC_API_KEY`, `CLAUDE_MODEL`, `WHISPER_MODEL`, `DEMO_MODE`, `DEMO_RECORD`,
`NEXT_PUBLIC_API_URL`, `API_PROXY_TARGET`. Browser test: `CHROME_PATH`, `LIVEQUOTE_UI`,
`LIVEQUOTE_PASSWORD`.

Key safety: no API key has been seen in this work. If a Gemini or other key was ever pasted into
a chat, ticket or commit, rotate it before use.

- Current milestone: v3 U0 + U1 (settings, migrations, checklist, authentication, roles, hardening).
- Next three tasks:
  1. Push branch `v3` and confirm CI (pip-audit, npm audit, gitleaks could not run here).
  2. Re-supply sections 5.2 to 15 of the v3 brief (the copy used here was cut off in 5.2).
  3. U2: Gemini provider behind the guardrails, engine label, AI processing notice.

## Log

### 2026-12-15 — M0, M1
Scaffold, seed data (176 materials, 7 rates, 8 templates, 15 fictional past jobs), pricing engine, screening, guards, append-only store. 36 tests.

### 2026-12-15 — M4 domain, transcripts
Scope check, change gate, revision review, transcript parsing with verbatim evidence. 52 tests.

### 2026-12-18 — M5 to M7
Repository was rebuilt in the same workspace (history starts at a025dd2). Added economics and Monte Carlo, capacity planner, rule extractor, 40-item eval, services, FastAPI (55 routes), PDFs, Next.js frontend (21 routes), Playwright demo test.

### 2026-12-18 17:55 — verification and docs
- Fixed: T38 failed (traceability paths missing the `(app)` route group; VALIDATION.md missing). Playwright locator ambiguity in e2e.
- Added docs: PROGRESS, DECISIONS (16), UI_INVENTORY, COMPLIANCE, ARCHITECTURE, VALIDATION, CALIBRATION, README.
- Status: `make check` exit 0. 78 backend tests, Total coverage: 93.44%. ESLint 0 warnings, tsc strict, next build 21 routes. `make e2e` 1 passed (Chromium, full demo path, 10 screenshots).

### 2026-12-26 — v3 U0 and U1 (authentication and security)
- Source: `livequote-source.txt` (174 files). Baseline: 78 tests passed.
- Added settings, auth (argon2id, sessions, CSRF, roles), security (headers, size limits, uploads with EXIF stripping, customer link lifecycle, rate limits), ops (JSON logs, backups), Alembic, DSGVO export/anonymise, login/setup pages, role-aware navigation, Settings users and privacy cards, Dockerfiles, docker-compose, CI secrets job. Decisions 17 to 30.
- Fixed: customer quote page crashed (position title object), found by the browser test.
- Status: ruff clean, mypy --strict 0 issues, 107 tests passed, coverage 93.02 %, eval and backtest unchanged, vulture clean, ESLint 0 warnings, tsc, next build, `make e2e` 1 passed. Production-mode smoke through the proxy passed (setup token, owner created, /docs 404, reset 404, no seed data).
- Not run: Docker builds, pip-audit, npm audit, gitleaks, PostgreSQL.

