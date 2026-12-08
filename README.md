# CodeSentinel AI — Autonomous AI Red-Team for Software Verification

**CodeSentinel AI** is a research-grade software verification system that generates semantic properties for Python programs using Large Language Models (LLMs), validates those properties against independent reference implementations and injected reference mutants, executes property-based tests (Hypothesis) inside a hardened Docker sandbox, and reports defects, counterexamples, and benchmark evaluation metrics.

> **Primary Research Authority:** [`documents/Major_Project_Synopsis_v2.pdf`](documents/Major_Project_Synopsis_v2.pdf)

---

## Core Research Question

> *How sound are LLM-generated semantic properties, and do validated properties detect defects that strengthened test suites (EvalPlus) miss?*

Rather than trusting LLM-generated properties blindly, CodeSentinel AI measures property trustworthiness using two complementary checks:
1. **Reference-Oracle Check (against over-constraint):** Evaluates each property against a known-correct reference implementation across generated inputs; properties violated by the reference are flagged as potentially over-constrained.
2. **Mutation-Based Strength Check (against under-constraint):** Injects faults (mutants) into the reference implementation and checks whether the property kills at least one non-equivalent mutant; properties that kill zero evaluated mutants are flagged as potentially under-constrained.

---

## Repository Structure

```text
major_project/
├── documents/
│   └── Major_Project_Synopsis_v2.pdf      # Original project synopsis & methodology
├── code/
│   ├── backend/                           # Python 3.11 + FastAPI + CLI + Docker worker
│   │   ├── src/codesentinel/
│   │   │   ├── benchmark/                 # HumanEval+ / MBPP+ loaders, EvalPlus runner, Result A/B metrics, JSON/HTML reports
│   │   │   ├── database/                  # Async SQLAlchemy 2.x models & repositories (8 SQLite tables)
│   │   │   ├── execution/                 # DockerWorkerClient, resource limits, worker JSON protocol
│   │   │   ├── llm/                       # Provider-independent LLM abstraction & Gemini integration
│   │   │   ├── pipeline/                  # Syntax, AST, property generation, static validation, execution & orchestration
│   │   │   ├── routes/                    # FastAPI REST endpoints (/api/v1/...)
│   │   │   ├── schemas/                   # Pydantic v2 request/response contracts
│   │   │   ├── testing/                   # Safe property compiler, Hypothesis strategies, mutation executor
│   │   │   ├── validation/                # Multi-layer static property validation engine
│   │   │   └── cli.py                     # Standalone `codesentinel` CLI entrypoint
│   │   ├── worker/                        # Hardened Docker worker image & entrypoint
│   │   ├── alembic/                       # Database migrations
│   │   ├── docs/                          # Architecture, security, and benchmark methodology docs
│   │   ├── tests/                         # Automated pytest suite
│   │   └── pyproject.toml
│   └── frontend/                          # React 19 + TypeScript + Vite + Tailwind CSS v4 + Monaco Editor
│       ├── src/
│       └── package.json
└── README.md
```

---

## Verification Pipeline

1. **Syntax & AST Analysis** — Parses Python source safely via `ast.parse` without executing submitted code.
2. **LLM Semantic Property Generation** — Generates structured candidate properties (`preconditions`, `expected_behavior`, `formal_representation`, `assumptions`, `source_evidence`).
3. **Static Property Validation** — Validates structural, AST, type/assumption consistency, and testability before execution.
4. **Safe Property Compilation & Hypothesis Testing** — Compiles allowed AST expressions into Hypothesis tests and executes them inside a disposable Docker container.
5. **Reference-Oracle & Reference-Mutant Validation** — Classifies each evaluated property as `validated_against_reference` (sound), `potentially_over_constrained`, `potentially_under_constrained`, or `inconclusive` / `unsupported`.
6. **Defect & Counterexample Reporting** — Persists reproducible counterexamples and verification evidence to SQLite and renders structured API, JSON, and HTML reports.

---

## Security & Isolation Model

