# Database schema

Generated from the Django models by `backend/scripts/generate_docs.py`; do not edit by hand.
All tables are created by the migrations in `backend/apps/*/migrations/` and work on SQLite (local) and PostgreSQL.
Money is stored as fixed-point decimals, timestamps in UTC, and every business-owned row references its workspace,
which is how account isolation is enforced (see ARCHITECTURE.md).

## Accounts (`apps.accounts`)

### User — table `accounts_user`

Account identity (PRD §17 User/Account).

| Column | Type | Null | Notes |
|---|---|---|---|
| `password` | CharField | no | max 128 |
| `last_login` | DateTimeField | yes |  |
| `is_superuser` | BooleanField | no | default False; Designates that this user has all permissions without explicitly assigning them. |
| `is_staff` | BooleanField | no | default False; Designates whether the user can log into this admin site. |
| `is_active` | BooleanField | no | default True; Designates whether this user should be treated as active. Unselect this instead of deleting accounts. |
| `date_joined` | DateTimeField | no | default now() |
| `id` | UUIDField | no | primary key; default uuid4() |
| `email` | CharField | no | unique; max 254 |
| `full_name` | CharField | no | max 150 |
| `auth_provider` | CharField | no | max 30; default 'password' |
| `status` | CharField | no | max 20; choices: active, deactivated; default User.Status.ACTIVE |
| `created_at` | DateTimeField | no |  |

- Many-to-many: `groups` → Group (table `accounts_user_groups`); `user_permissions` → Permission (table `accounts_user_user_permissions`)
- Default ordering: email

## Business workspaces (`apps.businesses`)

### Workspace — table `businesses_workspace`

A business workspace owned by one user (PRD §18.3 Workspace; FR-001, FR-019).

| Column | Type | Null | Notes |
|---|---|---|---|
| `id` | UUIDField | no | primary key; default uuid4() |
| `owner_id` | FK → User | no | on delete CASCADE |
| `name` | CharField | no | max 120 |
| `currency` | CharField | no | max 3; default 'INR' |
| `locale` | CharField | no | max 16; default 'en-IN' |
| `timezone` | CharField | no | max 64; default 'Asia/Kolkata' |
| `status` | CharField | no | max 20; choices: active, archived; default Workspace.Status.ACTIVE |
| `onboarding_status` | CharField | no | max 20; choices: not_started, in_progress, awaiting_review, confirmed; default Workspace.OnboardingStatus.NOT_STARTED |
| `created_at` | DateTimeField | no |  |
| `updated_at` | DateTimeField | no |  |

- Index `businesses__owner_i_f3fee5_idx` on owner, status
- Default ordering: -updated_at

### BusinessProfile — table `businesses_businessprofile`

The current working (draft) profile with per-fact provenance (PRD §17 BusinessProfile).

| Column | Type | Null | Notes |
|---|---|---|---|
| `id` | BigAutoField | no | primary key |
| `workspace_id` | one-to-one → Workspace | no | on delete CASCADE; unique |
| `facts` | JSONField | no | default dict() |
| `onboarding_state` | JSONField | no | default dict() |
| `draft_revision` | PositiveIntegerField | no | default 0 |
| `based_on_version_id` | FK → ProfileVersion | yes | on delete SET_NULL |
| `updated_at` | DateTimeField | no |  |

### ProfileVersion — table `businesses_profileversion`

An immutable, confirmed profile snapshot (PRD §18.3 ProfileVersion).

| Column | Type | Null | Notes |
|---|---|---|---|
| `id` | UUIDField | no | primary key; default uuid4() |
| `workspace_id` | FK → Workspace | no | on delete CASCADE |
| `revision` | PositiveIntegerField | no |  |
| `data` | JSONField | no |  |
| `facts` | JSONField | no |  |
| `completeness` | FloatField | no | default 0 |
| `change_summary` | JSONField | no | default list() |
| `confirmed_at` | DateTimeField | no |  |
| `confirmed_by_id` | FK → User | yes | on delete SET_NULL |

- Constraint `uniq_profile_revision` (UniqueConstraint: workspace, revision)
- Default ordering: -revision

## Conversations (`apps.conversations`)

### Conversation — table `conversations_conversation`

A business-scoped conversation (PRD §17 Conversation; FR-002, FR-014).

| Column | Type | Null | Notes |
|---|---|---|---|
| `id` | UUIDField | no | primary key; default uuid4() |
| `workspace_id` | FK → Workspace | no | on delete CASCADE |
| `kind` | CharField | no | max 20; choices: onboarding, followup; default Conversation.Kind.FOLLOWUP |
| `title` | CharField | no | max 160 |
| `status` | CharField | no | max 20; choices: active, archived; default Conversation.Status.ACTIVE |
| `context` | JSONField | no | default dict(); Short-term memory, e.g. figures stated earlier in this chat. |
| `created_at` | DateTimeField | no |  |
| `updated_at` | DateTimeField | no |  |

