# CodeSentinel AI — Frontend Modules

This document tracks every implemented and planned frontend module. Only modules actually present in the repository are marked as implemented.

---

## 1. Common UI Primitives (`src/components/common/`)

### Module Identification
- **Module Name:** Common UI Components
- **Purpose:** Provide consistent, reusable UI primitives across all pages using the forest-green and warm-ivory theme.
- **Files Involved:**
  - `src/components/common/Badge.tsx`
  - `src/components/common/Button.tsx`
  - `src/components/common/Card.tsx`
  - `src/components/common/EmptyState.tsx`
  - `src/components/common/index.ts`

### Exact Functionality
- **`Badge`**: Pill-shaped indicator with `variant` (`neutral | info | success | warning | danger | demo`). `demo` renders a deep forest-green pill for `MOCK MODE` / `DEMO` indicators.
- **`Button`**: Pill-shaped `<button>` with `variant` (`primary | secondary | ghost | danger`) and `size` (`sm | md | lg`), defaulting `type="button"`.
- **`Card`**: Rounded (`rounded-2xl`) cream surface container (`bg-bg-surface`, `border-border-subtle`) with optional `title`, `subtitle`, and `action` slot.
- **`EmptyState`**: Dashed placeholder container with optional `icon`, `title`, `description`, and `action`.

### File Connectivity
- **Imported by:** `src/components/layout/Header.tsx`, `src/components/overview/HeroSection.tsx`, `src/components/overview/ResearchObjectiveSection.tsx`, `src/components/overview/CapabilitiesSection.tsx`, `src/components/overview/FinalCtaSection.tsx`, `src/pages/DashboardPage.tsx`, `src/pages/VerificationPage.tsx`, `src/pages/HistoryPage.tsx`.
- **Status:** Implemented (Phase 1, restyled Phase 2).

---

## 2. Application Shell & Navigation (`src/components/layout/`, `src/layouts/`)

### Module Identification
- **Module Name:** Application Shell
- **Purpose:** Provide persistent desktop/tablet navigation, responsive mobile drawer, sticky header, and consistent content framing.
- **Files Involved:**
  - `src/components/layout/navigation.ts`
  - `src/components/layout/Sidebar.tsx`
  - `src/components/layout/Header.tsx`
  - `src/components/layout/index.ts`
  - `src/layouts/AppLayout.tsx`

### Exact Functionality
- **`NAV_ITEMS` (`navigation.ts`)**: Single source of truth defining the 4 routes (`/`, `/dashboard`, `/verify`, `/history`), labels, header titles, context subtitles, and Lucide icons.
- **`Sidebar`**: Deep forest-green surface with branding, `NavLink` active pill highlight, System Status card.
- **`Header`**: Current page title + context from `NAV_ITEMS`, mobile hamburger, `MOCK MODE` badge.
- **`AppLayout`**: Desktop persistent sidebar, mobile slide-over drawer (backdrop + Escape + close-on-navigate), `<Outlet />`.
- **Status:** Implemented (Phase 2).

---

## 3. Overview / Landing Page (`src/pages/OverviewPage.tsx`, `src/components/overview/`)

### Module Identification
- **Module Name:** Overview Page
- **Purpose:** Present CodeSentinel AI's research objective, verification workflow, platform capabilities, and navigation CTAs as the first screen a user or mentor sees.
- **Files Involved:**
  - `src/pages/OverviewPage.tsx` — Composes the five sections in vertical sequence.
  - `src/components/overview/HeroSection.tsx`
  - `src/components/overview/ResearchObjectiveSection.tsx`
  - `src/components/overview/WorkflowSection.tsx`
  - `src/components/overview/CapabilitiesSection.tsx`
  - `src/components/overview/FinalCtaSection.tsx`
  - `src/components/overview/overviewData.ts`
  - `src/components/overview/index.ts`

### Exact Functionality

#### Section A — HeroSection
- Renders a deep forest-green `bg-speckle-forest` rounded container with a subtle gradient bottom edge.
- Displays two pill badges: "CodeSentinel AI" (with Shield icon) and "Research Prototype · Python Only".
- Shows an uppercase sage eyebrow: `AUTONOMOUS SOFTWARE VERIFICATION`.
- Renders the headline: *"Discover what your code promises. Verify what it actually does."*
- Renders a supporting description paragraph.
- **"Start Verification"** button: `<Link to="/verify">` wrapping a `Button` → navigates to `/verify`.
- **"Explore Dashboard"** button: `<Link to="/dashboard">` wrapping a `Button` → navigates to `/dashboard`.

