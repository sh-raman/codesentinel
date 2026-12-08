# CodeSentinel AI — Backend Environment Setup

## 1. Prerequisites

- **Python 3.11** (pinned in `.python-version`)
- **uv** (`0.11.x` or later):
  ```bash
  curl -LsSf https://astral.sh/uv/install.sh | sh
  ```
- **Docker & Docker Compose** (optional, for containerized runs)

---

## 2. Local Setup

```bash
cd /Users/shivam/Desktop/major_project/code/backend

# Create .env from template (optional; defaults work out of the box)
cp .env.example .env

# Install dependencies from uv.lock
uv sync --all-extras
```

> **macOS note:** If `uv sync` sets the `hidden` (`UF_HIDDEN`) flag on `.venv/lib/python3.11/site-packages/codesentinel_backend.pth`, Python's `site.py` may skip it when running `uvicorn` outside `src/`. Clear it with:
> ```bash
> chflags nohidden .venv/lib/python3.11/site-packages/codesentinel_backend.pth
> ```

---

## 3. Running Locally

```bash
uv run uvicorn codesentinel.main:app --reload --host 0.0.0.0 --port 8000
```

Verify:
- `http://localhost:8000/health`
- `http://localhost:8000/api/v1/health`
- `http://localhost:8000/docs` (Swagger UI, development only)

---

## 4. Running Tests & Ruff

```bash
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

---

## 5. Alembic Database Commands

```bash
# Check current migration revision
uv run alembic current

# Apply all migrations
uv run alembic upgrade head

# Check whether models match database schema
uv run alembic check
```

---

## 6. Docker Compose Commands

```bash
# Validate compose configuration
docker compose config

# Build and start backend container
docker compose up --build -d

# Stream logs
docker compose logs -f backend

# Stop containers safely (preserves SQLite volume)
docker compose down

# Stop containers AND remove persistent SQLite volume
docker compose down -v
```
