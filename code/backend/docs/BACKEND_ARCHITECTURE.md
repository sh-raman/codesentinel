# CodeSentinel AI — Backend Architecture (Phases 1–7)

**Team ID:** MP2026CSE160  
**Project:** CodeSentinel AI: Autonomous AI Red-Team for Software Verification  
**Status:** Phases 1–7 Complete (End-to-end backend verification pipeline implemented; frontend integration pending Phase 8)

---

## 1. High-Level Overview

The backend is a Python 3.11 FastAPI application managed with `uv` (`pyproject.toml` + `uv.lock`). Phases 1–7 establish the FastAPI application shell, centralized configuration, Pydantic v2 contracts, SQLite + SQLAlchemy 2.x + Alembic database infrastructure, static syntax/AST analysis, LLM-based candidate property generation, general-purpose static property validation, isolated Docker Hypothesis & mutation execution, and end-to-end verification pipeline orchestration.

```text
code/backend/
├── pyproject.toml           # Project manifest, dependencies, Ruff & pytest config
├── uv.lock                  # Reproducible dependency lockfile
├── .python-version          # Pinned to 3.11
├── .env.example             # Documented environment variable template
├── alembic.ini              # Alembic configuration
├── migrations/              # Alembic migration environment & versions/
├── Dockerfile               # Multi-stage non-root backend container
├── docker-compose.yml       # Local backend + persistent SQLite volume
├── .dockerignore            # Excludes .venv, .env, data/, docs/, tests/
├── worker/                  # Hardened disposable Python/Hypothesis Docker worker
├── docs/                    # 9 backend Markdown documentation files
├── src/codesentinel/        # Application source package
│   ├── main.py              # FastAPI app factory, CORS, lifespan, error handler
│   ├── config.py            # pydantic-settings centralized configuration
│   ├── routes/              # Thin HTTP route adapters (health, analyze, properties, validation, executions, verification)
│   ├── schemas/             # Pydantic v2 request/response contracts (camelCase aliases)
│   ├── database/            # Async SQLAlchemy engine, Base, 8 ORM models, 8 repositories
│   ├── pipeline/            # Analysis, generation, validation, execution, and orchestration services
│   ├── llm/                 # Provider-independent LLM abstraction & Gemini adapter
│   ├── validation/          # 7-layer general-purpose static property validation engine
│   ├── execution/           # DockerWorkerClient, resource limits & stdin/stdout protocol
│   ├── testing/             # Hypothesis strategy builder, AST compiler, harness & mutation executor
│   ├── storage/             # Boundary package for persistence helpers
│   └── utils/               # Boundary package for shared utilities
└── tests/                   # pytest + HTTPX test suite (isolated temp SQLite + live Docker worker)
```

---

## 2. Application Entry Point (`src/codesentinel/main.py`)

`create_app()` constructs the `FastAPI` instance and exports `app = create_app()` for Uvicorn (`codesentinel.main:app`):
- **Lifespan (`lifespan`):** Logs startup metadata and calls `check_database_connectivity()` to verify SQLite connectivity. Schema creation and migrations are managed exclusively by Alembic (`uv run alembic upgrade head`).
- **CORS:** Configured via `settings.cors_origins_list` (defaulting to `http://localhost:5173,http://localhost:5174`) with `allow_credentials=False` (no authentication implemented).
- **Docs:** `/docs` and `/redoc` are enabled only when `APP_ENV=development`.
- **Error Handling:** A global exception handler catches unhandled exceptions, logs them server-side, and returns a sanitized `500` JSON payload without stack traces or internal paths.

---

## 3. Route Organization (`src/codesentinel/routes/`)

Routes are thin HTTP adapters with no business logic:
- `GET /health` (`health.router`): Lightweight liveness probe (`databaseStatus: "not_checked"`).
- `GET /api/v1/health` (`health.router_v1`): Versioned readiness probe executing `SELECT 1` via `check_database_connectivity()`, returning `200` (`ok`) or `503` (`degraded`).
- `POST /api/v1/analyze` (`analyze.router`): Static syntax validation and AST extraction.
- `POST /api/v1/properties/generate` (`properties.router`): LLM-based candidate semantic property generation.
- `POST /api/v1/properties/validate` & `GET /api/v1/properties/{property_id}/validations` (`validation.router`): Static property validation and append-only validation history.
- `POST /api/v1/executions/run`, `GET /api/v1/executions/{execution_id}`, `GET /api/v1/executions/run/{verification_run_id}`, & `GET /api/v1/executions/{execution_id}/counterexamples` (`executions.router`): Isolated Hypothesis & mutation execution and evidence retrieval.
- `POST /api/v1/verification/run` & `GET /api/v1/verification/{run_id}` (`verification.router`): End-to-end verification pipeline execution and full report retrieval.

