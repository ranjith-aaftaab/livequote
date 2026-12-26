# LiveQuote

**Quote it fast. Keep it right. Get paid for every change.**

Quoting, change-control and capacity planning for small shop-fitting firms. Practical artifact of the FAU Erlangen-Nürnberg seminar (M.Sc. International Information Systems, Group 3) on the case ShopfitCo.

## Purpose and case

ShopfitCo (Nuremberg, about 500,000 EUR revenue) loses 15 to 20 points of its 25 % gross margin to unbilled workshop setup and unpriced client revisions, and the founders' manual estimating limits the firm to one major project at a time. The bottleneck is quoting and change control, not sales.

Research question: *can a human-in-the-loop AI quoting workflow break this bottleneck?* LiveQuote implements the four research steps and three lenses:

| Step | In the app | Lens |
|---|---|---|
| PARSE | voice, text and meeting-transcript intake; verbatim evidence | Screen and Rule (Sull and Eisenhardt, 2012) |
| ISOLATE | GREEN items priced by code, YELLOW items completed by a person | Price and Freeze (Pinto, 2013; Flyvbjerg, 2009; Cooper, 1994) |
| FREEZE | owner approval freezes quote version 1; all edits append-only | Price and Freeze |
| RECONCILE | invoice = frozen baseline + client-approved change deltas, to the cent | Buffer and Scale (Elton and Roe, 1998; Goldratt, 1997) via capacity planner |

The language step never decides money: extraction proposes, deterministic rules classify and price, the founder judges custom items.

## Setup

1. `git clone <repo> && cd livequote` (Python 3.12, Node 20+)
2. `cp .env.example .env` (leave the AI keys empty to run offline with the rule extractor)
3. `make setup`
4. `make dev`, then open http://localhost:3000 (API on :8000). Local dev is a demo workspace:
   sign in as `owner@demo.livequote.app` (also `manager@`, `supervisor@`, `viewer@`) with the
   password in `DEMO_PASSWORD` (Makefile default `local-demo-pass`).
5. `make check` runs lint, types, tests, eval, backtest and the frontend build; `make e2e` runs the
   browser test against the running servers.

## Accounts, roles and environments (v3)

- **Every staff page and API route needs a sign-in.** Only `/health`, sign-in/setup and the
  customer links (`/public/...`) are open; a test (T39) fails if a new route forgets this.
- **Roles:** owner (everything: settings, users, prices, invoices, quote approval and sending),
  manager (enquiries, quotes, projects; no user admin, cannot approve or send quotes),
  supervisor (site notes and voice capture), viewer (read-only). Approvals store the person's
  id, role and time.
- **First run in production:** the server log prints a one-time setup token. Open `/setup`, paste
  it, and create the owner account. The owner adds everyone else in Settings.
- **`APP_ENV`:** `demo` (seed data, demo accounts if `DEMO_PASSWORD` is set, reset button),
  `development`, `production` (no seeding, no reset route, no API docs, HSTS; startup refuses a
  missing `SECRET_KEY`, `DATABASE_URL` or a `*` CORS origin). A new production workspace can load
  the indicative starter catalogue once or import the firm's own CSV.
- **Hosting:** the browser only talks to the web app; `/api/*` is forwarded to the backend
  (`API_PROXY_TARGET`, read at build time), so the session cookie is first-party. On Vercel set
  `API_PROXY_TARGET` and `NEXT_PUBLIC_API_URL=/api`; on Render set `DEMO_PASSWORD` and
  `CORS_ORIGINS`. Render's free plan has no persistent disk, so it can only host a demo. For real
  data use `docker compose up -d --build` (SQLite on a volume, nightly backups) or a host with a
  persistent disk.
- **Customer links** expire (quote validity + 30 days), can be revoked or reissued by the owner,
  are rate-limited, carry `noindex`, and every view or acceptance is logged with a hashed IP and
  the user agent. Acceptance by name and checkbox is a simple electronic acceptance, not a
  qualified electronic signature.
- **Data protection:** Settings → Customer data exports or anonymises one customer. Invoices and
  the append-only audit trail are kept where the law requires; the report says what was kept.

## Demo script (about 6 minutes)

Settings, "Reset demo", then: Home KPIs; Materials (oak +5 %, history entry); Templates (Table 160x80x75, oak, steel base: 719.40 EUR net); New enquiry, Meeting transcript (Café Lindner: screening card, evidence quotes, "eight, not six" change of mind); quote editor (resolve the yellow display case, override one price with a reason, add workshop setup); PDF, approve, freeze v1; phone view acceptance; Capacity "Can we take this job?"; Site journal voice note (GREEN, GREEN with difference, INCLUDED line 4.2, YELLOW blocked) and client approval; Generate invoice (reconciliation 0.00); Impact; Proof. `make e2e` runs this path in Chromium and saves screenshots to `reports/screens/`.

## Guardrails

1. The extractor never produces money; schemas forbid money fields (T15).
2. Every priced line cites a source or sending is blocked (T1, T3, T31).
3. Missing parameters produce MISSING_PARAMETER and a drafted question (T2, T19).
4. Nothing is sent without an owner approval event (T17).
5. Personal data is pseudonymised before any LLM call (T16, T26).
6. Customer text is data, never instructions (T4).
7. Strict schemas, one retry, friendly error.
8. Versions, approvals, overrides and invoice edits are append-only (T22, T27).
9. Seed data is labelled indicative and fictional in the UI footer.
10. Transcript requirements need a verbatim quote (T24).
11. Unapproved changes are BLOCKED and excluded from the invoice (T12, T14).

## Tests, eval and backtest

`make test` (pytest, hypothesis, coverage gate 85 %), `make eval` (40-item golden set, `reports/eval.json`, `docs/EVAL.md`), `make backtest` (`reports/backtest.json`), `make verify-prices` (15 prices to check by hand), `make e2e` (browser).

## Data provenance

All 176 catalogue prices are indicative 2026 values for Franconia with `verified=false` until checked against a public shop page (`make verify-prices`). Customers, projects and the 15 past jobs are fictional. The past jobs were generated with the pricing engine itself, so backtest and eval scores on seed data show that the pipeline works, not that it is accurate. Real ShopfitCo data goes into `data/intake/` (see `docs/CALIBRATION.md`).

## Traceability

`docs/TRACEABILITY.md` maps every ShopfitCo problem to a module, tests and a metric; test T38 checks every reference exists. It is also shown on the Proof page.

## What LiveQuote does not do yet

- It is not legal advice; whether a change is billable depends on the contract (VOB/B or BGB).
- Prices are only as good as the firm's own quotes and supplier lists; no live market scraping.
- Custom and complex jobs may still need a site visit; LiveQuote speeds up the owner's judgment, it does not replace it.
- It cannot force a client to approve a change.
- The capacity planner is a simplified critical-chain model, not a full scheduling system.
- Demo data is fictional or indicative; ROI and scenario figures are assumptions [A] until measured with ShopfitCo's data.
- The live LLM extractor has not been evaluated in this build (no API key was available); the reported eval covers the deterministic rule extractor.
- No ZUGFeRD or XRechnung export yet.
- The Gemini AI layer is milestone U2 of v3 and is not built yet.
- PostgreSQL has equivalent append-only triggers but has not been tested; SQLite is the tested path.
- Login throttling and link rate limits live in the API process memory: run one API process.