#### Section B — ResearchObjectiveSection
- Two-column layout (`lg:grid-cols-12`) — text explanation on the left, "Core Research Stages" `Card` on the right.
- Left column: uppercase sage eyebrow, heading *"From code understanding to testable properties."*, paragraph explaining the research problem, and an info callout distinguishing candidate from validated properties.
- Right column: `Card` with 5 checklist items (Python Program Analysis, Candidate Semantic Property Generation, Property Validation, Property-Based Testing, Potential Defect Discovery), each with a sage checkmark icon.

#### Section C — WorkflowSection
- Renders heading *"Six-stage verification pipeline"* with subtitle.
- Maps `WORKFLOW_STEPS` from `overviewData.ts` into a responsive grid (`1-col mobile`, `2-col tablet`, `3-col desktop`).
- Each step card shows a dark forest-green numbered badge (01–06), a Lucide icon in a cream circle, title, description, and a "Next stage" indicator with directional arrow (→ on desktop, ↓ on mobile) except on the last card.
- Cards have `hover:border-border-strong` subtle hover transition.

#### Section D — CapabilitiesSection
- Renders heading *"Designed for structured Python verification"* with subtitle.
- Maps `PLATFORM_CAPABILITIES` from `overviewData.ts` into a responsive grid of `Card` components.
- Each capability card shows a Lucide icon in a sage-soft circle, title, and description.
- Hover transition on card border.

#### Section E — FinalCtaSection
- Deep forest-green `bg-speckle-forest` rounded container.
- Heading: *"Ready to examine your Python code?"*
- Supporting text about starting a verification workflow.
- **"Start New Verification"** button: `<Link to="/verify">` → navigates to `/verify`.

### File Connectivity
- `OverviewPage.tsx` → imports `HeroSection`, `ResearchObjectiveSection`, `WorkflowSection`, `CapabilitiesSection`, `FinalCtaSection` via `src/components/overview/index.ts`.
- `HeroSection.tsx` → imports `Button` from `../common`, `Link` from `react-router-dom`, icons from `lucide-react`.
- `ResearchObjectiveSection.tsx` → imports `Card` from `../common`, icons from `lucide-react`.
- `WorkflowSection.tsx` → imports `WORKFLOW_STEPS` from `./overviewData`, icons from `lucide-react`.
- `CapabilitiesSection.tsx` → imports `Card` from `../common`, `PLATFORM_CAPABILITIES` from `./overviewData`.
- `FinalCtaSection.tsx` → imports `Button` from `../common`, `Link` from `react-router-dom`, icons from `lucide-react`.
- `overviewData.ts` → imports icon types from `lucide-react`. Exports `WorkflowStep`, `CapabilityItem`, `WORKFLOW_STEPS`, `PLATFORM_CAPABILITIES`.

### Responsive Behavior
- Hero typography scales: `text-3xl` → `sm:text-4xl` → `lg:text-5xl`.
- Research section: single column on mobile, 12-col grid split on `lg:`.
- Workflow and capability grids: `1-col` → `md:2-col` → `lg:3-col`.
- Final CTA: stacked on mobile, side-by-side on `md:`.

### Current Implementation Status
- **Status:** Fully implemented (Phase 3). All CTAs navigate correctly. No backend connection; no mock API calls.

---

## 4. Dashboard (`src/pages/DashboardPage.tsx`, `src/components/dashboard/`, `src/data/dashboardData.ts`)

### Module Identification
- **Module Name:** Verification Dashboard
- **Purpose:** Present demonstration verification activity, derived summary metrics, status distribution chart, and recent example Python programs.
- **Files Involved:**
  - `src/pages/DashboardPage.tsx` — Composition layer passing centralized mock data into dashboard sections.
  - `src/types/dashboard.ts` — Interfaces (`DashboardMetric`, `ActivityRecord`, `StatusDistribution`, `RecentProgram`).
  - `src/data/dashboardData.ts` — Fictional demo records (`MOCK_ACTIVITY_RECORDS`, `MOCK_RECENT_PROGRAMS`) and derived computations (`MOCK_DASHBOARD_METRICS`, `MOCK_STATUS_DISTRIBUTION`).
  - `src/components/dashboard/DashboardHeader.tsx` — Heading, `DEMO DATA` badge, and `New Verification` button → `/verify`.
  - `src/components/dashboard/MetricsGrid.tsx` — Responsive 4-card metric summary grid.
  - `src/components/dashboard/RecentActivity.tsx` — Desktop/tablet table and mobile stacked cards with `EmptyState` fallback.
  - `src/components/dashboard/VerificationStatusChart.tsx` — Recharts `BarChart` with forest-green/sage/danger palette, tooltip, legend, and `EmptyState` fallback.
  - `src/components/dashboard/RecentPrograms.tsx` — Example Python program list with `View All History` button → `/history` and `EmptyState` fallback.
  - `src/components/dashboard/statusBadge.ts` — Shared helper mapping `VerificationStatus` to UI labels and `BadgeVariant`.
  - `src/components/dashboard/index.ts` — Barrel export.

