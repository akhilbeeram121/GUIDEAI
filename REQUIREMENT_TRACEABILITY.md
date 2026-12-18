# Requirement traceability (FR-001 – FR-022)

Status values: **Pass** (verified by the automated tests listed), **Fail**, **Blocked** (needs an
external dependency that was not available), **Untested**. Per PRD §27.6, local/fixture results and
live-provider results are recorded separately: a simulated success never certifies a live provider.

Paths: backend files are under `backend/apps/`, frontend files under `frontend/src/`, backend tests
under `backend/tests/`, browser tests under `frontend/e2e/`. Evidence: [TEST_RESULTS.md](TEST_RESULTS.md).

## Summary

| FR | Priority | Requirement | Local / fixture | Live provider |
|---|---|---|---|---|
| FR-001 | P0 | Create business workspace | Pass | n/a |
| FR-002 | P0 | Conversational briefing | Pass | LLM extraction: Blocked |
| FR-003 | P0 | Adaptive clarification | Pass | n/a |
| FR-004 | P0 | Profile extraction | Pass | LLM extraction: Blocked |
| FR-005 | P0 | Profile review | Pass | n/a |
| FR-006 | P0 | Business classification | Pass | n/a |
| FR-007 | P0 | Selective routing | Pass | n/a |
| FR-008 | P0 | Market research | Pass | Brave search + LLM synthesis: Blocked |
| FR-009 | P0 | Competitor analysis | Pass | Brave search + LLM extraction: Blocked |
| FR-010 | P0 | Financial feasibility | Pass | n/a (deterministic) |
| FR-011 | P0 | Requirements checklist | Pass | LLM explanations: Blocked |
| FR-012 | P0 | Roadmap generation | Pass | LLM plan: Blocked |
| FR-013 | P0 | Results workspace | Pass | n/a |
| FR-014 | P1 | Conversation continuity | Pass | LLM answers: Blocked |
| FR-015 | P1 | Task tracking | Pass | n/a |
| FR-016 | P1 | Actual business records | Pass | n/a |
| FR-017 | P1 | Roadmap revision | Pass | n/a |
| FR-018 | P1 | PDF export | Pass | n/a |
| FR-019 | P1 | Multiple businesses | Pass | n/a |
| FR-020 | P2 | Notifications | Pass | n/a |
| FR-021 | P2 | Integrations | Pass (CSV, sandbox test adapter) | Live accounting provider: Blocked |
| FR-022 | P2 | Forecasting | Pass | n/a |

Not verified on this machine for any FR: PostgreSQL, Docker Compose, Windows itself, browsers other
than Chromium (see KNOWN_LIMITATIONS.md). CI covers PostgreSQL and Compose once the repository is pushed.

## Details

### FR-001 Create business workspace — Pass
* **Source:** `businesses/models.py`, `businesses/views.py`, `businesses/serializers.py`, `accounts/*`; `pages/app/NewBusiness.tsx`, `pages/app/AppHome.tsx`, `pages/auth/AuthPages.tsx`
* **Tests:** `test_onboarding_api.py::test_create_and_retrieve_workspace_with_stable_id`, `test_auth_api.py` (7 tests); `auth.spec.ts` (3), `bakery-journey.spec.ts`; unit `AuthPages.test.tsx`, `AppHome.test.tsx`, `schemas.test.ts`
* **Expected:** an owner can register, sign in, create a workspace and retrieve it by a stable ID.
* **Actual:** workspace gets `BUS-xxxxxxxx`; retrieval returns the same ID; sessions survive reload; sign-out ends them; protected pages redirect to sign-in with the destination kept.

### FR-002 Conversational briefing — Pass (LLM-assisted extraction: Blocked)
* **Source:** `conversations/onboarding.py`, `businesses/questions.py`, `agents/business_understanding/onboarding.py`; `pages/business/Onboarding.tsx`
* **Tests:** `test_onboarding_starts_with_first_group_question`, `test_messages_are_persisted`, `test_no_question_is_repeated_and_bakery_followups_asked`; `bakery-journey.spec.ts` (briefing step), `profiles.spec.ts` (incomplete profile)
* **Expected:** six question groups collected one at a time and persisted.
* **Actual:** progress shows 6 groups; quick replies, multi-select, "Not sure" and "Back / edit" work; the conversation is restored after reload.

