# CodeSentinel AI — Backend API Contract

> **Status Legend:**
> - **Implemented:** Live in FastAPI backend and covered by automated tests (Phases 1–7).

Base URL (local development): `http://localhost:8000`  
Versioned API prefix: `/api/v1`

---

## 1. Implemented Endpoints (Phases 1–7)

### `GET /health`
- **Status:** Implemented
- **Purpose:** Lightweight liveness check (no database I/O).
- **Response `200 OK`:**
```json
{
  "status": "ok",
  "appName": "CodeSentinel AI",
  "version": "0.1.0",
  "environment": "development",
  "timestamp": "2026-11-29T17:00:00+00:00",
  "databaseStatus": "not_checked"
}
```

### `GET /api/v1/health`
- **Status:** Implemented
- **Purpose:** Versioned readiness check including live SQLite connectivity (`SELECT 1`).
- **Response `200 OK`** (database reachable):
```json
{
  "status": "ok",
  "appName": "CodeSentinel AI",
  "version": "0.1.0",
  "environment": "development",
  "timestamp": "2026-11-29T17:00:00+00:00",
  "databaseStatus": "ok"
}
```
- **Response `503 Service Unavailable`** (database unreachable):
```json
{
  "status": "degraded",
  "appName": "CodeSentinel AI",
  "version": "0.1.0",
  "environment": "development",
  "timestamp": "2026-11-29T17:00:00+00:00",
  "databaseStatus": "unavailable"
}
```

### `POST /api/v1/analyze`
- **Status:** Implemented (Phase 3)
- **Purpose:** Static Python input validation, syntax validation, AST structural extraction, and atomic persistence (`SourceProgram`, `VerificationRun`, `PipelineStageRecord`).
- **Request:**
```json
{
  "sourceCode": "def add(a: int, b: int) -> int:\n    return a + b\n",
  "language": "python",
  "projectName": "add_project",
  "fileName": "add.py"
}
```
(`projectName` and `fileName` are optional.)
- **Response `200 OK` (Valid Python):** `analysisStatus: "completed"`, `runId`, `syntaxValidation.isValid: true`, `ast` (`AstSummary`), `programSummary`, `functions`, `classes`, `imports`, `controlFlow`, `functionCalls`, `returnStatements`, `analysisMetadata`.
- **Response `200 OK` (Syntax-Invalid Python):** `analysisStatus: "syntax_invalid"`, `runId`, `syntaxValidation.isValid: false` with structured `errors[]` (`errorType`, `message`, `lineno`, `colOffset`, `endLineno`, `endOffset`, `text`), `ast: null`, `programSummary: null`.
- **Error Responses:**
  - `422 Unprocessable Content`: Empty/whitespace-only source code or unsupported `language`.
  - `413 Content Too Large`: Source exceeds `MAX_SOURCE_LENGTH` (default `50000` characters).

### `POST /api/v1/properties/generate`
- **Status:** Implemented (Phase 4)
- **Purpose:** Generate candidate semantic properties from an already-analyzed `VerificationRun` using the configured LLM provider.
- **Request:**
```json
{
  "verificationRunId": "existing-run-uuid",
  "functionNames": ["calculate_total"],
  "regenerate": false
}
```
- **Response `200 OK`:** `verificationRunId`, `generationStatus` (`"completed" | "partial_failure" | "failed"`), `provider`, `model`, `promptVersion`, `generatedCount`, `properties[]` (every property starts with `status: "candidate"`), `functionOutcomes[]`, `warnings[]`, `limitations[]`, `generatedAt`.
- **Error Responses:**
  - `404 Not Found`: Verification run does not exist.
  - `409 Conflict`: Run has not completed syntax validation and AST analysis.
  - `422 Unprocessable Content`: Requested function not found or context exceeds `LLM_MAX_CONTEXT_CHARS`.
  - `429 Too Many Requests`: Provider rate limit exceeded.
  - `502 Bad Gateway`: Provider authentication failure or invalid/malformed LLM JSON response.
  - `503 Service Unavailable`: Missing LLM configuration (`GEMINI_API_KEY`) or provider outage.
  - `504 Gateway Timeout`: Provider request timed out.

