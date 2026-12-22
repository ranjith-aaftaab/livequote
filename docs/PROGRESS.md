# LiveQuote progress log

## Resume on another laptop

```bash
git clone livequote.bundle livequote   # or the GitHub URL once pushed
cd livequote
cp .env.example .env                   # values stay local, never committed
make setup
make check
make dev                               # http://localhost:3000, API :8000
```

Environment variable names: `ANTHROPIC_API_KEY`, `CLAUDE_MODEL`, `WHISPER_MODEL`, `DEMO_MODE`, `DEMO_RECORD`, `DATABASE_URL`. Browser test: `CHROME_PATH`, `LIVEQUOTE_UI`.

- Current milestone: M7 done; all P0 and P1 features built and checked.
- Last commit: see `git log -1` (this file is written in that commit).
- Next three tasks:
  1. Push to GitHub from a laptop with access; confirm CI is green there (pip-audit, npm audit, gitleaks have not run yet).
  2. Run the timing study in docs/VALIDATION.md and log the 10 pairs in the Benchmark card.
  3. Set an API key, record fixtures (`DEMO_RECORD=true`), run `python -m app.eval.runner --llm` and add the LLM numbers to EVAL.md.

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
