# ──────────────────────────────────────────────────────────────────────────────
# CodeSentinel AI — Isolated Untrusted Python Execution Worker (Phase 6)
#
# Build: docker build -t codesentinel-worker:phase6 ./worker
#
# Security design:
# - Contains ONLY Python 3.11 + Hypothesis (no FastAPI, SQLAlchemy, LLM SDKs).
# - Runs as non-root UID 10001.
# - Designed to be launched with:
#     --network=none --read-only --tmpfs /tmp:rw,noexec,nosuid,size=32m
#     --cap-drop=ALL --security-opt=no-new-privileges:true
#     --pids-limit=32 --memory=256m --cpus=0.5
# - Communicates exclusively over stdin/stdout JSON (no DB, no host mounts).
# ──────────────────────────────────────────────────────────────────────────────
FROM python:3.11-slim-bookworm

RUN pip install --no-cache-dir "hypothesis==6.170.32"

RUN groupadd --gid 10001 worker \
 && useradd --uid 10001 --gid worker --shell /bin/false --no-create-home workeruser

WORKDIR /worker
COPY runner.py /worker/runner.py
RUN chmod 0555 /worker/runner.py

USER workeruser

ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1
ENV HOME=/tmp

ENTRYPOINT ["python", "-I", "/worker/runner.py"]