### `POST /api/v1/properties/validate`
- **Status:** Implemented (Phase 5)
- **Purpose:** Evaluate candidate properties using the general-purpose static validation engine, append validation history, and update `semantic_properties.current_status` (`structurally_valid` or `rejected`).
- **Request:**
```json
{
  "verificationRunId": "existing-run-uuid",
  "propertyIds": ["property-uuid-1"],
  "referenceOracle": {
    "oracleType": "specification",
    "source": "teacher_rubric_v1",
    "isIndependent": true
  }
}
```
(`propertyIds` and `referenceOracle` are optional.)
- **Response `200 OK`:** `verificationRunId`, `validatedCount`, `structurallyValidCount`, `rejectedCount`, and `results[]` containing `validationId`, `attemptNumber`, `overallStatus`, `structuralValid`, `referenceOracleValid`, `executionValid` (`false`), `validationSummary`, `findings`, `supportingEvidence`, `unsupportedAssumptions`, `assumptionAssessments`, `limitations`, `mutationPlan`, `experimentalValidation` (`status: "not_performed"`), `rejectionReason`, `validatedAt`.
- **Error Responses:** `404` (run or property not found), `409` (missing source/AST or no properties), `422` (property belongs to another run).

### `GET /api/v1/properties/{property_id}/validations`
- **Status:** Implemented (Phase 5)
- **Purpose:** Return chronological append-only validation history for a semantic property (`propertyId`, `currentStatus`, `historyCount`, `validations[]`).

### `POST /api/v1/executions/run`
- **Status:** Implemented (Phase 6)
- **Purpose:** Compile validated properties into trusted Hypothesis harnesses, execute them inside disposable isolated Docker worker containers, optionally run mutations/oracles, and persist execution, defect, and counterexample evidence.
- **Request:** `verificationRunId`, optional `propertyIds`, optional `executionConfig` (`maxExamples`, `deadlineMs`, `maxExecutionSeconds`, `runMutations`), optional `oracleSource` (`oracleType`, `source`, `referenceCode`).
- **Response `200 OK`:** `ExecutionBatchResponse` (`executedCount`, `passedCount`, `failedCount`, `unsupportedOrErrorCount`, `executions[]` with `defects[]`, `counterexamples[]`, `mutations[]`).

### `GET /api/v1/executions/{execution_id}`
- **Status:** Implemented (Phase 6)
- **Purpose:** Retrieve execution details, reproducibility metadata, and counterexample references.

### `GET /api/v1/executions/run/{verification_run_id}`
- **Status:** Implemented (Phase 6)
- **Purpose:** Retrieve paginated (`limit`, `offset`) execution history for a verification run.

### `GET /api/v1/executions/{execution_id}/counterexamples`
- **Status:** Implemented (Phase 6)
- **Purpose:** Retrieve JSON-serialized counterexamples captured for a test execution.

### `POST /api/v1/verification/run`
- **Status:** Implemented (Phase 7)
- **Purpose:** Execute the end-to-end verification pipeline (submission, syntax validation, AST analysis, candidate property generation, static property validation, isolated Hypothesis/mutation execution, and structured report aggregation) and persist all evidence.
- **Request:**
```json
{
  "projectName": "python_verification",
  "sourceCode": "def add(a: int, b: int) -> int:\n    return a + b\n",
  "language": "python",
  "fileName": "sample.py",
  "functionNames": ["add"],
  "executionConfig": {
    "maxExamples": 50,
    "deadlineMs": 200,
    "maxExecutionSeconds": 10,
    "runMutations": true
  },
  "oracleSource": null,
  "idempotencyKey": "optional-client-key"
}
```
- **Response `200 OK`:** `VerificationPipelineReport` containing `runId`, `projectName`, `language`, `sourceHash`, `createdAt`, `completedAt`, `status`, `overallOutcome` (`"completed" | "completed_with_findings" | "partially_completed" | "inconclusive" | "failed" | "syntax_invalid"`), `currentStage`, `isMock` (`false`), `stages[]`, `syntaxValidation`, `ast`, `properties[]`, `validations[]`, `executions[]`, `defects[]`, `counterexamples[]`, `unsupportedOrInconclusive[]`, `warnings[]`, `errorMessage`, `summary` (`VerificationSummary` with `totalPropertiesGenerated`, `structurallyValidCount`, `experimentallyValidatedCount`, `rejectedCount`, `executionsPassed`, `executionsFailed`, `executionsUnsupportedOrError`, `defectsFound`, `counterexamplesFound`, and `scientificDisclaimer`), and `provenance` (`llmProvider`, `llmModel`, `promptVersion`, `workerImage`, `workerProtocolVersion`, `idempotencyKey`).
- **Lifecycle & Timeout Note:** `POST /api/v1/verification/run` executes synchronously within a single HTTP request (analysis → LLM generation → static validation → isolated Docker Hypothesis/mutation execution → report assembly). Clients should allow sufficient HTTP timeout and pass `idempotencyKey` to avoid duplicate runs on retries.
- **Validation Distinction:** `structurallyValidCount` reflects Phase 5 static validation only (`executionValid: false`); `experimentallyValidatedCount` reflects finite Phase 6/7 Hypothesis execution in isolated Docker workers; neither constitutes formal mathematical proof (`summary.scientificDisclaimer`).
- **Error Responses:** `413 Content Too Large` (source exceeds `MAX_SOURCE_LENGTH`), `422 Unprocessable Content` (empty/whitespace source, unsupported language, invalid request fields). Controlled pipeline failures (syntax invalid, LLM outage/timeout/missing key, all properties rejected, worker unavailability) return a structured `200 OK` `VerificationPipelineReport` with persisted stage failure details and explicit `overallOutcome`.

