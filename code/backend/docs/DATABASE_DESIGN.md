# CodeSentinel AI — Database Design (Phase 2)

## 1. Phase 2 Implementation Status

**Implemented in Phase 2:**
- **Engine & FK Enforcement:** Async SQLAlchemy 2.x (`sqlite+aiosqlite:///./data/codesentinel.db`) with `PRAGMA foreign_keys=ON` enforced via SQLAlchemy `connect` event listener in `src/codesentinel/database/session.py`.
- **Declarative Base & Helpers:** `Base(DeclarativeBase)` with deterministic `NAMING_CONVENTION`, `new_uuid()`, and `utc_now()` in `src/codesentinel/database/base.py`.
- **8 ORM Models:** Implemented under `src/codesentinel/database/models/` and registered in `models/__init__.py`.
- **8 Async Repositories:** Implemented under `src/codesentinel/database/repositories/` using `flush()` without implicit `commit()`.
- **Alembic Migration:** Initial domain migration `3a772ec52dc1_add_verification_domain_schema.py` generated, reviewed, and verified (`upgrade head`, `downgrade base`, `upgrade head`, `alembic check`).

---

## 2. Entity-Relationship Diagram

```mermaid
erDiagram
    source_programs ||--o{ verification_runs : "referenced by"
    verification_runs ||--o{ pipeline_stages : "tracks"
    verification_runs ||--o{ semantic_properties : "generates"
    verification_runs ||--o{ test_executions : "executes"
    verification_runs ||--o{ discovered_defects : "uncovers"
    verification_runs ||--o{ counterexamples : "captures"
    semantic_properties ||--o{ property_validations : "validated by"
    semantic_properties ||--o{ test_executions : "tested in"
    semantic_properties ||--o{ discovered_defects : "triggers"
    semantic_properties ||--o{ counterexamples : "violated by"
    test_executions ||--o{ discovered_defects : "produces"
    test_executions ||--o{ counterexamples : "records"
    discovered_defects ||--o{ counterexamples : "evidenced by"
```

---

## 3. Core Design Decisions

- **Primary Keys:** Consistent `String(36)` UUID4 strings across all 8 tables for SQLite compatibility and future PostgreSQL/distributed portability.
- **Timestamps:** Timezone-aware UTC (`DateTime(timezone=True)`) generated via `datetime.now(UTC)` (`utc_now()`).
- **Deletion & Retention:** All foreign keys use `ON DELETE RESTRICT` so historical research evidence cannot be accidentally cascade-deleted. `verification_runs` uses soft deletion (`is_deleted = True`).
- **Source-Code Storage:** `source_programs` stores submitted code and its SHA-256 `content_hash` separately from `verification_runs`. Summary queries (`VerificationRunRepository.get_by_id`, `list_runs`) do not load large `source_code` strings unless `get_with_full_evidence()` is called.
- **AST Analysis Storage (Phase 3):** `verification_runs.ast_summary_json` (`JSON` column) stores the complete serialized `AnalysisResponse` AST payload (including frontend-compatible `ast`, `programSummary`, `functions`, `classes`, `imports`, `controlFlow`, `functionCalls`, and `returnStatements`). No Phase 3 schema migration was required. On syntax-invalid submissions, `ast_summary_json` remains `NULL`, `syntax_validation` stage is marked `failed`, and `ast_analysis` stage is marked `skipped`.
- **Execution, Defect & Counterexample Evidence (Phase 6):** Each property execution creates a `TestExecutionRecord` (`framework="hypothesis"`, example counts, duration, and `execution_metadata` JSON with compiler/harness/worker/Hypothesis versions and `sourceHash`). On property failure, a `DiscoveredDefectRecord` (`is_simulated=False`) and `CounterexampleRecord` (`serialized_input` JSON, never `pickle`) are persisted atomically. Only properties passing execution are promoted to `semantic_properties.current_status="experimentally_validated"`. No Phase 6 schema migration was required.
- **Counterexample Serialization:** Stored safely in `JSON` columns (`serialized_input`, `reproduction_metadata`). **Never** uses `pickle`, and **never** executes stored data on read.

---

## 4. Implemented Entities, Constraints & Indexes

| Table | Purpose | Key Constraints | Indexes |
|---|---|---|---|
| `source_programs` | Submitted Python source code & SHA-256 hash | `length(source_code) > 0`, non-negative counts | `ix_source_programs_content_hash` |
| `verification_runs` | Central parent run record & status lifecycle | `status IN (...)`, `language = 'python'`, FK `source_program_id` (`RESTRICT`) | `status`, `submitted_at`, `source_program_id` |
| `pipeline_stages` | Per-stage status, timing & retry attempts | `stage_id IN (...)`, `status IN (...)`, `attempt_number >= 1`, `UNIQUE(run_id, stage_id, attempt_number)` | `run_id`, `stage_id` |
| `semantic_properties` | Candidate & validated semantic properties | `current_status IN ('candidate','structurally_valid','experimentally_validated','rejected')` | `run_id`, `current_status` |
| `property_validations` | Append-only validation evidence history | `resulting_status IN (...)`, `attempt_number >= 1`, `UNIQUE(property_id, attempt_number, validation_method)` | `property_id`, `validated_at` |
| `test_executions` | Experimental Hypothesis run summaries (not formal proof) | `status IN (...)`, non-negative example/error counts | `run_id`, `property_id`, `executed_at` |
| `discovered_defects` | Potential software defects & severity/resolution | `severity IN (...)`, `resolution_status IN (...)` | `run_id`, `property_id`, `test_execution_id` |
| `counterexamples` | JSON-serialized failing inputs & explanations | FKs to `run_id`, `property_id`, `test_execution_id`, `defect_id` (`RESTRICT`) | `run_id`, `property_id`, `test_execution_id`, `defect_id` |

---

## 5. Migration & Database Lifecycle

- **New database / schema updates:** Run `uv run alembic upgrade head`.
- **Running the app:** `main.py` lifespan checks database connectivity (`check_database_connectivity()`) and does **not** call `Base.metadata.create_all()`. Alembic is the authoritative schema manager.
- **SQLite concurrency note:** SQLite uses file-level locking and is intended for single-node research evaluation. Migrating to PostgreSQL later requires swapping `aiosqlite` for `asyncpg`, updating `DATABASE_URL`, and removing SQLite-specific `connect_args`.
