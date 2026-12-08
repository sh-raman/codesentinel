# CodeSentinel AI — Docker & Security Architecture (Phase 1)

## 1. Backend Container Architecture

The backend is packaged using a multi-stage `Dockerfile` based on `python:3.11-slim-bookworm`:
- **Builder stage:** Installs `uv` (0.11.21) and runs `uv sync --frozen --no-install-project --no-dev` using `pyproject.toml` and `uv.lock` for deterministic, layer-cached dependency installation.
- **Runtime stage:** Copies `/build/.venv`, `src/`, `migrations/`, and `alembic.ini`. Sets `PYTHONPATH="/app/src"` and `PATH="/app/.venv/bin:$PATH"`.
- **Non-root execution:** Creates `appgroup` (GID `1001`) and `appuser` (UID `1001`), sets ownership of `/app`, and switches to `USER appuser` before starting Uvicorn on port `8000`.
- **`.dockerignore`:** Excludes `.venv/`, `.env`, `data/`, `*.db`, `docs/`, `tests/`, and `.git/` from the build context.

---

## 2. Docker Compose Usage

`docker-compose.yml` runs the `backend` service only (no separate SQLite container, as SQLite is file-based):
- Maps `8000:8000`.
- Loads optional `.env` (`required: false`).
- Persists SQLite via named volume `codesentinel_data:/app/data`.
- Configures `HEALTHCHECK` against `http://localhost:8000/health`.
- Caps memory at `512M` under `deploy.resources.limits`.

---

## 3. Environment & Secret Handling

- `.env` is excluded from Git (`.gitignore`) and Docker builds (`.dockerignore`).
- `.env.example` contains only non-sensitive defaults and commented placeholders for future LLM keys.
- No API keys or secrets are baked into the Docker image.
- Health and error responses never expose environment variables, file paths, or stack traces.
- CORS is restricted to `CORS_ORIGINS` (`http://localhost:5173,http://localhost:5174` in development) with `allow_credentials=False`.

---

## 4. Isolated Execution Worker (Implemented in Phase 6)

Untrusted user-submitted Python programs execute **only** inside disposable `codesentinel-worker:phase6` containers (`worker/Dockerfile`, `worker/runner.py`) launched via `DockerWorkerClient`:
1. **Separate Image & Non-Root User:** Contains only Python 3.11 and `hypothesis==6.170.32`, running as `workeruser` (`UID 10001`) via `python -I /worker/runner.py`.
2. **Least Privilege & Read-Only Root:** Launched with `--cap-drop=ALL`, `--security-opt=no-new-privileges:true`, `--read-only`, and `--tmpfs /tmp:rw,noexec,nosuid,size=32m`.
3. **No Network:** Launched with `--network=none`.
4. **Resource Quotas:** Enforces `--memory=256m`, `--memory-swap=256m`, `--cpus=0.5`, `--pids-limit=32`, concurrency semaphore (`WORKER_MAX_CONCURRENT`), and explicit `docker rm -f` termination on `WORKER_TIMEOUT_SECONDS`.
5. **No Host/Socket/Secret Mounts:** Zero `-v` mounts, zero `-e` secrets, zero `/var/run/docker.sock` access, and zero database access.
6. **Known Limitations:** Standard Docker containers share the host Linux kernel; gVisor/Firecracker microVM isolation is not configured in this local prototype. Passing a finite Hypothesis run does not prove mathematical correctness for all inputs.