- Index `conversatio_workspa_9bc1e0_idx` on workspace, kind
- Default ordering: -updated_at

### Message — table `conversations_message`

| Column | Type | Null | Notes |
|---|---|---|---|
| `id` | UUIDField | no | primary key; default uuid4() |
| `conversation_id` | FK → Conversation | no | on delete CASCADE |
| `role` | CharField | no | max 20; choices: user, assistant, system |
| `content` | TextField | no |  |
| `metadata` | JSONField | no | default dict() |
| `created_at` | DateTimeField | no |  |

- Default ordering: created_at

## Background jobs (`apps.jobs`)

### BackgroundJob — table `jobs_backgroundjob`

Database-backed job queue row (PRD §19.2: database-backed worker from Phase 1).

| Column | Type | Null | Notes |
|---|---|---|---|
| `id` | UUIDField | no | primary key; default uuid4() |
| `kind` | CharField | no | max 80 |
| `payload` | JSONField | no | default dict() |
| `status` | CharField | no | max 20; choices: queued, running, succeeded, failed, cancelled; default BackgroundJob.Status.QUEUED |
| `priority` | IntegerField | no | default 100 |
| `attempts` | PositiveIntegerField | no | default 0 |
| `max_attempts` | PositiveIntegerField | no | default 1 |
| `run_after` | DateTimeField | no | default now() |
| `locked_at` | DateTimeField | yes |  |
| `locked_by` | CharField | no | max 120 |
| `last_error` | TextField | no |  |
| `dedupe_key` | CharField | yes | unique; max 200 |
| `created_at` | DateTimeField | no |  |
| `updated_at` | DateTimeField | no |  |
| `finished_at` | DateTimeField | yes |  |

- Index `jobs_backgr_status_df995a_idx` on status, run_after, priority
- Default ordering: priority, created_at

## AI agents and orchestrator (`apps.agents`)

### AnalysisRun — table `agents_analysisrun`

One orchestrated analysis request (PRD §18.3 AnalysisRun).

| Column | Type | Null | Notes |
|---|---|---|---|
| `id` | UUIDField | no | primary key; default uuid4() |
| `workspace_id` | FK → Workspace | no | on delete CASCADE |
| `profile_version_id` | FK → ProfileVersion | no | on delete RESTRICT |
| `goals` | JSONField | no | default list() |
| `question` | TextField | no |  |
| `trigger` | CharField | no | max 20; choices: user, chat, revision; default AnalysisRun.Trigger.USER |
| `status` | CharField | no | max 20; choices: not_started, queued, running, completed, partial, failed, needs_input; default ExecutionStatus.QUEUED |
| `request_key` | CharField | yes | max 128 |
| `payload_hash` | CharField | no | max 64 |
| `routing` | JSONField | no | default dict() |
| `summary` | JSONField | no | default dict() |
| `external_calls_used` | PositiveIntegerField | no | default 0 |
| `pass_count` | PositiveIntegerField | no | default 0 |
| `is_demo` | BooleanField | no | default False |
| `created_by_id` | FK → User | yes | on delete SET_NULL |
| `created_at` | DateTimeField | no |  |
| `started_at` | DateTimeField | yes |  |
| `finished_at` | DateTimeField | yes |  |

- Constraint `uniq_run_request_key` (UniqueConstraint: workspace, request_key)
- Default ordering: -created_at

### AgentExecution — table `agents_agentexecution`

One attempt of one specialist module within a run (PRD §17 AgentExecution, §12.5).

| Column | Type | Null | Notes |
|---|---|---|---|
| `id` | UUIDField | no | primary key; default uuid4() |
| `run_id` | FK → AnalysisRun | yes | on delete CASCADE |
| `workspace_id` | FK → Workspace | no | on delete CASCADE |
| `agent_key` | CharField | no | max 60 |
| `status` | CharField | no | max 20; choices: not_started, queued, running, completed, partial, failed, needs_input; default ExecutionStatus.QUEUED |
| `attempt` | PositiveIntegerField | no | default 1 |
| `is_current` | BooleanField | no | default True |
| `input_version` | CharField | no | max 120 |
| `input` | JSONField | no | default dict() |
| `output` | JSONField | no | default dict() |
| `error` | JSONField | no | default dict() |
| `warnings` | JSONField | no | default list() |
| `missing_inputs` | JSONField | no | default list() |
| `prompt_version` | CharField | no | max 60 |
| `schema_version` | CharField | no | max 60 |
| `provider` | JSONField | no | default dict() |
| `external_calls` | PositiveIntegerField | no | default 0 |
| `is_demo` | BooleanField | no | default False |
| `created_at` | DateTimeField | no |  |
| `started_at` | DateTimeField | yes |  |
| `finished_at` | DateTimeField | yes |  |
| `duration_ms` | PositiveIntegerField | yes |  |