---

## 4. Schema Organization (`src/codesentinel/schemas/`)

Pydantic v2 models align with the frontend TypeScript contracts in `code/frontend/src/types/verification.ts` and extend them for full pipeline evidence:
- `request.py`: `VerificationRequest`, `AnalyzeRequest`
- `response.py`: `HealthResponse`, `ErrorResponse`, `AstSummary`, `SemanticProperty`, `PropertyValidationStatus`, `TestExecutionSummary`, `DiscoveredDefect`, `PipelineStage`, `PipelineStageId`, `StageStatus`, `VerificationStatus`, `VerificationReport`
- `analysis.py`: `AnalysisResponse`, `SyntaxValidationResult`, `SyntaxErrorDetail`, `ProgramSummary`, `FunctionInfo`, `ClassInfo`, `ImportInfo`, `ControlFlowInfo`, `FunctionCallInfo`, `ReturnStatementInfo`
- `properties.py`: `PropertyGenerationRequest`, `PropertyGenerationResponse`, `GeneratedPropertyResponse`, `FunctionGenerationOutcome`
- `validation.py`: `PropertyValidationRequest`, `PropertyValidationBatchResponse`, `PropertyValidationResultItem`, `PropertyValidationHistoryItem`, `PropertyValidationHistoryResponse`, `ReferenceOracleInput`
- `executions.py`: `ExecutionRunRequest`, `ExecutionBatchResponse`, `ExecutionResultItem`, `ExecutionConfigInput`, `OracleSourceInput`, `DiscoveredDefectResponse`, `CounterexampleResponse`, `MutationOutcomeResponse`
- `verification.py`: `VerificationRunRequest`, `OverallVerificationOutcome`, `VerificationSummary`, `VerificationPipelineReport`

Internal Python attributes use `snake_case`, while JSON serialization uses `camelCase` aliases (`populate_by_name=True` and `by_alias=True`).

---

## 5. Database Layer (`src/codesentinel/database/`)

- **Engine & Driver:** Async SQLAlchemy 2.x (`create_async_engine`) with `aiosqlite`, `greenlet`, and `PRAGMA foreign_keys=ON` enforced on every SQLite connection.
- **Declarative Base:** `Base(DeclarativeBase)` in `database/base.py` with deterministic constraint naming conventions, `new_uuid()`, and `utc_now()`.
- **ORM Models (`database/models/`):** 8 normalized tables (`source_programs`, `verification_runs`, `pipeline_stages`, `semantic_properties`, `property_validations`, `test_executions`, `discovered_defects`, `counterexamples`) with `ON DELETE RESTRICT` foreign keys.
- **Repository Layer (`database/repositories/`):** 8 async repositories separating SQLAlchemy queries from routes and pipeline services. Repositories call `flush()` only — callers control transaction `commit()`/`rollback()` boundaries.
- **Session Lifecycle:** `get_db_session()` yields an `AsyncSession` per request with automatic rollback on error and closure on exit.
- **Migrations:** Alembic (`alembic.ini`, `migrations/env.py`) is the authoritative schema mechanism; `main.py` lifespan verifies connectivity without running `create_all()`.

---

## 6. Static Program Analysis & Persistence Flow (Phase 3)

- **`pipeline/syntax_validator.py`:** Validates Python syntax using `ast.parse(..., mode="exec")` without executing code, returning `SyntaxValidationOutcome` (including `parsed_tree` so valid code is parsed once).
- **`pipeline/ast_analyzer.py`:** Single-pass `ast.NodeVisitor` + `tokenize` comment counter extracting functions, classes, imports, control flow, function calls, return statements, and frontend-compatible `AstSummary`.
- **`pipeline/analysis_service.py`:** FastAPI-independent coordinator validating input bounds (`settings.max_source_length`, non-empty, `language == "python"`), running syntax validation and AST analysis, and persisting `SourceProgram`, `VerificationRun`, and `PipelineStageRecord` rows in a single atomic transaction.
- **`routes/analyze.py`:** Thin `POST /api/v1/analyze` HTTP adapter delegating to `AnalysisService`.