### `GET /api/v1/verification/{run_id}`
- **Status:** Implemented (Phase 7)
- **Purpose:** Reconstruct and return the persisted `VerificationPipelineReport` for a completed, failed, or partially completed verification run.
- **Response `200 OK`:** `VerificationPipelineReport` matching the persisted database evidence.
- **Error Responses:** `404 Not Found` (`error: "verification_run_not_found"`) if `run_id` does not exist.

---

## 2. Error Response Conventions

- **Validation Errors (`422 Unprocessable Entity`):** Standard FastAPI/Pydantic validation error payload.
- **Unhandled Server Errors (`500 Internal Server Error`):**
```json
{
  "error": "internal_server_error",
  "message": "An unexpected error occurred. Please try again later."
}
```
No stack traces, file paths, or environment variables are exposed in API responses.

---

## 3. Frontend Integration Expectations

- **JSON Naming:** All domain and health schemas serialize to `camelCase` (`projectName`, `sourceCode`, `runId`, `isMock`, `appName`, `databaseStatus`) aligned with `code/frontend/src/types/verification.ts`.
- **Shared Core Contracts:** `PipelineStageId`, `StageStatus`, `PropertyValidationStatus`, `VerificationStatus`, and `AstSummary` match `code/frontend/src/types/verification.ts`.
- **Phase 7 vs. Phase 0 Mock Report Differences (for Phase 8 Integration):**
  - The frontend's Phase 0 mock `VerificationRequest` (`projectName`, `sourceCode`, `language`, `submittedAt`) is a subset of `VerificationRunRequest` (which makes `submittedAt` optional and adds `fileName`, `functionNames`, `executionConfig`, `oracleSource`, and `idempotencyKey`).
  - The frontend's Phase 0 mock `VerificationReport` uses `sourceCode`, `testExecution: TestExecutionSummary`, flat `SemanticProperty[]`, and `DiscoveredDefect[]` (`counterexample?: string`), whereas `POST /api/v1/verification/run` and `GET /api/v1/verification/{run_id}` return `VerificationPipelineReport` (`overallOutcome`, `stages[]`, `syntaxValidation`, `ast`, `properties: GeneratedPropertyResponse[]`, `validations: PropertyValidationHistoryItem[]`, `executions: ExecutionResultItem[]`, `defects: DiscoveredDefectResponse[]`, `counterexamples: CounterexampleResponse[]`, `unsupportedOrInconclusive[]`, `warnings[]`, `summary: VerificationSummary`, `provenance`). Frontend integration will adapt or extend its client types to consume `VerificationPipelineReport`.
- **CORS:** Controlled via `CORS_ORIGINS` (default: `http://localhost:5173,http://localhost:5174`).
- **Mock Flag:** `isMock` on `VerificationPipelineReport` and `isSimulated` on `DiscoveredDefectResponse` are always `false` on the live backend.

---

## 4. Endpoint Summary (Phases 1–7)

| Method | Endpoint | Purpose | Status |
|---|---|---|---|
| `GET` | `/health` | Lightweight liveness check | Implemented |
| `GET` | `/api/v1/health` | Versioned readiness check with DB probe | Implemented |
| `POST` | `/api/v1/analyze` | Syntax validation & AST summary (`AnalyzeRequest` → `AnalysisResponse`) | Implemented |
| `POST` | `/api/v1/properties/generate` | LLM-based candidate semantic property generation (`PropertyGenerationRequest` → `PropertyGenerationResponse`) | Implemented |
| `POST` | `/api/v1/properties/validate` | Static 7-layer property validation | Implemented |
| `GET` | `/api/v1/properties/{property_id}/validations` | Append-only property validation history | Implemented |
| `POST` | `/api/v1/executions/run` | Isolated Hypothesis & mutation execution | Implemented |
| `GET` | `/api/v1/executions/{execution_id}` | Retrieve single execution record & counterexamples | Implemented |
| `GET` | `/api/v1/executions/run/{verification_run_id}` | Paginated execution history for a verification run | Implemented |
| `GET` | `/api/v1/executions/{execution_id}/counterexamples` | Retrieve JSON counterexamples for an execution | Implemented |
| `POST` | `/api/v1/verification/run` | Execute full verification pipeline (`VerificationRunRequest` → `VerificationPipelineReport`) | Implemented |
| `GET` | `/api/v1/verification/{run_id}` | Retrieve verification status and `VerificationPipelineReport` | Implemented |