- Index `agents_agen_run_id_d9defc_idx` on run, agent_key, is_current
- Index `agents_agen_workspa_0cbe83_idx` on workspace, agent_key
- Default ordering: created_at

### ProviderUsage — table `agents_providerusage`

External call accounting for token and API usage controls (PRD §12.4, §21).

| Column | Type | Null | Notes |
|---|---|---|---|
| `id` | BigAutoField | no | primary key |
| `user_id` | FK → User | yes | on delete SET_NULL |
| `workspace_id` | FK → Workspace | yes | on delete SET_NULL |
| `kind` | CharField | no | max 10; choices: llm, search, fetch |
| `provider` | CharField | no | max 60 |
| `model` | CharField | no | max 120 |
| `success` | BooleanField | no | default True |
| `prompt_tokens` | PositiveIntegerField | no | default 0 |
| `completion_tokens` | PositiveIntegerField | no | default 0 |
| `duration_ms` | PositiveIntegerField | no | default 0 |
| `error_code` | CharField | no | max 60 |
| `created_at` | DateTimeField | no |  |

- Index `agents_prov_user_id_523ba9_idx` on user, kind, created_at

### EvaluationRun — table `agents_evaluationrun`

Result of the AI evaluation pipeline (PRD §23.3–23.4).

| Column | Type | Null | Notes |
|---|---|---|---|
| `id` | UUIDField | no | primary key; default uuid4() |
| `mode` | CharField | no | max 40 |
| `dataset_version` | CharField | no | max 40 |
| `results` | JSONField | no | default list() |
| `summary` | JSONField | no | default dict() |
| `passed` | BooleanField | no | default False |
| `created_at` | DateTimeField | no |  |

- Default ordering: -created_at

### RuntimeFlag — table `agents_runtimeflag`

Small key/value flags shared by web and worker processes.

| Column | Type | Null | Notes |
|---|---|---|---|
| `id` | BigAutoField | no | primary key |
| `key` | CharField | no | unique; max 80 |
| `value` | JSONField | no | default dict() |
| `updated_at` | DateTimeField | no |  |

## Research evidence (`apps.evidence`)

### ResearchEvidence — table `evidence_researchevidence`

A traceable source record (PRD §13.5, §17 ResearchEvidence).

| Column | Type | Null | Notes |
|---|---|---|---|
| `id` | UUIDField | no | primary key; default uuid4() |
| `workspace_id` | FK → Workspace | no | on delete CASCADE |
| `execution_id` | FK → AgentExecution | yes | on delete SET_NULL |
| `run_id` | FK → AnalysisRun | yes | on delete SET_NULL |
| `claim` | TextField | no |  |
| `source_title` | CharField | no | max 400 |
| `url` | CharField | no | max 1000 |
| `publisher` | CharField | no | max 200 |
| `source_type` | CharField | no | max 20; choices: web_search, official, library, user_provided, demo_fixture |
| `excerpt` | TextField | no |  |
| `accessed_at` | DateTimeField | no |  |
| `published_at` | CharField | no | max 60 |
| `geographic_relevance` | CharField | no | max 120 |
| `confidence` | CharField | no | max 10; choices: high, medium, low; default ResearchEvidence.Confidence.MEDIUM |
| `limitations` | TextField | no |  |
| `query` | CharField | no | max 300 |
| `is_demo` | BooleanField | no | default False |
| `created_at` | DateTimeField | no |  |

- Index `evidence_re_workspa_fc4b6b_idx` on workspace, source_type
- Default ordering: -accessed_at

### MarketFinding — table `evidence_marketfinding`

A market finding linked to evidence (PRD §17 MarketFinding, §13.2).

| Column | Type | Null | Notes |
|---|---|---|---|
| `id` | UUIDField | no | primary key; default uuid4() |
| `workspace_id` | FK → Workspace | no | on delete CASCADE |
| `execution_id` | FK → AgentExecution | yes | on delete SET_NULL |
| `category` | CharField | no | max 40 |
| `finding` | TextField | no |  |
| `label` | CharField | no | max 20; choices: fact, estimate, hypothesis, user_provided |
| `confidence` | CharField | no | max 10; default 'medium' |
| `assumptions` | JSONField | no | default list() |
| `is_demo` | BooleanField | no | default False |
| `created_at` | DateTimeField | no |  |