**Static-Analysis Security Boundary:** Submitted Python code is never executed, imported, or evaluated (`exec`, `eval`, `importlib`, `subprocess` are strictly forbidden).

---

## 7. LLM Integration & Semantic Property Generation (Phase 4)

- **`llm/base.py` & `llm/errors.py`:** Provider-independent `LLMProvider` protocol (`generate_structured`), `LLMGenerationRequest`/`LLMGenerationResponse`, and normalized errors (`LLMConfigurationError`, `LLMAuthenticationError`, `LLMRateLimitError`, `LLMTimeoutError`, `LLMProviderUnavailableError`, `LLMInvalidResponseError`).
- **`llm/providers/gemini_provider.py`:** Official `google-genai` SDK adapter (`client.aio.models.generate_content`) with `response_mime_type="application/json"`, configurable model/timeout, and bounded exponential-backoff retries on transient errors only (never retrying auth/config errors).
- **`llm/factory.py`:** `create_llm_provider()` selects the configured provider (`LLM_PROVIDER=gemini`) using `SecretStr`-wrapped `GEMINI_API_KEY`.
- **`llm/prompts.py` & `llm/schemas.py`:** Versioned prompt (`PROMPT_VERSION = "1.0.0"`) wrapping untrusted source slices in `<untrusted_python_code>` delimiters, plus strict `extra="forbid"` Pydantic validation (`parse_and_validate_llm_output`).
- **`pipeline/context_builder.py` & `pipeline/property_generation_service.py`:** Builds bounded per-function contexts from Phase 3 AST data (`verification_runs.ast_summary_json` + `source_programs.source_code`) and persists candidate `SemanticPropertyRecord` rows (`current_status="candidate"`) with provenance in `property_metadata`.
- **`routes/properties.py`:** Thin `POST /api/v1/properties/generate` adapter with FastAPI `get_llm_provider` dependency injection.

---

## 8. General-Purpose Property Validation Engine (Phase 5)

- **`validation/base.py`, `validation/models.py`, `validation/registry.py`:** Pluggable `PropertyValidator` protocol, shared `ValidationContext`/`ValidatorResult`/`ValidationFinding` contracts, controlled enums (`ValidatorOutcomeStatus`, `FindingSeverity`, `AssumptionClassification`, `TestabilityClassification`), and ordered `ValidatorRegistry`.
- **`validation/analyzers/evidence_analyzer.py`:** Algorithm-agnostic Phase 3 AST & `ast.parse(..., mode="eval")` helpers for resolving functions, parameters, line bounds, formal expression identifiers, and runtime I/O/state indicators.
- **`validation/validators/`:** Seven independent validators executed in order: `structural`, `source_evidence`, `assumption`, `consistency`, `testability`, `reference_oracle`, and `mutation`.
- **`validation/engine.py` & `pipeline/property_validation_service.py`:** `PropertyValidationEngine` synthesizes `overall_status` (`structurally_valid` or `rejected` — never `experimentally_validated` without runtime execution) and persists append-only `PropertyValidationRecord` history (`execution_valid=False`).
- **`routes/validation.py`:** Thin adapters for `POST /api/v1/properties/validate` and `GET /api/v1/properties/{property_id}/validations`.

---

## 9. Isolated Execution & Hypothesis Property-Based Testing (Phase 6)

- **`worker/Dockerfile` & `worker/runner.py`:** Minimal `python:3.11-slim-bookworm` + `hypothesis==6.170.32` container image running as non-root `workeruser` (`UID 10001`) via `python -I /worker/runner.py`. No database, no host mounts, no network, no secrets, and no `pickle`.
- **`execution/` (`worker_protocol.py`, `resource_limits.py`, `worker_client.py`):** Strict stdin/stdout JSON Pydantic protocol (`WorkerExecutionRequest` / `WorkerExecutionResponse`) and `DockerWorkerClient` enforcing `--network=none`, `--read-only`, `--tmpfs /tmp:rw,noexec,nosuid,size=32m`, `--cap-drop=ALL`, `--security-opt=no-new-privileges:true`, `--pids-limit=32`, `--memory=256m`, `--cpus=0.5`, concurrency semaphore, and `docker rm -f` timeout termination.
- **`testing/hypothesis/` (`strategies.py`, `property_compiler.py`, `test_builder.py`):** Maps Phase 3 parameter annotations to bounded Hypothesis strategies, compiles `formalRepresentation` via a strict AST whitelist (never `eval`/`exec` on host), and generates trusted `run_harness()` scripts.
- **`testing/mutation/executor.py`:** Deep-copies target function ASTs, validates mutated syntax, and executes mutants inside isolated workers (`killed` / `survived` / `inconclusive`).
- **`pipeline/test_execution_service.py` & `routes/executions.py`:** Orchestrates execution, persists `TestExecutionRecord`, `DiscoveredDefectRecord`, and `CounterexampleRecord` atomically, and exposes `POST /api/v1/executions/run`, `GET /api/v1/executions/{execution_id}`, `GET /api/v1/executions/run/{verification_run_id}`, and `GET /api/v1/executions/{execution_id}/counterexamples`.

