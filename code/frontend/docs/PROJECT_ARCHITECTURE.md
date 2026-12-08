# CodeSentinel AI — Frontend Project Architecture

## 1. Project Overview
CodeSentinel AI ("Autonomous AI Red-Team for Software Verification") is a B.Tech Computer Science major project (Team ID: `MP2026CSE160`). The frontend provides a developer-focused interface for submitting Python programs, observing the verification pipeline, inspecting generated and validated semantic properties, reviewing property-based test results, and exploring discovered defects.

## 2. Research Objective
The system investigates:
1. How Large Language Models (LLMs) can generate semantic properties for Python programs.
2. How those properties can be validated (reference-oracle check against over-constraint and mutation-based strength check against under-constraint).
3. Whether validated properties discover software defects through property-based testing beyond conventional test suites.

## 3. Frontend Technology Stack (Current — Phase 6)
| Technology | Purpose | Version / Notes |
|---|---|---|
| React | UI library | `^19.3.1` |
| TypeScript | Strict static typing | `~7.0.2` |
| Vite | Dev server & bundler | `^8.4.0` |
| Tailwind CSS | Utility-first styling & design tokens | `@tailwindcss/vite` (v4) |
| React Router | Client-side routing & layout nesting | `react-router-dom` |
| Recharts | Responsive data visualization | `recharts` |
| Monaco Editor | Python source code editor | `@monaco-editor/react` (lazy-loaded) |
| Lucide React | Iconography | Installed |
| oxlint | Linting | `^1.94.0` |

## 4. Folder Structure (Phase 4)
```text
code/frontend/
├── docs/                        # Architecture, module, workflow, API, log, and setup docs
├── public/                      # Static public assets
├── src/
│   ├── components/
│   │   ├── common/              # Reusable UI primitives (Badge, Button, Card, EmptyState)
│   │   ├── dashboard/           # Dashboard sections (Header, MetricsGrid, RecentActivity, Chart, RecentPrograms)
│   │   ├── layout/              # Shell components (Sidebar, Header, navigation.ts)
│   │   ├── overview/            # Overview page sections (Hero, Research, Workflow, Capabilities, FinalCta)
│   │   ├── verification/        # 7-stage mock workflow progress UI (VerificationProgress, VerificationStageRow)
│   │   └── workspace/           # Python verification workspace (Editor, Toolbar, Stats, Examples, Actions)
│   ├── config/                  # Centralized environment configuration (env.ts)
│   ├── data/                    # Centralized mock/demo datasets, sample Python programs, stage metadata
│   ├── hooks/                   # Custom workflow lifecycle hook (useVerificationWorkflow.ts)
│   ├── layouts/                 # Page shell wrappers (AppLayout.tsx)
│   ├── pages/                   # Route destination pages (Overview, Dashboard, Verification, History)
│   ├── services/                # Request preparation (verificationService.ts) & isolated mock simulator (mockVerificationService.ts)
│   ├── types/                   # Shared domain & dashboard TypeScript interfaces
│   ├── utils/                   # Deterministic helpers (codeStats.ts)
│   ├── App.tsx                  # BrowserRouter & Route definitions
│   ├── index.css                # Tailwind CSS v4 import, @theme tokens, subtle speckle textures
│   └── main.tsx                 # React DOM entry point
├── .env.example                 # Template for VITE_API_BASE_URL and VITE_USE_MOCK_API
├── index.html                   # HTML shell
├── package.json
├── tsconfig.json
└── vite.config.ts
```