- Many-to-many: `evidence` → ResearchEvidence (table `evidence_marketfinding_evidence`)
- Default ordering: category, created_at

### Competitor — table `evidence_competitor`

A competitor record; unknown fields stay unknown (PRD §17 Competitor, §13.3, FR-009).

| Column | Type | Null | Notes |
|---|---|---|---|
| `id` | UUIDField | no | primary key; default uuid4() |
| `workspace_id` | FK → Workspace | no | on delete CASCADE |
| `name` | CharField | no | max 200 |
| `location` | CharField | no | max 200 |
| `website` | CharField | no | max 500 |
| `products` | JSONField | no | default list() |
| `pricing_evidence` | JSONField | no | default list() |
| `channels` | JSONField | no | default list() |
| `target_customers` | CharField | no | max 300 |
| `positioning` | TextField | no |  |
| `strengths` | JSONField | no | default list() |
| `weaknesses` | JSONField | no | default list() |
| `review_themes` | JSONField | no | default list() |
| `unknown_fields` | JSONField | no | default list() |
| `notes` | TextField | no |  |
| `origin` | CharField | no | max 20; choices: discovered, user_added; default Competitor.Origin.DISCOVERED |
| `is_active` | BooleanField | no | default True |
| `discovered_by_id` | FK → AgentExecution | yes | on delete SET_NULL |
| `is_demo` | BooleanField | no | default False |
| `created_at` | DateTimeField | no |  |
| `updated_at` | DateTimeField | no |  |
| `removed_at` | DateTimeField | yes |  |

- Many-to-many: `evidence` → ResearchEvidence (table `evidence_competitor_evidence`)
- Default ordering: name

## Finance (`apps.finance`)

### FinancialAssumption — table `finance_financialassumption`

Editable financial input with provenance (PRD §17 FinancialAssumption, §14.1).

| Column | Type | Null | Notes |
|---|---|---|---|
| `id` | UUIDField | no | primary key; default uuid4() |
| `workspace_id` | FK → Workspace | no | on delete CASCADE |
| `category` | CharField | no | max 30; choices: startup_cost, fixed_cost, variable_cost, price, volume, wastage, working_capital |
| `label` | CharField | no | max 120 |
| `product` | CharField | no | max 120; Product this per-unit value applies to. |
| `amount` | DecimalField | no | decimal(18,4) |
| `unit` | CharField | no | max 40 |
| `source_type` | CharField | no | max 20; choices: user_provided, sourced, assumed; default FinancialAssumption.SourceType.USER |
| `source_note` | CharField | no | max 300 |
| `effective_date` | DateField | yes |  |
| `created_at` | DateTimeField | no |  |
| `updated_at` | DateTimeField | no |  |

- Index `finance_fin_workspa_b8924b_idx` on workspace, category
- Default ordering: category, product, label

### FinancialResult — table `finance_financialresult`

A computed metric with its formula and input snapshot (PRD §17 FinancialResult).

| Column | Type | Null | Notes |
|---|---|---|---|
| `id` | UUIDField | no | primary key; default uuid4() |
| `workspace_id` | FK → Workspace | no | on delete CASCADE |
| `execution_id` | FK → AgentExecution | yes | on delete SET_NULL |
| `product` | CharField | no | max 120 |
| `metric` | CharField | no | max 60 |
| `value` | DecimalField | yes | decimal(24,6) |
| `unit` | CharField | no | max 20 |
| `formula_key` | CharField | no | max 60 |
| `input_snapshot` | JSONField | no | default dict() |
| `status` | CharField | no | max 20; default 'ok' |
| `reason` | CharField | no | max 300 |
| `calculated_at` | DateTimeField | no |  |

- Default ordering: -calculated_at

### CashBook — table `finance_cashbook`

Opening cash position used for cash-flow calculations (FR-016).

| Column | Type | Null | Notes |
|---|---|---|---|
| `id` | BigAutoField | no | primary key |
| `workspace_id` | one-to-one → Workspace | no | on delete CASCADE; unique |
| `opening_balance` | DecimalField | no | decimal(18,2); default 0 |
| `opening_date` | DateField | yes |  |
| `updated_at` | DateTimeField | no |  |

### FinancialRecord — table `finance_financialrecord`

An actual (or estimated) sale or expense (PRD §18 financial-records, FR-016).

