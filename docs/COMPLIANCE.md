# Compliance

## Course requirements

[PASTE CHECKLIST HERE]

## Default strict set (until the course checklist is pasted)

| Check | Command or file | Verified on 18 Dec 2026 |
|---|---|---|
| ruff lint and format (strict rules) | `make lint`, `backend/pyproject.toml` | pass |
| mypy --strict | `make types` | pass, 0 issues |
| Tests, coverage gate 85 % | `make test` | pass, see reports/pytest.json |
| Eval and backtest | `make eval`, `make backtest` | pass |
| ESLint (0 warnings), Prettier, tsc strict, build | `make frontend-check` | pass |
| Browser smoke test of the demo path | `make e2e` (Playwright) | pass |
| Dead code | vulture (CI), `npm run deadcode` (ts-prune) | vulture clean |
| No TODO or FIXME | pre-commit hook | none found |
| Pre-commit: ruff, mypy, gitleaks, whitespace, large files | `.pre-commit-config.yaml` | configured, not run here |
| Secrets | `.env.example` names only, gitleaks | configured |
| Pinned dependencies, pip-audit, npm audit | requirements*.txt, package-lock.json, CI | in CI, not run here (advisory endpoints blocked in the build environment) |
| CI on every push, reports uploaded | `.github/workflows/ci.yml` | not run: repository not pushed yet |
| LICENSE, CODEOWNERS, README, conventional commits | repository root, git log | present |