### FR-003 Adaptive clarification — Pass
* **Source:** `agents/business_understanding/onboarding.py`, `conversations/onboarding.py`
* **Tests:** `test_multi_fact_answer_skips_known_groups`, `test_conflicting_budget_triggers_question`, `test_unknown_answers_remain_unknown_and_are_not_reasked`, `test_back_requeues_the_unanswered_question`; evaluation `question_quality` 17/17; `bakery-journey.spec.ts`
* **Expected:** only relevant missing or conflicting facts are asked.
* **Actual:** after the Appendix A answer, location and budget questions are skipped and stage is asked next; bakery follow-ups (shop size, equipment, capacity, hours, unit costs) are asked; a second budget triggers a conflict question; going back re-asks the unanswered question afterwards.

### FR-004 Profile extraction — Pass (LLM-assisted extraction: Blocked)
* **Source:** `agents/business_understanding/extractor.py`, `gazetteer.py`, `businesses/profile_schema.py`, `finance/parsing.py`
* **Tests:** `test_extractor.py` (12), `test_profile_incomplete_no_invention`; evaluation `extraction` 50/50; `bakery-journey.spec.ts`, `profiles.spec.ts`
* **Expected:** profile validates against `business_profile.v1`; unknowns remain unknown.
* **Actual:** each fact keeps its quote; "Not sure" stores Unknown; the incomplete profile keeps everything except activity unknown; price sentences no longer become product names.

### FR-005 Profile review — Pass
* **Source:** `businesses/views.py` (PATCH facts, confirm, versions), `businesses/services.py`; `pages/business/Profile.tsx`
* **Tests:** `test_profile_correction_overrides_and_persists_after_reload`, `test_invalid_correction_rejected`, `test_confirm_requires_activity`, `test_confirm_creates_versions_and_keeps_history`; `bakery-journey.spec.ts`; unit `schemas.test.ts` (`validateFieldValue`)
* **Expected:** the owner corrects extracted facts before analysis (PRD §27.3 step 1: budget to ₹1,80,000 and reload).
* **Actual:** −5 is rejected with a message; 1,80,000 is saved, shown as ₹1,80,000 after reload and confirmed as version 1.

### FR-006 Business classification — Pass
* **Source:** `businesses/profile_schema.py`, `agents/business_understanding/extractor.py`; Profile classification card
* **Tests:** `test_classification_dimensions_are_separate`, `test_profile_online_d2c`; evaluation `classification` 11/11; `profiles.spec.ts` (D2C)
* **Expected:** activity, business model, revenue model and sales channel are separate fields.
* **Actual:** the D2C seller is classified with business model D2C and channels marketplace + own website; the bakery as food/bakery, B2C, product sales, walk-in and WhatsApp.

### FR-007 Selective routing — Pass
* **Source:** `agents/orchestrator.py` (`routing_decision`), `agents/intents.py`, `conversations/followup.py`; `pages/business/RunDetail.tsx`, `Chat.tsx`
* **Tests:** `test_routing_only_runs_requested_modules`, `test_contribution_per_loaf_runs_finance_only`, `test_intent_routing_matrix`; `daily-operations.spec.ts` (chat), `profiles.spec.ts` (incomplete)
* **Expected:** only relevant agents run; routing is logged.
* **Actual:** "contribution per loaf" runs Business Understanding + Financial Feasibility only, creates no analysis run, and the message shows the routing; unselected modules are absent from runs and listed as skipped.

### FR-008 Market research — Pass (live search and synthesis: Blocked)
* **Source:** `agents/market_research/agent.py`, `agents/providers/search.py`, `agents/providers/fetcher.py`, `evidence/models.py`; `components/sections/MarketSection.tsx`, `components/common/Evidence.tsx`
* **Tests:** `test_sourced_research_with_fake_search`, `test_full_run_without_providers_is_honestly_partial`, `test_search_failure_preserves_finance_and_retry_restores`, `test_brave_contract_parsing`, `test_fixture_search_only_in_demo_mode`, `test_live_mode_reports_missing_configuration`; `bakery-journey.spec.ts`, `recovery-and-revisions.spec.ts`; unit `common.test.tsx`
* **Expected:** findings have sources, or an explicit unavailable state.
* **Actual (fixtures):** each finding links its source with access date and confidence, is labelled "Demo data", and limitations list missing local data; during a search outage the module fails with "GuidAI does not substitute invented research" and the report discloses it; retry succeeds after restoring search. **Live:** not run (no Brave key).