| Column | Type | Null | Notes |
|---|---|---|---|
| `id` | UUIDField | no | primary key; default uuid4() |
| `workspace_id` | FK → Workspace | no | on delete CASCADE |
| `kind` | CharField | no | max 10; choices: sale, expense |
| `amount` | DecimalField | no | decimal(18,2) |
| `currency` | CharField | no | max 3 |
| `occurred_on` | DateField | no | Local business date of the transaction. |
| `settled` | BooleanField | no | default True; Sale received / expense paid. |
| `nature` | CharField | no | max 10; choices: actual, estimate; default FinancialRecord.Nature.ACTUAL |
| `category` | CharField | no | max 80 |
| `description` | CharField | no | max 300 |
| `source` | CharField | no | max 20; choices: manual, csv, integration; default FinancialRecord.Source.MANUAL |
| `source_key` | CharField | no | max 80; Import source identifier (connection). |
| `source_id` | CharField | no | max 120; Transaction ID in the source system. |
| `created_by_id` | FK → User | yes | on delete SET_NULL |
| `created_at` | DateTimeField | no |  |
| `updated_at` | DateTimeField | no |  |

- Constraint `uniq_imported_transaction` (UniqueConstraint: workspace, source_key, source_id)
- Index `finance_fin_workspa_818ff6_idx` on workspace, occurred_on
- Index `finance_fin_workspa_5fb90b_idx` on workspace, kind
- Default ordering: -occurred_on, -created_at

### ProgressRecord — table `finance_progressrecord`

A user-defined business metric value for a period (PRD §17 ProgressRecord).

| Column | Type | Null | Notes |
|---|---|---|---|
| `id` | UUIDField | no | primary key; default uuid4() |
| `workspace_id` | FK → Workspace | no | on delete CASCADE |
| `metric` | CharField | no | max 80 |
| `value` | DecimalField | no | decimal(18,4) |
| `unit` | CharField | no | max 30 |
| `period_start` | DateField | no |  |
| `period_end` | DateField | no |  |
| `source` | CharField | no | max 30; default 'manual' |
| `note` | CharField | no | max 300 |
| `recorded_at` | DateTimeField | no |  |

- Default ordering: -period_start, metric

## Business requirements (`apps.requirements`)

### RequirementLibraryEntry — table `requirements_requirementlibraryentry`

A reviewed requirement or scheme record with its official source (Phase 2 reviewed library).

| Column | Type | Null | Notes |
|---|---|---|---|
| `id` | UUIDField | no | primary key; default uuid4() |
| `key` | SlugField | no | unique; max 80 |
| `name` | CharField | no | max 200 |
| `kind` | CharField | no | max 20; choices: registration, tax, labour, labelling, local_permit, scheme |
| `level` | CharField | no | max 20; choices: central, state, local |
| `country` | CharField | no | max 60; default 'India' |
| `state` | CharField | no | max 80 |
| `city` | CharField | no | max 80 |
| `activities` | JSONField | no | default list(); Activity keys this entry covers, or ["*"]. |
| `evaluator` | CharField | no | max 60; Deterministic applicability rule in apps.requirements.rules. |
| `summary` | TextField | no |  |
| `conditions` | JSONField | no | default list() |
| `documents` | JSONField | no | default list() |
| `process` | TextField | no |  |
| `official_url` | CharField | no | max 500 |
| `source_title` | CharField | no | max 300 |
| `source_url` | CharField | no | max 500 |
| `source_publisher` | CharField | no | max 200 |
| `fees_time` | TextField | no | Only values stated in the cited source. |
| `warnings` | JSONField | no | default list() |
| `rule_params` | JSONField | no | default dict() |
| `reviewed_at` | DateField | no | Date the official source was last checked. |
| `reviewed_by` | CharField | no | max 120 |
| `last_checked_at` | DateTimeField | yes |  |
| `last_check_status` | CharField | no | max 60 |
| `is_active` | BooleanField | no | default True |
| `created_at` | DateTimeField | no |  |
| `updated_at` | DateTimeField | no |  |

- Default ordering: level, name

### LibraryPassage — table `requirements_librarypassage`

Indexed passage of a reviewed library entry used for retrieval (RAG).

| Column | Type | Null | Notes |
|---|---|---|---|
| `id` | UUIDField | no | primary key; default uuid4() |
| `entry_id` | FK → RequirementLibraryEntry | no | on delete CASCADE |
| `ordinal` | PositiveIntegerField | no |  |
| `heading` | CharField | no | max 120 |
| `text` | TextField | no |  |

- Constraint `uniq_passage_ordinal` (UniqueConstraint: entry, ordinal)
- Default ordering: entry, ordinal

### BusinessRequirement — table `requirements_businessrequirement`

A requirement evaluated for one business (PRD §15.3, §17 BusinessRequirement, FR-011).