---

## 10. End-to-End Pipeline Orchestration & Verification Reporting (Phase 7)

- **`schemas/verification.py`:** Defines `VerificationRunRequest`, `OverallVerificationOutcome` (`completed | completed_with_findings | partially_completed | inconclusive | failed | syntax_invalid`), `VerificationSummary` (including `scientificDisclaimer`), and `VerificationPipelineReport` with `camelCase` aliases.
- **`pipeline/verification_orchestrator.py`:** `VerificationOrchestrationService` coordinates Phases 3–6 and Stage 7 report aggregation in a single tracked `VerificationRun` without duplicating underlying service logic or executing submitted Python inside the FastAPI process.
  - Reuses `AnalysisService`, `PropertyGenerationService`, `PropertyValidationService`, and `TestExecutionService`.
  - Records chronological `PipelineStageRecord` transitions (`submission`, `syntax_validation`, `ast_analysis`, `property_generation`, `property_validation`, `property_testing`, `report_generation`) and skips downstream stages cleanly when syntax is invalid or LLM generation/validation yields no runnable properties.
  - Supports client `idempotencyKey` lookup via `verification_runs.execution_metadata` and reloads full evidence via `session.expire_all()` + `VerificationRunRepository.get_with_full_evidence()`.
  - Distinguishes controlled outcomes (`overallOutcome`) and records LLM provider/model/prompt version, worker container image/protocol version, and scientific disclaimer in `provenance` and `summary`.
- **`routes/verification.py`:** Exposes `POST /api/v1/verification/run` and `GET /api/v1/verification/{run_id}` with FastAPI dependency injection for `get_llm_provider` and `get_worker_client`.

### Synchronous Request Lifecycle & Implications
- `POST /api/v1/verification/run` executes all pipeline stages synchronously within a single HTTP request lifecycle and awaits the isolated Docker worker before returning `VerificationPipelineReport`.
- **Implications:** End-to-end latency scales with LLM generation latency, the number of validated properties, Hypothesis `maxExamples`, and whether `runMutations` is enabled. HTTP clients should configure generous request timeouts, and retries should supply `idempotencyKey` to reuse an existing run rather than duplicating LLM/Docker work. Asynchronous background job queueing is not implemented in Phase 7.

### Validation Distinction & Known Limitations
- **Static Validation vs. Experimental Validation vs. Mathematical Proof:**
  - *Static validation (Phase 5)* inspects AST evidence, formal syntax, assumptions, and testability without executing submitted code (`executionValid: false`, maximum status `structurally_valid`).
  - *Experimental validation (Phases 6–7)* runs finite Hypothesis tests and optional AST mutations inside isolated `codesentinel-worker:phase6` containers, yielding concrete counterexamples on failure or `experimentally_validated` on finite pass.
  - *Mathematical proof* is not performed; passing finite property-based tests never constitutes formal proof of correctness (enforced via `summary.scientificDisclaimer`).
- **Supported & Unsupported Parameter Types (`testing/hypothesis/strategies.py`):**
  - *Supported:* `int`, `float` (bounded, excluding NaN/Inf), `bool`, `str`, `bytes`, `None`, unparameterized and parameterized `list`/`List`/`Sequence`, `set`/`Set`, `dict`/`Dict`, `tuple`/`Tuple`, `Optional`, `Union`, and `A | B` up to nesting depth 4, plus bounded primitive fallback for unannotated parameters.
  - *Unsupported:* `Any`, custom classes/types, callables, generators/iterators, and annotations nested deeper than depth 4. Properties for functions with unsupported parameter types are reported under `unsupportedOrInconclusive` rather than silently guessed.
