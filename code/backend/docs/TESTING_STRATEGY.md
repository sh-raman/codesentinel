# CodeSentinel AI — Testing Strategy

## 1. Test Stack

- **Runner:** `pytest` + `pytest-asyncio` (`asyncio_mode = "auto"`)
- **HTTP Client:** `httpx.AsyncClient` with `ASGITransport` (in-process ASGI testing, no live server port required)
- **Coverage:** `pytest-cov`
- **Linting & Formatting:** `ruff`

---

## 2. Test Isolation

All tests use the `isolated_db` fixture in `tests/conftest.py`, which:
1. Creates a fresh temporary SQLite database under pytest's `tmp_path`.
2. Creates metadata tables against `Base.metadata`.
3. Monkeypatches `codesentinel.database.session.engine` and `AsyncSessionLocal` for the duration of the test.
4. Disposes the temporary engine on teardown.

The developer's local `./data/codesentinel.db` is never touched by tests.

---

## 3. Implemented Test Coverage (Phases 1–7 Combined Suite: 90 Tests)

> **Suite Progression:** Phase 6 completed with 75 tests; Phase 6.1 audit and Phase 7 end-to-end orchestration (`test_audit_phase6_1.py`, `test_verification_pipeline.py`) brought the combined Phases 1–7 test suite to **90 passing tests**.

| File | Scope |
|---|---|
| `tests/test_health.py` | `GET /health`, `GET /api/v1/health` (200 OK + 503 degraded DB failure), route registration, CORS allowed & blocked origins |
| `tests/test_schemas.py` | `VerificationRequest`, `AnalyzeRequest`, `PropertyValidationStatus`, `VerificationReport` camelCase serialization, `PipelineStage`, `HealthResponse` |
| `tests/test_config.py` | `Settings` defaults, validation errors (`log_level`, `app_env`, `port`, non-SQLite URL), `get_settings()` cache, isolated DB session query |
| `tests/test_database_models.py` | `PRAGMA foreign_keys=ON`, FK rejection, `ON DELETE RESTRICT`, `CheckConstraint` status/source validation, `UniqueConstraint` on stage/validation attempts |
| `tests/test_repositories.py` | Full 10-step verification persistence lifecycle across all 8 repositories, pagination/filtering/soft-delete, atomic transaction rollback |
| `tests/test_migrations.py` | Disposable SQLite Alembic `upgrade head` → `downgrade base` → `upgrade head` verification |
| `tests/test_syntax_validator.py` | Valid/invalid Python syntax, indentation errors, incomplete expressions, Unicode, null bytes, empty/whitespace/language/size limits |
| `tests/test_ast_analyzer.py` | Functions (params/defaults/decorators/async/nesting), classes, imports, control flow, calls, returns, `tokenize` comments, non-execution security test |
| `tests/test_analyze_api.py` | `AnalysisService` unit tests, `POST /api/v1/analyze` persistence (valid & syntax-invalid), 422/413 errors, API non-execution security test |
| `tests/mock_llm_provider.py` | Deterministic `MockLLMProvider` supporting queued responses and error/timeout/malformed-JSON injection |
| `tests/test_llm_provider.py` | `LLMProvider` protocol, factory, `GeminiProvider` mocked SDK & retries, secret non-leakage, strict output validation, prompt & context builder |
| `tests/test_property_generation.py` | `POST /api/v1/properties/generate` happy path, reuse/regenerate provenance, partial failure, 404/409/422/429/502/503/504 errors, prompt-injection non-execution |
| `tests/test_validation_engine.py` | Registry, all 7 general-purpose validators, assumption/testability classifications, oracle/mutation planning, parametrized generalization across unseen Python structures |
| `tests/test_validation_api.py` | `POST /api/v1/properties/validate`, `GET /api/v1/properties/{property_id}/validations`, append-only history, cross-run ownership 422, non-execution security test |
| `tests/test_hypothesis_testing.py` | Strategy mapping, AST-whitelisted property compiler, trusted harness & mutation generation, Docker security CLI flags |
| `tests/test_execution_api.py` | `POST /api/v1/executions/run`, `GET /api/v1/executions/*`, defect & counterexample persistence, unsupported property & worker crash handling |
| `tests/test_docker_worker_integration.py` | Live `codesentinel-worker:phase6` container tests: Hypothesis pass/fail/shrinking, oracle check, mutation kill, UID 10001 / `--read-only` / `--network=none` / timeout termination |
| `tests/test_audit_phase6_1.py` | Phase 6.1 reliability, security, and generalization audit: compiler attribute/complexity guards, status transition guards, execution ID verification, and live Docker generalization across program shapes |
| `tests/test_verification_pipeline.py` | End-to-end `POST /api/v1/verification/run` & `GET /api/v1/verification/{run_id}` with live Docker worker + `MockLLMProvider`, mutation kills, idempotency, syntax invalid, LLM/worker failure modes, buggy counterexamples, and concurrent runs |

---

## 4. Commands

```bash
# Run all tests
uv run pytest

# Run with coverage
uv run pytest --cov=codesentinel --cov-report=term-missing

# Lint and format checks
uv run ruff check .
uv run ruff format --check .
```

---

## 5. Future Testing Strategy (Phase 8+)

- **Frontend Integration:** End-to-end API contract verification with live frontend requests (`code/frontend/`).
- **Live LLM Smoke Runs:** Optional manual verification against live `GEMINI_API_KEY` (never in automated CI/unit tests).
