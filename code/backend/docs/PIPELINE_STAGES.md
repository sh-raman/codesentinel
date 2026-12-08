# CodeSentinel AI — Verification Pipeline Stages

> **Phase 7 Status:** All pipeline stages (`submission`, `syntax_validation`, `ast_analysis`, `property_generation`, `property_validation`, `property_testing`, and `report_generation`) are **implemented and orchestrated end-to-end** via `POST /api/v1/verification/run` and `GET /api/v1/verification/{run_id}`.

---

## Mapping: Research Pipeline (8 Steps) to Frontend Workflow (7 Stages)

The project research plan defines an 8-step conceptual pipeline, which maps directly to the 7 `PipelineStageId` values established in the frontend (`code/frontend/src/types/verification.ts`) and mirrored in `src/codesentinel/schemas/response.py`:

| Research Step | Frontend `PipelineStageId` | Responsibility & Implementation Status | Phase |
|---|---|---|---|
| 1. Python source submission | `submission` | **Implemented:** Validate non-empty source, language (`python`), size limit (`MAX_SOURCE_LENGTH`), persist `SourceProgram` + `VerificationRun` | Phase 3 |
| 2. Syntax validation | `syntax_validation` | **Implemented:** Parse submitted code via `ast.parse()` without executing it; capture line/UTF-8 byte column diagnostics | Phase 3 |
| 3. AST analysis | `ast_analysis` | **Implemented:** Extract `AstSummary` + functions, classes, imports, control flow, calls, returns, and `tokenize` comment counts | Phase 3 |
| 4. Candidate semantic property generation | `property_generation` | **Implemented:** Build bounded context from AST + source slice, invoke `LLMProvider` (`gemini` via `google-genai`), validate JSON strictly, persist with `status='candidate'` and provenance | Phase 4 |
| 5. Property validation | `property_validation` | **Implemented (Static Only):** 7-layer general-purpose validator suite (structural, source evidence, assumptions, consistency, testability, oracle availability, mutation planning); never executes code (`executionValid: false`, max status `structurally_valid`) | Phase 5 |
| 6. Property-based testing | `property_testing` | **Implemented (Experimental):** Hypothesis strategy builder, AST-whitelisted property compiler, trusted harness, disposable isolated Docker worker (`--network=none`, `--read-only`, UID 10001), optional oracle & mutation execution (finite testing, not mathematical proof) | Phase 6 |
| 7. Defect and counterexample analysis | `property_testing` / `report_generation` | **Implemented:** Shrunk counterexamples & `DiscoveredDefectRecord` (`isSimulated=False`) persisted on property violations and aggregated into `VerificationPipelineReport` | Phase 6 / 7 |
| 8. Structured verification report | `report_generation` | **Implemented:** Aggregate all stage outputs, summary counts, `scientificDisclaimer`, and provenance into `VerificationPipelineReport` (`isMock: false`) | Phase 7 |

---

## Resolution of Phase 1 Frontend Type Ambiguities (Phases 3–7)

1. **`AstSummary` on multi-function files:** `AstSummary` represents the primary (first) top-level function (`functionName`, `arguments[]`, module-level `returnStatements`, `conditionals`, `loops`, `imports`), while `AnalysisResponse.programSummary.functions[]` preserves full metadata for every function in multi-function submissions.
2. **`SemanticProperty.status` vs. boolean flags:** Status transitions strictly separate static validation from runtime execution: `candidate` (Phase 4) → `structurally_valid` or `rejected` (Phase 5, `executionValid: false`) → `experimentally_validated` (Phase 6/7, only after passing finite isolated Hypothesis execution; never treated as formal mathematical proof).
