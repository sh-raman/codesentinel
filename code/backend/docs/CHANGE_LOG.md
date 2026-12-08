# CodeSentinel AI — Backend Change Log

## Phase 7: End-to-End Verification Pipeline Orchestration (2026-12-07)

### Summary
Implemented `VerificationOrchestrationService` (`pipeline/verification_orchestrator.py`), `VerificationPipelineReport` & `VerificationRunRequest` schemas (`schemas/verification.py`), `POST /api/v1/verification/run` and `GET /api/v1/verification/{run_id}` routes (`routes/verification.py`), registered `verification.router` in `main.py`, fixed self-referential function imports in `testing/hypothesis/test_builder.py` (`from subject_mod import {function_name}`), and added end-to-end tests in `tests/test_verification_pipeline.py`.

### Architecture & Design Decisions
1. **Composition Over Duplication:** `VerificationOrchestrationService` delegates directly to Phase 3 (`AnalysisService`), Phase 4 (`PropertyGenerationService`), Phase 5 (`PropertyValidationService`), and Phase 6 (`TestExecutionService`) without rewriting module logic or executing submitted Python in the host FastAPI process.
2. **Controlled Failure & Scientific Integrity:** Syntax errors, LLM configuration/timeout/empty-output errors, all-rejected properties, partial execution outcomes, and worker unavailability produce honest `overallOutcome` values (`syntax_invalid`, `failed`, `inconclusive`, `partially_completed`, `completed_with_findings`, `completed`) and always include `scientificDisclaimer` (`isMock=false`).
3. **Idempotency & Full Evidence Reload:** Optional `idempotencyKey` is stored in `verification_runs.execution_metadata`, and `session.expire_all()` is called before `VerificationRunRepository.get_with_full_evidence()` to assemble the complete report cleanly within `expire_on_commit=False` sessions.

### Known Limitations
- **Synchronous Request Lifecycle:** `POST /api/v1/verification/run` runs all stages inline and awaits the isolated worker before returning; end-to-end latency scales with LLM response time, property count, Hypothesis `maxExamples`, and mutation execution.
- **Parameter Strategy Coverage (`testing/hypothesis/strategies.py`):** Supports `int`, `float` (excluding NaN/Inf), `bool`, `str`, `bytes`, `None`, `list`/`List`/`Sequence`, `set`/`Set`, `dict`/`Dict`, `tuple`/`Tuple`, `Optional`, `Union`, and `A | B` up to depth 4, plus bounded primitive fallback for unannotated parameters. `Any`, custom classes/types, callables, generators/iterators, and depth > 4 annotations are reported under `unsupportedOrInconclusive`.
- **Verification Scope:** Experimental Hypothesis testing provides finite empirical evidence, never mathematical proof of correctness (`summary.scientificDisclaimer`).