### Current Implementation Status
- **Status:** Implemented with demonstration mock data (Phase 4). No real LLM generation, property validation, or backend API calls occur.

---

## 5. Python Verification Workspace (`src/pages/VerificationPage.tsx`, `src/components/workspace/`)

### Module Identification
- **Module Name:** Python Verification Workspace
- **Purpose:** Allow users to enter a project/function name, write or load Python code in Monaco Editor, view live code statistics, validate required inputs, and prepare a typed `VerificationRequest`.
- **Files Involved:**
  - `src/pages/VerificationPage.tsx` — Owns `projectName`, `sourceCode`, `selectedExampleId`, `confirmingClear`, `validationErrors`, and `submissionPreview`.
  - `src/components/workspace/WorkspaceHeader.tsx` — Page heading and `PYTHON ONLY` badge.
  - `src/components/workspace/ProjectNameInput.tsx` — Controlled text input with accessible validation error (`aria-invalid`, `aria-describedby`).
  - `src/components/workspace/EditorToolbar.tsx` — `Load Example` and `Clear` (with inline `Confirm` / `Cancel` confirmation when code is non-empty).
  - `src/components/workspace/PythonEditor.tsx` — Lazy-loaded `@monaco-editor/react` (`language="python"`, `theme="vs-dark"`, `tabSize: 4`, `wordWrap: "on"`, `minimap: { enabled: false }`, `automaticLayout: true`).
  - `src/components/workspace/CodeStatistics.tsx` — Displays target name, `Python` badge, Total Lines, Non-Empty Lines, Tokens (whitespace), and Characters.
  - `src/components/workspace/ExamplePrograms.tsx` — Curated list of 5 sample Python programs (`PYTHON_EXAMPLES`).
  - `src/components/workspace/VerificationActions.tsx` — `Run Verification` button and honest Phase 5 prepared-request preview banner.
  - `src/data/pythonExamples.ts`, `src/utils/codeStats.ts`, `src/services/verificationService.ts`.

### Current Implementation Status
- **Status:** Input workspace implemented (Phase 5) and integrated with the 7-stage mock workflow (Phase 6).

---

## 6. Mock Verification Workflow (`src/components/verification/`, `src/hooks/useVerificationWorkflow.ts`, `src/services/mockVerificationService.ts`)

### Module Identification
- **Module Name:** Seven-Stage Mock Verification Workflow
- **Purpose:** Visually demonstrate the 7-stage CodeSentinel AI pipeline in mock mode without claiming real AST analysis, LLM property generation, property validation, or testing.
- **Files Involved:**
  - `src/data/verificationStages.ts` — Static 7-stage metadata (`Code Submission`, `Syntax Validation`, `AST Analysis`, `Semantic Property Generation`, `Property Validation`, `Property-Based Testing`, `Defect Analysis and Report`), totaling 12 seconds.
  - `src/services/mockVerificationService.ts` — `startMockWorkflowSimulation()` (deterministic timer progression with cleanup function and optional test-only failure index) and `calculateWorkflowProgress()`.
  - `src/hooks/useVerificationWorkflow.ts` — Owns `lifecycleStatus`, `stages`, `activeRequest`, `activeStage`, `progress`, `errorMessage`, `startWorkflow`, `retryWorkflow`, and `resetWorkflow`.
  - `src/components/verification/VerificationProgress.tsx` — Renders `MOCK SIMULATION` badge, progress bar, 7-stage timeline, `Demo Workflow Completed` / `Simulated Workflow Failed` banners, and `Reset` / `Retry` controls.
  - `src/components/verification/VerificationStageRow.tsx` & `stageStatusMeta.ts` — Renders each stage with status icon (`Pending`, `Running`, `Completed`, `Failed`, `Skipped`) and pill badge.

### Current Implementation Status
- **Status:** Mock visual workflow implemented (Phase 6). No real Python analysis, LLM calls, or Hypothesis execution occur.

---

## 7. Placeholder Route Pages

- **`HistoryPage.tsx`** (`/history`): Styled placeholder. Phase 8 pending.

---

## 6. Environment Configuration & Domain Types
- **`src/config/env.ts`**: Implemented (Phase 1).
- **`src/types/verification.ts`**: Implemented (Phase 1).
- **`src/types/dashboard.ts`**: Implemented (Phase 4).