All untrusted candidate, reference, and mutant code executes exclusively inside disposable Docker containers (`codesentinel-worker:phase6`):
- `--network=none` (no network access)
- `--read-only` root filesystem with bounded `/tmp` (`noexec,nosuid`)
- `--cap-drop=ALL` and `--security-opt=no-new-privileges:true`
- Non-root execution (`--user=10001:10001`)
- Memory, CPU, PID, output-size, and wall-clock timeout limits
- No host filesystem mounts, no Docker socket access, and no API keys or `.env` secrets passed to worker containers

---

## Tech Stack

- **Backend:** Python 3.11+, FastAPI, Uvicorn, Pydantic v2, Async SQLAlchemy 2.x, SQLite (`aiosqlite`), Alembic, Hypothesis, `google-genai`, `httpx`
- **Frontend:** React 19, TypeScript, Vite, Tailwind CSS v4, `@monaco-editor/react`, React Router v7, Recharts, Lucide Icons
- **Sandbox:** Docker (`code/backend/worker/Dockerfile`)

---

## Getting Started

### 1. Prerequisites
- Python `>=3.11` and [`uv`](https://docs.astral.sh/uv/)
- Node.js & `npm`
- Docker Desktop / Docker Engine running locally
- A Gemini API key configured in `code/backend/.env` (e.g., `GEMINI_API_KEY=...`, `GEMINI_MODEL=...`)

### 2. Build the Isolated Docker Worker Image

```bash
cd code/backend
docker build -t codesentinel-worker:phase6 -f worker/Dockerfile worker
```

### 3. Backend Setup & FastAPI Server

```bash
cd code/backend
uv sync
uv run alembic upgrade head
PYTHONPATH=src uv run uvicorn codesentinel.main:app --host 127.0.0.1 --port 8000
```

### 4. Frontend Setup & Dev Server

```bash
cd code/frontend
npm install
VITE_USE_MOCK_API=false npm run dev -- --port 5173 --strictPort
```

---

## Benchmark CLI (`codesentinel`)

The standalone CLI evaluates CodeSentinel AI on **HumanEval+** (`v0.1.10`, Apache-2.0) and **MBPP+** (`v0.2.0`, Apache-2.0) without requiring the FastAPI server to be running.

```bash
cd code/backend

# View CLI help
PYTHONPATH=src .venv/bin/codesentinel --help
PYTHONPATH=src .venv/bin/codesentinel benchmark --help

# Run a bounded HumanEval+ evaluation (Result A)
PYTHONPATH=src .venv/bin/codesentinel benchmark --dataset humaneval-plus --limit 10 --output ./benchmark-results

# Run a bounded MBPP+ evaluation
PYTHONPATH=src .venv/bin/codesentinel benchmark --dataset mbpp-plus --limit 10 --output ./benchmark-results

# Evaluate a single problem
PYTHONPATH=src .venv/bin/codesentinel benchmark --dataset humaneval-plus --problem-id HumanEval/0

# Run Result B comparison against EvalPlus using external candidate samples.jsonl
PYTHONPATH=src .venv/bin/codesentinel benchmark --dataset all --samples ./samples.jsonl --output ./benchmark-results

# Replay a saved experiment configuration
PYTHONPATH=src .venv/bin/codesentinel benchmark --replay ./benchmark-results/experiment_config.json
```

Each run writes:
- `experiment_config.json` (secret-free configuration for replay)
- `checkpoint.json` (incremental per-problem checkpoint for `--resume`)
- `benchmark_state.db` (isolated SQLite run evidence)
- `benchmark_report.json` (versioned JSON report)
- `benchmark_report.html` (standalone HTML research report)

For exact Result A and Result B formulas, denominator rules, and deduplication methodology, see [`code/backend/docs/benchmark_methodology.md`](code/backend/docs/benchmark_methodology.md).

---

## Testing & Quality Checks

### Backend
```bash
cd code/backend
uv run pytest
uv run ruff check .
uv run ruff format --check src tests
uv run alembic check
```

### Frontend
```bash
cd code/frontend
npm run lint
npm run build
```

---

## Scientific Scope & Limitations

- Finite Hypothesis property-based testing and finite reference-mutant checks provide **experimental verification evidence**, not formal mathematical proof of program correctness.
- Reference implementations from HumanEval+ and MBPP+ serve as experimental oracles and are not infallible specifications.
- LLM property generation is nondeterministic across runs even under identical configuration settings.