| Column | Type | Null | Notes |
|---|---|---|---|
| `id` | UUIDField | no | primary key; default uuid4() |
| `workspace_id` | FK → Workspace | no | on delete CASCADE |
| `execution_id` | FK → AgentExecution | yes | on delete SET_NULL |
| `library_entry_id` | FK → RequirementLibraryEntry | yes | on delete SET_NULL |
| `kind` | CharField | no | max 20; default 'registration' |
| `name` | CharField | no | max 200 |
| `jurisdiction` | CharField | no | max 200 |
| `status` | CharField | no | max 30; choices: mandatory_verified, conditional, recommended, not_applicable, needs_confirmation |
| `reason` | TextField | no |  |
| `conditions` | JSONField | no | default list() |
| `documents` | JSONField | no | default list() |
| `process` | TextField | no |  |
| `official_url` | CharField | no | max 500 |
| `source_title` | CharField | no | max 300 |
| `verified_at` | DateField | yes |  |
| `fees_time` | TextField | no |  |
| `warnings` | JSONField | no | default list() |
| `missing_facts` | JSONField | no | default list() |
| `next_action` | TextField | no |  |
| `is_stale` | BooleanField | no | default False |
| `created_at` | DateTimeField | no |  |

- Default ordering: created_at

## Roadmap and tasks (`apps.tasks`)

### RoadmapVersion — table `tasks_roadmapversion`

A versioned roadmap plan (PRD §16, FR-012, FR-017). Revisions are proposals until approved.

| Column | Type | Null | Notes |
|---|---|---|---|
| `id` | UUIDField | no | primary key; default uuid4() |
| `workspace_id` | FK → Workspace | no | on delete CASCADE |
| `version` | PositiveIntegerField | no |  |
| `status` | CharField | no | max 20; choices: proposed, approved, rejected, superseded; default RoadmapVersion.Status.PROPOSED |
| `source_run_id` | FK → AnalysisRun | yes | on delete SET_NULL |
| `source_execution_id` | FK → AgentExecution | yes | on delete SET_NULL |
| `plan` | JSONField | no | default dict() |
| `rationale` | TextField | no |  |
| `diff` | JSONField | no | default dict() |
| `start_date` | DateField | yes |  |
| `is_demo` | BooleanField | no | default False |
| `created_at` | DateTimeField | no |  |
| `decided_at` | DateTimeField | yes |  |
| `decided_by_id` | FK → User | yes | on delete SET_NULL |
| `decision_note` | TextField | no |  |

- Constraint `uniq_roadmap_version` (UniqueConstraint: workspace, version)
- Default ordering: -version

### BusinessTask — table `tasks_businesstask`

An execution task (PRD §16.2 task fields; FR-015).

| Column | Type | Null | Notes |
|---|---|---|---|
| `id` | UUIDField | no | primary key; default uuid4() |
| `workspace_id` | FK → Workspace | no | on delete CASCADE |
| `roadmap_version_id` | FK → RoadmapVersion | yes | on delete SET_NULL |
| `spec_key` | CharField | no | max 120 |
| `title` | CharField | no | max 200 |
| `description` | TextField | no |  |
| `rationale` | TextField | no |  |
| `priority` | CharField | no | max 10; choices: critical, high, medium, low; default BusinessTask.Priority.MEDIUM |
| `priority_reason` | CharField | no | max 300 |
| `status` | CharField | no | max 20; choices: not_started, in_progress, blocked, completed, cancelled; default BusinessTask.Status.NOT_STARTED |
| `blocked_reason` | CharField | no | max 500 |
| `phase` | CharField | no | max 20; choices: days_1_30, days_31_60, days_61_90, unscheduled; default BusinessTask.Phase.UNSCHEDULED |
| `due_start_day` | PositiveIntegerField | yes |  |
| `due_end_day` | PositiveIntegerField | yes |  |
| `due_date` | DateField | yes |  |
| `effort` | CharField | no | max 120 |
| `success_criteria` | TextField | no |  |
| `source_refs` | JSONField | no | default list() |
| `notes` | TextField | no |  |
| `origin` | CharField | no | max 20; choices: roadmap, user; default BusinessTask.Origin.USER |
| `order` | PositiveIntegerField | no | default 0 |
| `created_at` | DateTimeField | no |  |
| `updated_at` | DateTimeField | no |  |
| `started_at` | DateTimeField | yes |  |
| `completed_at` | DateTimeField | yes |  |

- Many-to-many: `dependencies` → BusinessTask (table `tasks_businesstask_dependencies`)
- Index `tasks_busin_workspa_8f31f1_idx` on workspace, status
- Index `tasks_busin_workspa_b63ea4_idx` on workspace, spec_key
- Default ordering: phase, order, created_at

