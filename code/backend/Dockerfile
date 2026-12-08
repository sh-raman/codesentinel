# ──────────────────────────────────────────────────────────────────────────────
# CodeSentinel AI — Backend Dockerfile
#
# Build: docker build -t codesentinel-backend .
# Run:   docker compose up
#
# Design decisions:
# - python:3.11-slim-bookworm: official slim Debian base; small and well-maintained.
# - uv is installed from the official installation script (pinned version).
# - Dependencies are installed from uv.lock before copying source code, so the
#   layer is cached as long as pyproject.toml and uv.lock are unchanged.
# - Application runs as a non-root user (appuser) for defence-in-depth.
# - No .env files, secrets, or virtual environments are copied into the image.
# - Port 8000 is exposed; port mapping is defined in docker-compose.yml.
#
# Security note:
# This container hosts the backend API only. Untrusted Python code submitted
# by users is NEVER executed inside this container. A separate hardened
# execution-worker container will be implemented in a future phase.
# ──────────────────────────────────────────────────────────────────────────────

# ── Stage 1: Dependency installation ─────────────────────────────────────────
FROM python:3.11-slim-bookworm AS builder

# Install uv using the official installer (no pip, no requirements.txt).
COPY --from=ghcr.io/astral-sh/uv:0.11.21 /uv /uvx /usr/local/bin/

WORKDIR /app

# Copy only the dependency manifest and lockfile first.
# This layer is cached until pyproject.toml or uv.lock changes.
COPY pyproject.toml uv.lock .python-version ./

# Install dependencies into a virtual environment inside /app/.venv
# --frozen: use the lockfile exactly (fail if out of sync)
# --no-install-project: skip installing our own package at this stage
RUN uv sync --frozen --no-install-project --no-dev


# ── Stage 2: Runtime image ────────────────────────────────────────────────────
FROM python:3.11-slim-bookworm AS runtime

LABEL maintainer="MP2026CSE160"
LABEL description="CodeSentinel AI — Backend API (Phase 1)"

# Install uv in runtime image too (needed for `uv run` in the entrypoint).
COPY --from=ghcr.io/astral-sh/uv:0.11.21 /uv /uvx /usr/local/bin/

# Create a non-root application user.
RUN groupadd --gid 1001 appgroup \
 && useradd  --uid 1001 --gid appgroup --shell /bin/bash --create-home appuser

WORKDIR /app

# Copy the virtual environment from the builder stage.
COPY --from=builder /app/.venv /app/.venv

# Copy application source code.
COPY pyproject.toml uv.lock .python-version ./
COPY src/ ./src/
COPY migrations/ ./migrations/
COPY alembic.ini ./

# Create the data directory for the SQLite database (will be mounted as a volume).
RUN mkdir -p /app/data && chown -R appuser:appgroup /app

# Switch to the non-root user.
USER appuser

# Activate the virtual environment and ensure src/ is on PYTHONPATH.
ENV PATH="/app/.venv/bin:$PATH"
ENV PYTHONPATH="/app/src"
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1

# Expose the application port.
EXPOSE 8000

# Health check using curl (available in slim images).
HEALTHCHECK --interval=30s --timeout=10s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')" \
    || exit 1

# Start the application.
CMD ["uvicorn", "codesentinel.main:app", \
     "--host", "0.0.0.0", \
     "--port", "8000", \
     "--workers", "1"]
