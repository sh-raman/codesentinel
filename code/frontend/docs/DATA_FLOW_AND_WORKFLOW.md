# CodeSentinel AI — Data Flow and Workflow

## Application Shell Navigation (Phase 2)

```mermaid
flowchart TD
    main["src/main.tsx"] --> app["src/App.tsx (BrowserRouter)"]
    app --> layout["src/layouts/AppLayout.tsx"]
    layout --> sidebar["Sidebar (Desktop & Mobile Drawer)"]
    layout --> header["Header (Route Title + MOCK MODE Badge)"]
    layout --> outlet["Outlet (Active Route Page)"]
    nav["navigation.ts (NAV_ITEMS)"] --> sidebar
    nav --> header
    env["src/config/env.ts"] --> sidebar
    env --> header
    outlet --> overview["OverviewPage (/)"]
    outlet --> dashboard["DashboardPage (/dashboard)"]
    outlet --> verify["VerificationPage (/verify)"]
    outlet --> history["HistoryPage (/history)"]
```

### Navigation Interaction Flow
1. **Desktop / Tablet (≥ 768px):** User clicks `NavLink` → URL updates → `Sidebar` pill highlight moves → `Header` title updates → `<Outlet />` renders target page.
2. **Mobile (< 768px):** User taps hamburger → drawer opens → taps route → `onNavigate` closes drawer + navigates.

---

## Overview Page Composition (Phase 3)

```mermaid
flowchart TD
    page["OverviewPage.tsx"] --> hero["HeroSection"]
    page --> research["ResearchObjectiveSection"]
    page --> workflow["WorkflowSection"]
    page --> caps["CapabilitiesSection"]
    page --> cta["FinalCtaSection"]
    data["overviewData.ts"] --> workflow
    data --> caps
    hero -- "Link to=/verify" --> verify["VerificationPage"]
    hero -- "Link to=/dashboard" --> dashboard["DashboardPage"]
    cta -- "Link to=/verify" --> verify
```

### CTA Navigation Interactions
| Button | Location | Destination | Mechanism |
|---|---|---|---|
| Start Verification | HeroSection | `/verify` | `<Link to="/verify">` wrapping `<Button>` |
| Explore Dashboard | HeroSection | `/dashboard` | `<Link to="/dashboard">` wrapping `<Button>` |
| Start New Verification | FinalCtaSection | `/verify` | `<Link to="/verify">` wrapping `<Button>` |

### Section Rendering Sequence
1. `OverviewPage` renders five children in a `space-y-12 lg:space-y-16` vertical container.
2. Each section component is self-contained: it imports its own icons, static data, and shared `Card`/`Button` primitives.
3. `overviewData.ts` provides typed `WORKFLOW_STEPS` (6 items) and `PLATFORM_CAPABILITIES` (6 items) consumed by `WorkflowSection` and `CapabilitiesSection` respectively.
4. No API calls, hooks, or state management are involved — the page is entirely static presentation.

---

## Dashboard Data Flow (Phase 4)

```mermaid
flowchart TD
    data["src/data/dashboardData.ts"] -->|MOCK_DASHBOARD_METRICS| page["DashboardPage.tsx"]
    data -->|MOCK_ACTIVITY_RECORDS| page
    data -->|MOCK_STATUS_DISTRIBUTION| page
    data -->|MOCK_RECENT_PROGRAMS| page
    page --> header["DashboardHeader"]
    page --> metrics["MetricsGrid"]
    page --> activity["RecentActivity"]
    page --> chart["VerificationStatusChart (Recharts)"]
    page --> programs["RecentPrograms"]
    header -- "Link to=/verify" --> verify["VerificationPage"]
    programs -- "Link to=/history" --> history["HistoryPage"]
```

- `MOCK_DASHBOARD_METRICS` and `MOCK_STATUS_DISTRIBUTION` are derived directly from `MOCK_ACTIVITY_RECORDS` via `computeMetrics()` and `computeStatusDistribution()` rather than hardcoded independently.
- All dashboard components accept props and render `EmptyState` if given empty arrays.

---

## Python Verification Workspace Flow (Phase 5)

```mermaid
flowchart TD
    user["User Input"] --> page["VerificationPage.tsx"]
    examples["src/data/pythonExamples.ts"] -->|onSelectExample| page
    page --> editor["PythonEditor (Lazy Monaco)"]
    page --> toolbar["EditorToolbar (Load / Clear + Confirm)"]
    page --> statsUtil["src/utils/codeStats.ts"]
    statsUtil -->|computeCodeStats| stats["CodeStatistics"]
    page -->|Run Verification| validate["validateWorkspaceInput()"]
    validate -->|Invalid| errors["Inline Field Errors"]
    validate -->|Valid| service["src/services/verificationService.ts"]
    service -->|prepareVerificationRequest + submitVerificationWorkspace| preview["VerificationActions (Prepared Preview)"]
```

- Typing or selecting an example updates `sourceCode` and `projectName` in `VerificationPage`.
- `computeCodeStats(sourceCode)` recalculates `totalLines`, `nonEmptyLines`, `tokenCount`, and `characterCount` deterministically via `useMemo`.
- Clicking `Run Verification` runs `validateWorkspaceInput()`; if valid, `prepareVerificationRequest()` and `submitVerificationWorkspace()` return a `VerificationSubmissionPreview` (`mode: 'mock_pending' | 'api_pending'`) without fabricating verification outcomes.

---

## Seven-Stage Mock Verification Workflow (Phase 6)

```mermaid
flowchart TD
    run["Click Run Verification"] --> validate["validateWorkspaceInput()"]
    validate -->|Valid| prep["prepareVerificationRequest()"]
    prep -->|env.useMockApi === true| hook["useVerificationWorkflow.startWorkflow()"]
    hook --> sim["mockVerificationService.startMockWorkflowSimulation()"]
    sim -->|Preparing 350ms| s1["Stage 1..7 Pending -> Running -> Completed (12s total)"]
    s1 -->|All 7 Completed| done["Demo Workflow Completed Banner"]
    done -->|Retry| hook
    done -->|Reset| idle["Reset to Idle"]
```

- `calculateWorkflowProgress(stages)` computes `Math.round((completedCount / stages.length) * 100)` directly from `stages`.
- `useVerificationWorkflow` blocks duplicate `startWorkflow` calls while `lifecycleStatus` is `'preparing'` or `'running'` and cancels active timers on unmount, reset, or retry.

---

## Planned Workflows (To Be Documented Upon Implementation)
- **Phase 7:** Verification Results & Counterexamples
- **Phase 7:** Verification report & section navigation
- **Phase 8:** Project history & report retrieval
- **Phase 9:** FastAPI adapter execution & error handling