## Reports (`apps.reports`)

### BusinessReport — table `reports_businessreport`

Versioned analysis snapshot (PRD §17 BusinessReport; FR-013, FR-018). Never overwritten.

| Column | Type | Null | Notes |
|---|---|---|---|
| `id` | UUIDField | no | primary key; default uuid4() |
| `workspace_id` | FK → Workspace | no | on delete CASCADE |
| `run_id` | FK → AnalysisRun | yes | on delete SET_NULL |
| `profile_version_id` | FK → ProfileVersion | yes | on delete SET_NULL |
| `version` | PositiveIntegerField | no |  |
| `status` | CharField | no | max 20; choices: complete, partial, needs_input, failed |
| `title` | CharField | no | max 200 |
| `sections` | JSONField | no | default dict() |
| `warnings` | JSONField | no | default list() |
| `assumptions` | JSONField | no | default list() |
| `is_demo` | BooleanField | no | default False |
| `created_at` | DateTimeField | no |  |

- Constraint `uniq_report_version` (UniqueConstraint: workspace, version)
- Default ordering: -version

## Notifications (`apps.notifications`)

### NotificationPreference — table `notifications_notificationpreference`

Per-user, per-business notification preferences (FR-020). Reminders are opt-in.

| Column | Type | Null | Notes |
|---|---|---|---|
| `id` | BigAutoField | no | primary key |
| `user_id` | FK → User | no | on delete CASCADE |
| `workspace_id` | FK → Workspace | no | on delete CASCADE |
| `in_app_enabled` | BooleanField | no | default True |
| `task_reminders` | BooleanField | no | default False |
| `review_reminders` | BooleanField | no | default False |
| `reminder_time` | TimeField | no | default datetime.time(9, 0) |
| `timezone` | CharField | no | max 64; default 'Asia/Kolkata' |
| `updated_at` | DateTimeField | no |  |

- Constraint `uniq_notification_pref` (UniqueConstraint: user, workspace)

### Reminder — table `notifications_reminder`

A user-controlled reminder schedule evaluated by the scheduler (FR-020).

| Column | Type | Null | Notes |
|---|---|---|---|
| `id` | UUIDField | no | primary key; default uuid4() |
| `user_id` | FK → User | no | on delete CASCADE |
| `workspace_id` | FK → Workspace | no | on delete CASCADE |
| `kind` | CharField | no | max 30; choices: task_digest, task, weekly_review, requirement_review |
| `task_id` | FK → BusinessTask | yes | on delete CASCADE |
| `title` | CharField | no | max 200 |
| `local_time` | TimeField | no | default datetime.time(9, 0) |
| `weekdays` | JSONField | no | default list(); 0=Monday … 6=Sunday; empty means every day. |
| `timezone` | CharField | no | max 64; default 'Asia/Kolkata' |
| `enabled` | BooleanField | no | default True |
| `next_fire_at` | DateTimeField | yes |  |
| `last_fired_at` | DateTimeField | yes |  |
| `created_at` | DateTimeField | no |  |
| `updated_at` | DateTimeField | no |  |

- Index `notificatio_enabled_50da2b_idx` on enabled, next_fire_at
- Default ordering: local_time, created_at

### Notification — table `notifications_notification`

An in-app notification. ``dedupe_key`` guarantees one notification per occurrence.

| Column | Type | Null | Notes |
|---|---|---|---|
| `id` | UUIDField | no | primary key; default uuid4() |
| `user_id` | FK → User | no | on delete CASCADE |
| `workspace_id` | FK → Workspace | yes | on delete CASCADE |
| `reminder_id` | FK → Reminder | yes | on delete SET_NULL |
| `kind` | CharField | no | max 40 |
| `title` | CharField | no | max 200 |
| `body` | TextField | no |  |
| `link` | CharField | no | max 300 |
| `dedupe_key` | CharField | no | unique; max 200 |
| `read_at` | DateTimeField | yes |  |
| `created_at` | DateTimeField | no |  |

- Index `notificatio_user_id_47e85c_idx` on user, read_at
- Default ordering: -created_at

## Integrations (`apps.integrations`)

### IntegrationConnection — table `integrations_integrationconnection`

A read-only data source for a business (FR-021). Never writes back to the source.