### FR-009 Competitor analysis — Pass (live search and extraction: Blocked)
* **Source:** `agents/competitor_intelligence/agent.py`, `evidence/models.py`, `evidence/views.py`; `pages/business/Competitors.tsx`, `components/sections/CompetitorSection.tsx`
* **Tests:** `test_competitor_llm_cannot_invent`, `test_saved_competitor_removal_keeps_report_references`, `test_profile_home_handmade`; `recovery-and-revisions.spec.ts`
* **Expected:** competitor facts are evidenced; unknowns stay marked.
* **Actual:** sourced competitors link their source; missing fields show "Unknown"; owner-added competitors are labelled "Added by you"; removing one keeps it in earlier reports; without a location the module asks for one.

### FR-010 Financial feasibility — Pass
* **Source:** `finance/calculations.py`, `finance/parsing.py`, `agents/financial_feasibility/agent.py`, `finance/views.py`; `pages/business/Financials.tsx`, `components/sections/FinanceSection.tsx`
* **Tests:** `test_finance_calculations.py` (16), `test_calculator_endpoint`, `test_zero_contribution_and_missing_cost_via_chat`; evaluation `calculations` 23/23; `bakery-journey.spec.ts`, `daily-operations.spec.ts`
* **Expected (PRD §27.3 steps 2–3):** ₹40/₹20 → ₹20 contribution, 50%; 50 loaves and ₹805 → ₹2,000 revenue, ₹1,000 contribution, ₹195 profit, 41 loaves; variable cost ₹40 → zero contribution, no finite break-even; missing cost → a question; zero revenue → gross margin unavailable; Decimal arithmetic.
* **Actual:** all values match in unit, API and browser tests; the report shows formulas and inputs (₹20.00, 50.0%, ₹60,000.00 revenue, ₹5,000.00 profit, 1,250 break-even loaves for 1,500 loaves and ₹25,000 fixed costs).

### FR-011 Requirements checklist — Pass (LLM explanations: Blocked)
* **Source:** `requirements/rules.py`, `requirements/retrieval.py`, `requirements/services.py`, `requirements/seed/library_india_ap_food.json`, `agents/business_requirements/agent.py`; `components/sections/RequirementsSection.tsx`, `pages/business/Requirements.tsx`
* **Tests:** `test_requirements_rag.py` (9); evaluation `requirements` 19/19; `bakery-journey.spec.ts`, `recovery-and-revisions.spec.ts`, `profiles.spec.ts`
* **Expected:** applicability labels, conditions and official sources are shown.
* **Actual:** FSSAI "Mandatory — verified" linking fssai.gov.in; GST "Conditional"; salon gets no FSSAI and ESI "Not applicable based on current information"; D2C Legal Metrology "Conditional" and a Karnataka coverage note; library search shows review dates; unmatched questions return a coverage gap; the disclaimer is shown.

### FR-012 Roadmap generation — Pass (LLM plan: Blocked)
* **Source:** `agents/strategy_roadmap/planner.py`, `agents/strategy_roadmap/agent.py`, `tasks/models.py`, `tasks/services.py`; `components/sections/RoadmapSection.tsx`, `pages/business/Roadmap.tsx`
* **Tests:** `test_roadmap_has_three_phases_grounded_tasks_and_valid_dependencies`, `test_validate_plan_rejects_ungrounded_and_cyclic_tasks`, `test_planner_without_analysis_creates_evidence_gathering_tasks`; evaluation `roadmap` 21/21; `bakery-journey.spec.ts`, `recovery-and-revisions.spec.ts`
* **Expected:** prioritised, measurable tasks grounded in the profile and analysis, in days 1–30, 31–60, 61–90.
* **Actual:** three windows with priorities, success criteria, dependencies and source references (requirement, calculation, finding or goal).