## 5. Folder & Module Responsibilities
- `src/config/env.ts`: Single source of truth for `VITE_API_BASE_URL` (defaults to `http://localhost:8000`) and `VITE_USE_MOCK_API` (defaults to `true`).
- `src/types/verification.ts`: Shared TypeScript interfaces representing the 7-stage pipeline, AST summary, semantic properties, test execution summary, defects, and verification reports.
- `src/components/common/`: Presentation-only UI primitives (`Badge`, `Button`, `Card`, `EmptyState`) using the forest-green and warm-ivory design tokens.
- `src/components/layout/`: Shell navigation metadata (`navigation.ts`), persistent/drawer `Sidebar`, and sticky `Header`.
- `src/layouts/AppLayout.tsx`: Responsive application shell combining `Sidebar`, mobile navigation drawer, `Header`, and `<Outlet />` content container.
- `src/components/dashboard/`: Modular dashboard sections (`DashboardHeader`, `MetricsGrid`, `RecentActivity`, `VerificationStatusChart`, `RecentPrograms`, `statusBadge.ts`).
- `src/data/dashboardData.ts`: Centralized demonstration dataset and derived metric/chart computations (`computeMetrics`, `computeStatusDistribution`).
- `src/components/overview/`: Modular section components (`HeroSection`, `ResearchObjectiveSection`, `WorkflowSection`, `CapabilitiesSection`, `FinalCtaSection`) and static data (`overviewData.ts`) composing the Overview landing page.
- `src/components/workspace/`: Modular Python workspace (`WorkspaceHeader`, `ProjectNameInput`, `EditorToolbar`, `PythonEditor`, `CodeStatistics`, `ExamplePrograms`, `VerificationActions`).
- `src/data/pythonExamples.ts`: Curated sample Python programs (`PYTHON_EXAMPLES`).
- `src/utils/codeStats.ts`: Deterministic code statistics (`computeCodeStats`) and workspace input validation (`validateWorkspaceInput`).
- `src/components/verification/`: 7-stage pipeline progress UI (`VerificationProgress`, `VerificationStageRow`, `stageStatusMeta.ts`).
- `src/hooks/useVerificationWorkflow.ts`: Manages workflow lifecycle (`idle`, `preparing`, `running`, `completed`, `failed`), prevents overlapping runs, and cleans up timers.
- `src/services/mockVerificationService.ts`: Isolated deterministic 7-stage timer simulation (~12s) and progress calculator (`calculateWorkflowProgress`), kept strictly separate from `verificationService.ts`.
- `src/data/verificationStages.ts`: Static definitions for the 7 verification stages (`VERIFICATION_STAGE_DEFINITIONS`).
- `src/pages/`: Route-level page components. `OverviewPage` (Phase 3), `DashboardPage` (Phase 4), and `VerificationPage` (Phase 5) are implemented; `HistoryPage` remains a styled placeholder.

## 6. Design Tokens & Visual Direction
Updated in Phase 2 (`src/index.css` via Tailwind v4 `@theme`):
- **Deep Forest Green (Dark Surfaces):** `--color-forest-deep` (`#0f2419`), `--color-forest-surface` (`#163224`), `--color-forest-elevated` (`#1e4130`), `--color-forest-border` (`#284f3b`)
- **Warm Ivory & Soft Cream (Light Surfaces):** `--color-bg-base` (`#f7f4ec`), `--color-bg-surface` (`#fcfaf5`), `--color-bg-elevated` (`#efeadd`), `--color-bg-muted` (`#e5dfd0`)
- **Borders:** `--color-border-subtle` (`#e2dccb`), `--color-border-strong` (`#c9c1ad`)
- **Text:** `--color-text-primary` (`#14261c`), `--color-text-secondary` (`#43594b`), `--color-text-muted` (`#6e8074`), `--color-text-on-dark` (`#f7f4ec`), `--color-text-on-dark-muted` (`#a8bfb1`)
- **Accents:** `--color-accent-forest` (`#1c4532`), `--color-accent-sage` (`#6c8c77`), `--color-accent-sage-soft` (`#dce6de`)
- **Subtle Textures:** `.bg-speckle-ivory` and `.bg-speckle-forest` radial-dot CSS patterns.

## 7. Routing Strategy (Phase 2)
`src/App.tsx` configures `BrowserRouter` with `AppLayout` as the parent layout route:
- `/` → `OverviewPage`
- `/dashboard` → `DashboardPage`
- `/verify` → `VerificationPage`
- `/history` → `HistoryPage`
- `*` → `<Navigate to="/" replace />`

## 8. Future FastAPI Integration Architecture (Planned for Phase 9)
- Backend will be developed independently in Python using `uv` (`pyproject.toml` / `uv.lock`) and FastAPI.
- Frontend will separate `Page -> UI Component -> Hook -> Service Layer -> Adapter (MockAdapter | FastApiAdapter)`.
- Mock mode (`VITE_USE_MOCK_API=true`) remains the default during frontend development, with explicit `DEMO` / `MOCK` badges on all simulated outputs.