| Column | Type | Null | Notes |
|---|---|---|---|
| `id` | UUIDField | no | primary key; default uuid4() |
| `workspace_id` | FK → Workspace | no | on delete CASCADE |
| `provider` | CharField | no | max 40; choices: csv_upload, sandbox_accounting |
| `display_name` | CharField | no | max 120 |
| `status` | CharField | no | max 20; choices: connected, disconnected, error; default IntegrationConnection.Status.CONNECTED |
| `scopes` | JSONField | no | default list() |
| `credentials_encrypted` | TextField | no |  |
| `account_label` | CharField | no | max 200 |
| `sync_cursor` | CharField | no | max 200 |
| `is_test_adapter` | BooleanField | no | default False |
| `connected_at` | DateTimeField | no |  |
| `disconnected_at` | DateTimeField | yes |  |
| `last_synced_at` | DateTimeField | yes |  |
| `last_error` | TextField | no |  |
| `created_by_id` | FK → User | yes | on delete SET_NULL |

- Default ordering: -connected_at

### ImportBatch — table `integrations_importbatch`

A previewed import. Only confirmed valid rows are written (FR-021).

| Column | Type | Null | Notes |
|---|---|---|---|
| `id` | UUIDField | no | primary key; default uuid4() |
| `workspace_id` | FK → Workspace | no | on delete CASCADE |
| `connection_id` | FK → IntegrationConnection | no | on delete CASCADE |
| `status` | CharField | no | max 20; choices: preview, committed, discarded; default ImportBatch.Status.PREVIEW |
| `filename` | CharField | no | max 200 |
| `rows` | JSONField | no | default list() |
| `summary` | JSONField | no | default dict() |
| `created_by_id` | FK → User | yes | on delete SET_NULL |
| `created_at` | DateTimeField | no |  |
| `committed_at` | DateTimeField | yes |  |

- Default ordering: -created_at

### ImportedTransaction — table `integrations_importedtransaction`

Maps a source transaction ID to the record created from it (duplicate prevention).

| Column | Type | Null | Notes |
|---|---|---|---|
| `id` | UUIDField | no | primary key; default uuid4() |
| `workspace_id` | FK → Workspace | no | on delete CASCADE |
| `connection_id` | FK → IntegrationConnection | no | on delete CASCADE |
| `source_key` | CharField | no | max 80 |
| `source_id` | CharField | no | max 120 |
| `record_id` | FK → FinancialRecord | yes | on delete SET_NULL |
| `value_hash` | CharField | no | max 64 |
| `last_values` | JSONField | no | default dict() |
| `pending_change` | JSONField | yes |  |
| `first_imported_at` | DateTimeField | no |  |
| `last_seen_at` | DateTimeField | no |  |

- Constraint `uniq_import_source_id` (UniqueConstraint: workspace, source_key, source_id)

## Analytics and forecasting (`apps.analytics`)

### AnalyticsEvent — table `analytics_analyticsevent`

Product analytics event (PRD §25). Properties must not contain sensitive business details.

| Column | Type | Null | Notes |
|---|---|---|---|
| `id` | BigAutoField | no | primary key |
| `name` | CharField | no | max 60 |
| `user_id` | FK → User | yes | on delete SET_NULL |
| `workspace_id` | FK → Workspace | yes | on delete SET_NULL |
| `properties` | JSONField | no | default dict() |
| `created_at` | DateTimeField | no |  |

- Index `analytics_a_name_3ed2f9_idx` on name, created_at
- Default ordering: -created_at

### ForecastEvaluation — table `analytics_forecastevaluation`

Forecast eligibility, backtest and decision record (FR-022, PRD §27.5).

| Column | Type | Null | Notes |
|---|---|---|---|
| `id` | UUIDField | no | primary key; default uuid4() |
| `workspace_id` | FK → Workspace | no | on delete CASCADE |
| `metric` | CharField | no | max 40; default 'monthly_sales' |
| `currency` | CharField | no | max 3 |
| `method` | CharField | no | max 60 |
| `baseline` | CharField | no | max 60 |
| `status` | CharField | no | max 20; choices: shown, suppressed, ineligible |
| `reason` | TextField | no |  |
| `history_start` | DateField | yes |  |
| `history_end` | DateField | yes |  |
| `months_used` | PositiveIntegerField | no | default 0 |
| `series` | JSONField | no | default list() |
| `backtest` | JSONField | no | default list() |
| `mae_method` | DecimalField | yes | decimal(18,4) |
| `mae_baseline` | DecimalField | yes | decimal(18,4) |
| `forecast_month` | DateField | yes |  |
| `forecast_value` | DecimalField | yes | decimal(18,4) |
| `uncertainty` | JSONField | no | default dict() |
| `limitations` | JSONField | no | default list() |
| `thresholds` | JSONField | no | default dict() |
| `created_at` | DateTimeField | no |  |

- Default ordering: -created_at