### FR-013 Results workspace — Pass
* **Source:** `reports/builder.py`, `reports/compare.py`, `reports/views.py`, `agents/views.py` (runs); `pages/business/Analysis.tsx`, `RunDetail.tsx`, `Reports.tsx`, `ReportDetail.tsx`, `Overview.tsx`
* **Tests:** `test_report_contains_evidence_and_official_sources`, `test_report_versions_compare_and_isolation`; `bakery-journey.spec.ts`, `recovery-and-revisions.spec.ts`
* **Expected:** the owner can inspect saved analysis, run history and partial reports, and retry one failure.
* **Actual:** run history lists module states; each report tab (market, competitors, financials, requirements, roadmap, evidence) renders; a partial report is reopened, one module retried, and a new version saved while the first is kept; versions compare.

### FR-014 Conversation continuity — Pass (LLM answers: Blocked)
* **Source:** `conversations/followup.py`, `conversations/views.py`; `pages/business/Chat.tsx`
* **Tests:** `test_followups_use_saved_context_and_persist`, `test_conversations_are_isolated`, `test_profile_update_from_chat_keeps_confirmed_version`, `test_diagnosis_asks_for_breakdown_before_advice`, `test_missing_volume_question_does_not_repeat_the_unit`; `daily-operations.spec.ts`, `profiles.spec.ts`
* **Expected (PRD §27.4 step 1):** follow-ups use saved context; only the active business's facts and tasks appear.
* **Actual:** context survives reload; saved figures are reused in a new conversation; "What should I do this week?" lists only the active business's tasks; "Sales fell last month" routes to diagnosis.

### FR-015 Task tracking — Pass
* **Source:** `tasks/models.py`, `tasks/views.py`, `tasks/services.py`; `pages/business/Tasks.tsx`
* **Tests:** `test_task_status_block_reason_and_persistence`, `test_circular_dependencies_rejected`, `test_task_validation_and_isolation`; `bakery-journey.spec.ts`, `daily-operations.spec.ts`; unit `schemas.test.ts` (`taskSchema`)
* **Expected:** status and due window persist; blocking needs a reason; circular dependencies are rejected.
* **Actual:** blocking without a reason is refused; the reason survives reload and filtering; a cycle returns "This would create a circular dependency."

### FR-016 Actual business records — Pass
* **Source:** `finance/models.py`, `finance/services.py`, `finance/views.py`; `pages/business/Financials.tsx` (Actuals), `pages/business/Performance.tsx`
* **Tests:** `test_cash_flow_prd_scenario_via_api`, `test_record_validation`, `test_cash_flow_prd_example_and_correction`, `test_cash_flow_excludes_unpaid_and_estimates_and_rejects_mixed_currency`, `test_cash_flow_for_a_new_business_has_zero_opening_cash`; `daily-operations.spec.ts`
* **Expected (PRD §27.4 step 2):** ₹500 opening + ₹2,000 received − ₹750 paid → ₹1,250 net, ₹1,750 closing; unpaid and estimates excluded; mixed currency rejected; correction to ₹800 → ₹1,700.
* **Actual:** exactly these values in the browser, including after reload; the mixed-currency record returns 400.

### FR-017 Roadmap revision — Pass
* **Source:** `agents/orchestrator.py` (`request_roadmap_revision`), `tasks/services.py`, `tasks/views.py`; `pages/business/Roadmap.tsx`
* **Tests:** `test_revision_reject_then_approve_preserves_completed`; `bakery-journey.spec.ts`, `recovery-and-revisions.spec.ts`
* **Expected (PRD §27.4 step 3):** reject once — current plan unchanged; approve a second proposal — completed tasks preserved, differences shown.
* **Actual:** after rejecting version 2 the plan stays at version 1; version 3 shows added/changed/removed tasks and, once approved, becomes current; the completed task stays completed.

