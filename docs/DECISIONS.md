# Decisions

Format: decision, alternatives, reason.

1. **Original repository not readable.** The build sandbox blocks GitHub (HTTP 403). UI_INVENTORY.md is derived from section 8 of the brief. Alternatives: guess the code. Reason: section 8 is the stated fallback. A teammate must diff it against InnoHack.
2. **Money.** `Decimal`, round half up. Quantities to 0.001, unit costs to 0.0001, unit prices and line totals to cents; line total = qty x unit price rounded once. Alternatives: integer cents, floats. Reason: every line can be checked with a calculator.
3. **Surcharges.** One markup `(1 + overhead 15 %) x (1 + risk and profit 15 %) = 1.3225` on direct cost, giving 24.4 % gross margin, close to the case's 25 %. Alternatives: visible surcharge lines. Reason: customers see unit prices; margin stays computable.
4. **Unit cost** = pack price / pack size; sheets priced per m2.
5. **Waste** by material class from settings; piece quantities rounded up after waste.
6. **Template rules** are arithmetic expressions in YAML, evaluated by an AST whitelist in Decimal. Alternatives: Python per template, `eval`. Reason: rules stay readable data; no code execution.
7. **Confidence threshold 0.80.** Below it an item is YELLOW (LOW_CONFIDENCE). Reason: a false green is the critical failure.
8. **mypy --strict gates `backend/app`;** tests are ruff-linted, not type-gated. Reason: fixtures and hypothesis strategies need casts that add noise.
9. **Rough range** = price per m2 of the 5 most similar past jobs (TF-IDF), P20/median/P80, scaled by area. Measured: leave-one-out coverage of P20-P80 was 7 of 15 jobs. Shown only until a precise price exists.
10. **Seed labour** for counters was raised after a 2.8 m desk priced at 1,700 EUR. All formulas are indicative until calibrated.
11. **Extractor.** Without `ANTHROPIC_API_KEY` and `CLAUDE_MODEL`, a deterministic rule extractor (`app/domain/rule_extract.py`) produces the same schemas the LLM would. Alternatives: require an API key for the demo. Reason: the demo must run offline and reproducibly; the LLM path keeps the same guards (redaction, schema, retry, fixtures) and is selected in `app/domain/llm_select.py`.
12. **Revision review** compares cumulative absolute change volume (credits count) against 10 % of baseline, measured from the last acknowledgement. Reason: a credit is also a revision that disturbs the build.
13. **Capacity buffer.** Aggressive duration = 50 % of safe duration; project buffer = 50 % of the removed safety on the chain (Goldratt cut-and-paste). Root-square-error is the alternative setting. Load ceiling for staggered starts 85 %. Reason: simplest documented critical-chain variant; the page labels it a model.
14. **Impact model.** Gross margin, leak and a fixed overhead of 22,500 EUR are separate steps; the overhead is calibrated so the baseline reproduces the deck's 3 % / 15 k EUR. Reason: 25 % gross minus a 17.5 point leak leaves 7.5 %, so a 3 % net needs an explicit overhead.
15. **Monte Carlo**: numpy, seed 42, 10,000 runs, triangular distributions.
16. **History** is append-only through SQLite triggers on versions, overrides, events and price history, so even raw SQL cannot edit it.

## v3 (from 25 Dec 2026)

17. **Sessions, not tokens.** Server-side sessions (only the SHA-256 of the cookie is stored), HttpOnly + SameSite=Lax cookie, 12 h lifetime, revoked on logout and on any role or password change. Alternatives: JWT in localStorage, external identity provider. Reason: revocable, unreadable by page scripts, no external service for a two-founder firm.
18. **CSRF: synchronizer token** held on the session row, echoed in `X-CSRF-Token` for every POST/PATCH/DELETE. Alternatives: SameSite alone, stateless double-submit. Reason: simple, server-checked, testable (T42).
19. **Rate limits in process memory** (login: 5 free failures per e-mail, then 30 s doubling to 15 min; 30 attempts per IP per 5 min; customer links 60 per token per minute). Alternative: Redis. Reason: one firm runs one API process; documented as a limit.
20. **Same-site proxy.** The web app forwards `/api/*` to the backend, so cookies are first-party. Alternative: SameSite=None cross-site cookies. Reason: third-party cookies are blocked by several browsers. Vercel falls back to the existing Render URL if `API_PROXY_TARGET` is unset.
21. **Alembic with a v2 baseline** (`0001_v2_baseline`, `0002_v3_auth`). Existing v2 SQLite files are stamped and upgraded; in-memory test databases use create_all. Append-only triggers are installed by the app and by Alembic. PostgreSQL triggers exist but are **untested**.
22. **Role policy.** Quote approval and sending, follow-up approval, invoices, prices, settings, users and demo reset are owner-only (guardrail 4 names the owner). Invoice and Settings reads need manager. Supervisor can capture voice and add site notes. GET routes that run extraction need manager. Supervisors see all projects until assignments exist (U4).
23. **Customer link lifecycle table** (`public_links`), created on first use; expiry = quote validity + 30 days from sending. Unknown, expired and revoked links return the same 404. New tokens use 16 random bytes.
24. **Demo accounts only with `DEMO_PASSWORD`**; production rejects it. Demo reset keeps accounts and sessions.
25. **Seeding only in demo.** Production starts empty; the owner can load the indicative starter catalogue once. `DEMO_MODE` now defaults to on only when `APP_ENV=demo`.
26. **DSGVO anonymisation keeps what the law requires.** With invoices, name and postcode stay and free text is anonymised; without invoices, name and postcode become a pseudonymous reference. Append-only history is kept and reported. Retention periods are not hardcoded; confirm them with the tax advisor.
27. **Uploads:** allow-list by kind, size per kind, extension and magic-byte checks; images re-encoded without EXIF/GPS; no-op virus-scan hook. Body size capped in middleware (2 MB JSON, 25 MB multipart).
28. **Two CSPs:** deny-all on the API (PDFs may be framed by the same origin); the web app allows Next.js inline bootstrap scripts only. Nonce-based CSP is later hardening.
29. **Structured JSON logs** with request ids; customer tokens masked in logged paths; optional Sentry without personal data.
30. **Text bundle as source.** v3 started from `livequote-source.txt` (no `.git`, binaries or lock file); the patch is applied on top of the real repository.