### Verification Executed (Combined Phases 1–7 Suite)
- `uv run pytest`: **90 passed in 9.47s**, 0 warnings, 0 skipped (distinguished from Phase 6's original 75-test suite by the addition of Phase 6.1 audit tests and Phase 7 E2E tests in `tests/test_verification_pipeline.py`)
- `uv run ruff check .`: All checks passed
- `uv run ruff format --check .`: 117 files already formatted
- `uv run alembic check`: Passed (`No new upgrade operations detected.`)
- `docker build -t codesentinel-worker:phase6 ./worker` & `docker compose build`: Passed

---

## Phase 6: Isolated Python Execution, Hypothesis Testing & Evidence Persistence (2026-12-07)

### Summary
Added `hypothesis==6.170.32`, built the hardened `codesentinel-worker:phase6` container image (`worker/Dockerfile`, `worker/runner.py`), implemented `DockerWorkerClient` and JSON stdin/stdout protocol (`execution/`), Hypothesis strategy builder, AST-whitelisted property compiler, trusted harness generator, isolated mutation executor (`testing/`), `TestExecutionService` (`pipeline/test_execution_service.py`), `/api/v1/executions/*` routes (`routes/executions.py`), and 8 new test cases including live isolated Docker worker verification.

### Verification Executed (Original Phase 6 Baseline)
- `uv run pytest`: 75 passed, 0 warnings (original Phase 6 baseline, prior to Phase 6.1 audit and Phase 7 E2E additions; includes live `codesentinel-worker:phase6` container tests for Hypothesis pass/fail/shrinking, oracle check, mutation kill, UID 10001, read-only rootfs, `--network=none`, and timeout termination)
- `uv run ruff check .`: All checks passed
- `uv run ruff format --check .`: 112 files already formatted
- `uv run alembic check`: Passed (`No new upgrade operations detected.`)
- `docker build -t codesentinel-worker:phase6 ./worker`: Passed (`0760e21f23be`)

---

## Phase 5: General-Purpose Semantic Property Validation Engine (2026-12-07)

### Summary
Implemented a pluggable, algorithm-agnostic property validation engine under `src/codesentinel/validation/` with 7 independent validators (`structural`, `source_evidence`, `assumption`, `consistency`, `testability`, `reference_oracle`, `mutation`), `PropertyValidationService`, `POST /api/v1/properties/validate`, `GET /api/v1/properties/{property_id}/validations`, and 11 new unit/generalization/API/security tests.

### Architecture & Design Decisions
1. **No Algorithm Hardcoding:** Validators inspect Phase 3 AST payloads, function signatures, formal expressions (`ast.parse(..., mode="eval")`), and source slices generically for any valid Python function.
2. **Static vs Experimental Separation:** `execution_valid` is always `False` and `experimentalValidation.status` is `"not_performed"` in Phase 5; no property is ever marked `experimentally_validated` without Phase 6 isolated runtime execution.
3. **Append-Only Persistence:** Reused `property_validations` (`attempt_number` incremented per run) and `semantic_properties.current_status` without requiring an Alembic migration.

### Verification Executed
- `uv run pytest`: 67 passed, 0 warnings
- `uv run ruff check .`: All checks passed
- `uv run ruff format --check .`: 94 files already formatted
- `uv run alembic check`: Passed (`No new upgrade operations detected.`)

---

## Phase 4: LLM Integration and Semantic Property Generation (2026-12-07)

### Summary
Added provider-independent LLM abstraction (`llm/base.py`, `llm/errors.py`, `llm/factory.py`), official `google-genai` Gemini adapter (`llm/providers/gemini_provider.py`), versioned injection-hardened prompts (`llm/prompts.py`), strict `extra="forbid"` output validation (`llm/schemas.py`), bounded Phase 3 context builder (`pipeline/context_builder.py`), `PropertyGenerationService` (`pipeline/property_generation_service.py`), `POST /api/v1/properties/generate` (`routes/properties.py`), deterministic `MockLLMProvider`, and 12 new automated tests.

### Architecture & Design Decisions
1. **Official SDK:** Added `google-genai==3.7.0` via `uv add google-genai` (no `requirements.txt`).
2. **Secret Protection:** `GEMINI_API_KEY` uses `SecretStr`, defaults to `None` (app starts without a key), is never logged or returned in API responses, and raises `LLMConfigurationError` (`503`) if generation is requested without credentials.
3. **No Schema Migration Needed:** Reused Phase 2's `semantic_properties` (`current_status="candidate"`, `property_metadata` JSON for provenance) and `pipeline_stages` (`stage_id="property_generation"`).
4. **Scientific Integrity:** Every generated property is assigned `status="candidate"`, and model-reported `confidence` is stored as metadata only — never treated as validation or proof.

### Verification Executed
- `uv run pytest`: 56 passed, 0 warnings (all automated LLM tests use `MockLLMProvider` or mocked `google-genai` client; live Gemini API was not called in automated tests)
- `uv run ruff check .`: All checks passed
- `uv run ruff format --check .`: 74 files already formatted
- `uv run alembic check`: Passed (`No new upgrade operations detected.`)

---

## Phase 3: Python Syntax Validation, AST Analysis & Analysis Persistence (2026-12-01)

### Summary
Implemented static Python input validation, syntax validation (`syntax_validator.py`), single-pass AST + `tokenize` structural extraction (`ast_analyzer.py`), FastAPI-independent `AnalysisService` with atomic persistence (`analysis_service.py`), Pydantic v2 analysis schemas (`schemas/analysis.py`), and `POST /api/v1/analyze` (`routes/analyze.py`).

### Architecture & Design Decisions
1. **No Alembic Migration Needed:** Reused Phase 2's `verification_runs.ast_summary_json`, `source_programs`, and `pipeline_stages` tables.
2. **Single-Parse Pipeline:** `validate_python_syntax()` returns the parsed `ast.Module` on success so `analyze_python_ast()` avoids re-parsing.
3. **Static-Only Security:** Zero `exec`, `eval`, `importlib`, or `subprocess` usage. Defaults, decorators, annotations, and return expressions are represented statically via `ast.unparse()`.
4. **Syntax-Invalid Policy:** `POST /api/v1/analyze` returns `HTTP 200` with `analysisStatus: "syntax_invalid"` and structured diagnostics (persisting `syntax_validation: failed` and `ast_analysis: skipped`), while empty/unsupported inputs return `422` and oversized inputs (> `MAX_SOURCE_LENGTH`, default `50000`) return `413`.

### Verification Executed
- `uv run pytest`: 44 passed, 0 warnings (syntax, AST, persistence, security, API, and Phase 1–2 regression tests)
- `uv run ruff check .`: All checks passed
- `uv run ruff format --check .`: 60 files already formatted
- `uv run alembic check`: Passed (`No new upgrade operations detected.`)

---

## Phase 2: Complete Database Architecture, SQLAlchemy Models & Persistence Layer (2026-11-30)

### Summary
Implemented the full SQLAlchemy 2.x async ORM schema (8 tables), async repository layer (8 repositories), SQLite foreign-key enforcement (`PRAGMA foreign_keys=ON`), Alembic domain migration (`3a772ec52dc1`), integration/migration tests, and updated database documentation.

### Architecture Decisions
1. **8 Normalized Tables:** `source_programs`, `verification_runs`, `pipeline_stages`, `semantic_properties`, `property_validations`, `test_executions`, `discovered_defects`, `counterexamples`.
2. **Evidence Preservation:** All foreign keys use `ON DELETE RESTRICT`; `verification_runs` supports soft deletion (`is_deleted`); `property_validations` and `pipeline_stages` preserve multi-attempt history via unique `(parent, attempt_number, ...)` constraints.
3. **Transaction Boundaries:** Repositories use `flush()` without implicit `commit()` so multi-entity workflows remain atomic.
4. **Alembic Authority:** Removed `init_db()` (`create_all`) from `main.py` lifespan; startup verifies connectivity while Alembic manages schema migrations.
5. **Safe Serialization:** Counterexamples are stored as `JSON` (never `pickle`, never executed).

### Verification Executed
- `uv run pytest`: 26 passed, 0 warnings (models, repositories, transactions, Alembic upgrade/downgrade/re-upgrade, Phase 1 regression tests)
- `uv run ruff check .`: All checks passed
- `uv run ruff format --check .`: 52 files already formatted
- `uv run alembic upgrade head` & `uv run alembic check`: Passed (`3a772ec52dc1 (head)`)

---

## Phase 1: Foundation, Database Infrastructure & Docker Setup (2026-11-29)

### Summary
Established the backend foundation under `code/backend/` using Python 3.11, `uv`, FastAPI, Pydantic v2, SQLAlchemy 2.x (async + `aiosqlite`), Alembic, Docker, pytest, and Ruff. No research-pipeline logic or frontend modifications were introduced.

### Architecture Decisions
1. **uv + `src/` layout:** Used `uv_build` with `module-name = "codesentinel"` and `dependency-groups.dev` in `pyproject.toml`, with `uv.lock` committed for reproducibility.
2. **Async SQLite (`aiosqlite` + `greenlet`):** Selected `sqlite+aiosqlite` via `sqlalchemy[asyncio]` so database I/O does not block FastAPI's event loop while keeping future PostgreSQL migration straightforward.
3. **camelCase JSON Aliases:** Configured Pydantic v2 aliases on `request.py` and `response.py` schemas to match `code/frontend/src/types/verification.ts` without modifying the frontend.
4. **Non-root Docker image:** Multi-stage `python:3.11-slim-bookworm` build running as `appuser` (UID 1001) with `PYTHONPATH="/app/src"` and a named volume (`codesentinel_data`) for SQLite persistence.
5. **No premature domain tables:** Kept `database/models/` as a documented stub for Phase 2 schema design.

### Dependencies Added
- Runtime: `fastapi`, `uvicorn[standard]`, `pydantic`, `pydantic-settings`, `sqlalchemy[asyncio]`, `alembic`, `httpx`, `aiosqlite`
- Dev: `pytest`, `pytest-asyncio`, `pytest-cov`, `ruff`

### Verification Executed
- `uv run pytest`: 17 passed, 0 warnings (isolated temporary SQLite database; `__test__ = False` added to `TestExecutionSummary` to prevent pytest collection warning)
- `uv run ruff check .`: All checks passed
- `uv run ruff format --check .`: 31 files already formatted
- `uv run alembic upgrade head` & `uv run alembic check`: Passed
- `docker compose config`: Valid
- `docker compose build` & `docker compose up -d`: Built `backend-backend:latest` cleanly after aligning builder `WORKDIR /app` so `.venv/bin/uvicorn` shebangs resolve in runtime; verified `GET /health` (200), `GET /api/v1/health` (200), non-root `uid=1001(appuser)`, SQLite persistence across `down`/`up` via `codesentinel_data`, clean startup logs, and clean shutdown (`docker compose down`)

### Known Limitations & Deferred Work
- Research pipeline stages (syntax, AST, LLM property generation, validation, Hypothesis testing, reporting) are deferred to Phase 2+.
- Domain ORM tables and initial data migrations are deferred to Phase 2.
- Untrusted code execution sandbox container is deferred to a future phase.
- Frontend remains in `VITE_USE_MOCK_API=true` mode until Phase 9 integration.