### FR-018 PDF export — Pass
* **Source:** `reports/pdf.py`, `reports/views.py`, `accounts/views.py` (JSON export)
* **Tests:** `test_pdf_export_includes_key_sections`, `test_pdf_contents_currency_labels_evidence_warnings_assumptions_and_roadmap` (extracts the PDF text); `bakery-journey.spec.ts`, `recovery-and-revisions.spec.ts`
* **Expected:** export includes evidence, assumptions and the roadmap; both versions exportable.
* **Actual:** the extracted PDF text contains the currency, creation date, profile labels, metrics with formulas, inputs, requirement labels with official links, the roadmap, warnings, assumptions and evidence with access dates; owner text such as "Rent & salaries" renders as typed. Browser downloads of version 1 and the latest version are valid PDFs. (Fixed during this check: raw keys such as `phone_whatsapp`, a duplicated currency code and unescaped `&` in table cells.)

### FR-019 Multiple businesses — Pass
* **Source:** `common/scoping.py`, `businesses/views.py`, `accounts/services.py`; `components/layout/AppShell.tsx` (switcher), `pages/app/AppHome.tsx`
* **Tests:** `test_multiple_businesses_are_isolated`, `test_other_owner_gets_404`, `test_account_export_contains_all_data_without_secrets`, `test_account_deletion_revokes_sessions_and_data`, `test_workspace_delete_and_overview`; `daily-operations.spec.ts` (2 tests)
* **Expected (PRD §27.3 step 5, §27.4 steps 1 and 5):** isolated workspaces; another owner gets 404 for a report ID; export and deletion work and the other account still works.
* **Actual:** a draft is resumed, edited and switched; another owner sees "Page not found" and gets 404 for the report, its PDF and the business; the export contains only that owner's data; deletion signs out every session and the first owner is unaffected.

### FR-020 Notifications — Pass
* **Source:** `notifications/models.py`, `notifications/scheduler.py`, `notifications/views.py`, `notifications/management/commands/run_scheduler.py`; `pages/business/BusinessSettings.tsx`, `pages/app/Notifications.tsx`
* **Tests:** `test_reminder_at_0900_local_fires_once_and_respects_opt_out`, `test_opted_out_user_gets_nothing`, `test_time_zone_aware_schedule`, `test_stale_requirement_review_reminder`, `test_invalid_reminder_input`; `phase3.spec.ts`
* **Expected (PRD §27.5 step 1):** a 09:00 local reminder run twice produces one notification; disabling stops the next one; stale records are flagged.
* **Actual:** next run is 09:00 Asia/Kolkata; the first scheduler pass creates the notification and the second none; marking read works; after opting out the next occurrence creates nothing; 90-day-old records trigger a review reminder (backend test).

### FR-021 Integrations — Pass (live accounting provider: Blocked)
* **Source:** `integrations/importer.py`, `integrations/connectors.py`, `integrations/crypto.py`, `integrations/views.py`; `pages/business/Integrations.tsx`
* **Tests:** `test_csv_preview_commit_and_duplicate_prevention`, `test_csv_missing_columns_and_wrong_file`, `test_sandbox_connector_sync_disconnect`; `phase3.spec.ts`
* **Expected (PRD §27.5 step 2):** preview valid rows and line errors; write only confirmed rows; each source ID once; flag changed values; never write back; read-only connector with disconnect clearing credentials.
* **Actual:** 2 valid rows and 4 line errors in preview, nothing written before confirmation; re-import counts both as duplicates; a changed amount is flagged and applied only on approval; the sandbox adapter (scope `read:transactions`, encrypted token) imports 5 rows once, re-sync finds 5 duplicates, disconnect clears credentials and stops sync. **Live provider:** not available; marked blocked as the PRD allows.

### FR-022 Forecasting — Pass
* **Source:** `analytics/forecasting.py`, `analytics/views.py`; `pages/business/Performance.tsx`
* **Tests:** `test_forecast_prd_example_beats_baseline`, `test_flat_series_tie_is_suppressed`, `test_insufficient_or_gappy_history_is_ineligible`, `test_forecast_api_with_imported_history`; `phase3.spec.ts`
* **Expected (PRD §27.5 steps 3–4):** needs 12 consecutive months; six repetitions of ₹100, ₹200 → method error ₹66.67 vs baseline ₹100, forecast ₹166.67; a flat series ties and is suppressed.
* **Actual:** "Not enough history" without data; ₹166.67 shown with MAE ₹66.67 vs ₹100.00, method, date range and range; the flat series is "Forecast suppressed".
