# LiveQuote v3 upgrade checklist

Priority: P0 must, P1 should, P2 stretch. Status: todo, done, cut. A row is **done** only with
evidence. Test IDs T39 to T45 are the names in `backend/tests/test_security.py`; re-align them
with the brief's test list once sections 5.2 to 15 are available (the brief used here was cut
off in 5.2). Updated 26 Dec 2026, milestone U1.

## Security and production readiness (section 3, P0)

| ID | Requirement | Prio | Status | Evidence |
|---|---|---|---|---|
| S1 | Users with e-mail and argon2id password | P0 | done | `test_first_run_setup_token_creates_the_owner` |
| S2 | HttpOnly, Secure, SameSite=Lax session cookies; server-side revocation | P0 | done | T43 |
| S3 | CSRF protection | P0 | done | T42 |
| S4 | Login throttling and lockout, no user enumeration | P0 | done | T43 |
| S5 | Roles owner, manager, supervisor, viewer | P0 | done | T41 |
| S6 | Route audit test with public allow-list | P0 | done | T39 |
| S7 | Anonymous calls rejected on every protected route | P0 | done | T40 |
| S8 | Approvals store user id, role, time; audit shows names | P0 | done | `test_full_demo_path`, `test_price_history_shows_the_person_not_a_role_string` |
| S9 | First-run owner via one-time setup token | P0 | done | `test_first_run_setup_token_creates_the_owner`; production smoke |
| S10 | Supervisor limited to assigned projects | P0 | todo | needs assignments (U4) |
| S11 | Demo reset only in demo; button hidden | P0 | done | T45; settings page |
| S12 | Seeding only in demo | P0 | done | production smoke (`/enquiries` is `[]`) |
| S13 | Customer links: expiry, revoke, rate limit, noindex, access events | P0 | done | T44 |
| S14 | Acceptance documented as simple electronic acceptance | P0 | done | README |
| S15 | CORS allow-list from env | P0 | done | `test_production_settings_fail_closed` |
| S16 | Security headers incl. CSP and HSTS | P0 | done | T45; `frontend/next.config.mjs` |
| S17 | Request size limits | P0 | done | T45 |
| S18 | Upload type and size checks | P0 | done | `test_uploads_type_size_and_exif_stripping`, `test_transcribe_rejects_wrong_audio` |
| S19 | EXIF/GPS stripping | P0 | done | `test_uploads_type_size_and_exif_stripping` |
| S20 | Virus-scan hook | P0 | done | `app/security/uploads.py::VIRUS_SCAN` |
| S21 | Minimal `/health`, owner `/admin/health` | P0 | done | T45, T41 |
| S22 | Settings object, validation, APP_ENV | P0 | done | `test_production_settings_*` |
| S23 | Dockerfiles and docker-compose | P0 | todo | written, not built (no Docker here) |
| S24 | Alembic migrations | P0 | done | `test_alembic_builds_the_same_schema_and_keeps_history_append_only`, `test_v2_database_is_stamped_and_upgraded` |
| S25 | Nightly backup with retention | P0 | done | `test_backup_is_consistent_and_retention_prunes` |
| S26 | JSON logging with request ids | P0 | done | `app/ops/logging.py`; T45 |
| S27 | Optional Sentry | P1 | done | `app/ops/logging.py` |
| S28 | Graceful error pages | P0 | todo | API friendly 500 done; web pages not yet |
| S29 | SQLite default, PostgreSQL documented | P0 | done | decision 21 |
| S30 | Append-only on PostgreSQL | P0 | done | triggers written; documented as untested |
| S31 | DSGVO export and anonymisation | P0 | done | `test_privacy_export_and_anonymise` |
| S32 | Retention settings | P0 | todo | |
| S33 | Privacy page for customer links | P0 | todo | |
| S34 | AI processing notice | P0 | todo | U2 |
| S35 | User administration, last owner protected | P0 | done | `test_user_admin_keeps_one_owner_and_revokes_sessions` |

## Audit findings (section 2)

| ID | Finding | Prio | Status | Evidence or next step |
|---|---|---|---|---|
| A1 | No authentication | P0 | done | S1–S9, S11 |
| A2 | Health leaks, no limits or headers | P0 | done | S4, S13, S16–S21 |
| A3 | No working AI layer | P0 | todo | U2 |
| A4 | Voice simulated, photos unread | P0 | todo | U2/U3 |
| A5 | No people model | P0 | todo | U4 |
| A6 | First-fit planner | P0 | todo | U4 |
| A7 | No actuals | P0 | todo | U5 |
| A8 | KPIs measure compute time | P1 | todo | U5 |
| A9 | Quote UX | P1 | todo | U6 |
| A10 | Invoicing | P0 | todo | U6 |
| A11 | Redaction and DSGVO tooling | P0 | todo | export/anonymise done; redaction in U2 |
| A12 | Persistence and operations | P0 | todo | migrations, backups, logs done; Docker unbuilt |
| A13 | Course checklist, CI audits | P0 | todo | CI configured; course checklist still missing |
| A14 | Validation with real data | P1 | todo | needs ShopfitCo data and API key |
| A15 | Visual identity | P1 | todo | U7 |
| A16 | Mobile and field use | P2 | todo | |
| A17 | Notifications and automation | P1 | todo | |
| B1 | Customer quote page crash (found by e2e) | P0 | done | regression assert in `test_full_demo_path`; `make e2e` passed |

## Guardrails (never cut)

| ID | Guardrail | Status | Evidence |
|---|---|---|---|
| G1 | Money never from the model | done | T15 (existing) |
| G2 | Every line sourced | done | existing tests |
| G3 | Missing parameters block GREEN | done | existing tests |
| G4 | Owner approval before sending | done | now attributable: S8, T41 |
| G5 | Redaction | todo | U2 |
| G6 | Data, not instructions | done | T4 (existing) |
| G7 | Strict schemas | done | existing |
| G8 | Append-only history | done | migration test; T22, T27 |
| G9 | Conditional labelling | todo | section 12 |
| G10 | Verbatim evidence | done | existing |
| G11 | Change gate | done | existing |
