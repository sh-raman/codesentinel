# CodeSentinel AI — Frontend-to-Backend API Contract

> **Status Legend:**
> - **Proposed:** Initial contract drafted for future FastAPI integration.
> - **Agreed:** Reviewed and confirmed with backend team.
> - **Implemented in frontend:** Service & types wired in `src/services/api/`.
> - **Implemented in backend:** Endpoint live in Python FastAPI (`uv`).
> - **Integrated and tested:** End-to-end verified.

Base URL (via `VITE_API_BASE_URL`): `http://localhost:8000`

---

## Proposed Endpoints (Phase 9 Target)

| Endpoint | Method | Purpose | Status |
|---|---|---|---|
| `/health` | `GET` | Backend health & version check | Proposed |
| `/api/v1/analyze` | `POST` | Syntax validation & AST analysis for Python code | Proposed |
| `/api/v1/properties/generate` | `POST` | Generate candidate semantic properties via LLM | Proposed |
| `/api/v1/properties/validate` | `POST` | Validate properties (reference-oracle + mutation check) | Proposed |
| `/api/v1/verification/run` | `POST` | Execute full verification pipeline on submitted Python code | Proposed |
| `/api/v1/verification/{run_id}` | `GET` | Retrieve verification status and full report by run ID | Proposed |

Detailed request/response JSON schemas and TypeScript service mappings will be finalized in Phase 9 (`API Readiness`) alongside `src/services/api/`.

## Domain Alignment (`src/types/verification.ts`)
Frontend TypeScript types are already structured around:
- `AstSummary` (function name, arguments, return statements, conditionals, loops, imports)
- `SemanticProperty` (ID, description, category, preconditions, expected behavior, status, structural/reference-oracle/execution validation flags)
- `TestExecutionSummary` (total executed, passed, failed, execution errors, messages)
- `DiscoveredDefect` (ID, summary, related property ID, failure message, counterexample)
- `VerificationReport` (run ID, project name, language, timestamp, status, `isMock`, AST, properties, test execution, defects)
