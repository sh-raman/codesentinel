# CodeSentinel AI — Frontend Setup and Usage

## Prerequisites
- **Node.js:** v20+ (verified with `v26.0.0`)
- **npm:** v10+ (verified with `11.12.1`)

> Note: The Python backend is developed separately using `uv` (`pyproject.toml` / `uv.lock`) and FastAPI. Do not create or use `requirements.txt` for backend dependencies.

---

## Frontend Setup

1. Navigate to the frontend directory:
   ```bash
   cd code/frontend
   ```

2. Install dependencies (uses `package.json` and `package-lock.json`):
   ```bash
   npm install
   ```

3. Configure environment variables (optional; defaults are provided in `src/config/env.ts`):
   ```bash
   cp .env.example .env
   ```

---

## Environment Variables

| Variable | Default | Description |
|---|---|---|
| `VITE_API_BASE_URL` | `http://localhost:8000` | Base URL for the Python FastAPI backend |
| `VITE_USE_MOCK_API` | `true` | Enables simulated mock adapters (`true` / `false`) |

---

## Available Commands

- **Start development server:**
  ```bash
  npm run dev
  ```
- **Run TypeScript type-check:**
  ```bash
  npx tsc -b --noEmit
  ```
- **Run linter (`oxlint`):**
  ```bash
  npm run lint
  ```
- **Build for production:**
  ```bash
  npm run build
  ```
- **Preview production build:**
  ```bash
  npm run preview
  ```

---

## Current Application Scope (Phase 5)
The application shell is active with four routes:
- `/` — **Overview** (Phase 3): Hero branding, research objective, 6-stage verification workflow, platform capabilities, and navigation CTAs.
- `/dashboard` — **Dashboard** (Phase 4): Demonstration metrics, recent verification activity table/cards, Recharts status distribution chart, and recent example Python programs (`DEMO DATA` labeled).
- `/verify` — **New Verification** (Phases 5–6): Python Verification Workspace with Monaco Editor, 5 curated Python examples, live code statistics, validation, and the 7-stage `MOCK SIMULATION` workflow (~12s) with Reset and Retry controls.
- `/history` — Project History (placeholder for Phase 8)

### How to Navigate the Overview Page
1. Run `npm run dev` and open the displayed URL.
2. The Overview page loads at `/` with five sections visible by scrolling:
   - **Hero**: branding, headline, "Start Verification" and "Explore Dashboard" buttons.
   - **Research Objective**: problem statement with candidate-vs-validated property distinction.
   - **Verification Workflow**: 6-step pipeline cards.
   - **Platform Capabilities**: 6 capability cards.
   - **Final CTA**: "Start New Verification" banner.
3. Click "Start Verification" or "Start New Verification" to navigate to `/verify`.
4. Click "Explore Dashboard" to navigate to `/dashboard`.
5. Use the sidebar (desktop/tablet) or hamburger menu (mobile) to navigate between all routes.

On desktop/tablet, navigation is available via the persistent left sidebar. On mobile (`< 768px`), use the top-left menu button in the header to open the navigation drawer.
