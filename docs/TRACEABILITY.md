# Traceability matrix

Every row links a ShopfitCo problem from the interim presentation (8 Dec 2026) to the code that addresses it, the tests that prove it, and the metric shown in the app. Test T38 (`backend/tests/test_traceability.py`) fails if a referenced test ID or module path does not exist.

| ShopfitCo problem or claim | Feature | Tests | Metric shown |
|---|---|---|---|
| Ad-hoc quoting misses setup, waste, finishing | `backend/app/pricing/bom.py`, `backend/app/pricing/engine.py`, `backend/app/pricing/reference.py`, `data/seed/templates/` | T1, T7, T18, T31 | Share of lines auto-priced (green rate), setup suggestions accepted |
| Precise quote takes days to weeks | `backend/app/domain/service.py`, `backend/app/domain/intake.py`, `backend/app/api/main.py` (SSE), `frontend/src/app/(app)/quotes/[id]/page.tsx` | T1, T5, T24 | Time to rough and to precise quote, benchmark |
| Custom items priced by guesswork | `backend/app/pricing/engine.py` (classify), `backend/app/pricing/quote.py` (manual_line) | T12, T19, T20, T21, T22, T23 | Yellow rate, override rate |
| Unbilled revisions erode 15 to 20 points | `backend/app/domain/changes.py`, `backend/app/domain/projects.py` | T8, T9, T10, T11, T12, T13, T28 | Change revenue secured, INCLUDED count |
| Revisions above 10 percent should pause the build | `backend/app/domain/changes.py` (Project.approve_internal) | T28 | Projects in revision review |
| Low-value enquiries consume founder time | `backend/app/screening/rules.py`, `backend/app/domain/screening_log.py` | T32, T33 | Enquiries screened out, hours not spent |
| Baseline must be frozen and edits logged | `backend/app/db/models.py` (append-only triggers), `backend/app/domain/quoting.py` | T17, T22, T27 | Audit log entries |
| Final invoice causes disputes | `backend/app/pricing/reconcile.py`, `backend/app/domain/projects.py` (invoice) | T14, T30 | Reconciliation difference (must be 0.00) |
| Only one major project at a time | `backend/app/capacity/planner.py` | T34, T35, T36 | Bottleneck load, earliest start |
| Founder overload | `backend/app/domain/insights.py` (benchmark), `docs/VALIDATION.md` | benchmark, T29 | Founder hours saved per week [P] |
| Hallucinated prices destroy trust | `backend/app/llm/schemas.py`, `backend/app/llm/guards.py`, `backend/app/llm/redaction.py`, `backend/app/llm/evidence.py` | T4, T15, T16, T24 | False-green rate, schema rejections |
| Scenario economics (0.5 M to 0.85 M to 2.0 M) | `backend/app/economics/model.py` | T29, T37 | P10/P50/P90, tornado |
| Itemised lines may deter buyers (tension 1) | `backend/app/domain/service.py` (view and acceptance events) | T17 | Acceptance rate by variant (needs real data) |
| Project lead hire risk (tension 2) | `backend/app/economics/model.py` (break_even) | T29 | Break-even net margin |
| Small clients with repeat potential (tension 3) | `backend/app/screening/rules.py` (small standard job exception) | T32 | Small jobs accepted |
| Calibrate to ShopfitCo parameters (Phase B) | `data/intake/`, `backend/app/pricing/backtest.py` | backtest | MAPE, bias per category |
| Every result must be traceable | `docs/TRACEABILITY.md` | T38 | This matrix on the Proof page |

## Test ID index

| ID | Test |
|---|---|
| T1 | `tests/test_quoting.py::test_t1_full_enquiry_every_line_sourced` |
| T2 | `tests/test_quoting.py::test_t2_paint_without_area_asks_and_blocks` |
| T3 | `tests/test_quoting.py::test_t3_unknown_material_combination_is_missing_price` |
| T4 | `tests/test_guards.py::test_t4_injection_ignored` |
| T5 | `tests/test_transcripts.py::test_t5_german_and_english_give_same_structure` |
| T6 | `tests/test_quoting.py::test_t6_rough_range_contains_precise_total` |
| T7 | `tests/test_quoting.py::test_t7_setup_suggested_from_reference_class` |
| T8 | `tests/test_changes.py::test_t8_one_more_shelf_at_accepted_rate` |
| T9 | `tests/test_changes.py::test_t9_material_change_prices_difference_only` |
| T10 | `tests/test_changes.py::test_t10_move_is_included` |
| T11 | `tests/test_changes.py::test_t11_drop_second_display_is_credit` |
| T12 | `tests/test_changes.py::test_t12_mezzanine_yellow_and_blocked` |
| T13 | `tests/test_changes.py::test_t13_four_changes_one_voice_note` |
| T14 | `tests/test_changes.py::test_t14_invoice_is_baseline_plus_approved_changes` |
| T15 | `tests/test_guards.py::test_t15_no_llm_schema_carries_money` |
| T16 | `tests/test_guards.py::test_t16_customer_data_never_reaches_llm` |
| T17 | `tests/test_guards.py::test_t17_nothing_sent_without_owner_approval` |
| T18 | `tests/test_golden.py::test_t18_golden_table_to_the_cent` |
| T19 | `tests/test_quoting.py::test_t19_table_without_height_is_yellow_with_question` |
| T20 | `tests/test_quoting.py::test_t20_unknown_object_is_no_template` |
| T21 | `tests/test_quoting.py::test_t21_stale_price_is_yellow` |
| T22 | `tests/test_guards.py::test_t22_override_logged_and_undeletable` |
| T23 | `tests/test_quoting.py::test_t23_send_blocked_until_yellow_resolved` |
| T24 | `tests/test_transcripts.py::test_t24_fabricated_quotes_discarded` |
| T25 | `tests/test_transcripts.py::test_t25_change_of_mind_later_statement_wins` |
| T26 | `tests/test_transcripts.py::test_t26_speaker_and_customer_names_pseudonymised` |
| T27 | `tests/test_quoting.py::test_t27_catalogue_change_does_not_touch_existing_drafts` |
| T28 | `tests/test_changes.py::test_t28_revision_review_above_ten_percent` |
| T29 | `tests/test_economics.py::test_t29_scenarios_reproduce_deck` |
| T30 | `tests/test_reconcile.py::test_t30_deviation_without_reason_rejected` |
| T31 | `tests/test_properties.py::test_totals_are_additive` |
| T32 | `tests/test_screening.py::test_t32_small_custom_job_suggests_decline` |
| T33 | `tests/test_screening.py::test_t33_screening_logged_with_rule` |
| T34 | `tests/test_capacity.py::test_t34_scheduler_never_exceeds_capacity` |
| T35 | `tests/test_capacity.py::test_t35_buffer_matches_hand_computation` |
| T36 | `tests/test_capacity.py::test_t36_can_take_is_deterministic_and_respects_ceiling` |
| T37 | `tests/test_economics.py::test_t37_margins_reconcile_in_every_scenario` |
| T38 | `tests/test_traceability.py::test_t38_matrix_references_exist` |
| benchmark | `tests/test_api_demo_path.py::test_impact_benchmark_proof` |
| backtest | `tests/test_backtest.py::test_backtest_reports_mape_and_bias` |
| demo | `tests/test_api_demo_path.py::test_full_demo_path` |
