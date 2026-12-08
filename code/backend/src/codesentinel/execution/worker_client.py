"""
Trusted worker client interface and hardened Docker container runner.

Security invariants:
- Never mounts host directories, the SQLite database, or /var/run/docker.sock.
- Never passes application secrets or .env variables to the container.
- Enforces --network=none, --read-only, --cap-drop=ALL, no-new-privileges,
  non-root UID 10001, CPU, memory, and PID limits.
- Explicitly force-removes timed-out containers (`docker rm -f`).
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Protocol, runtime_checkable

from pydantic import ValidationError

from codesentinel.config import settings
from codesentinel.execution.resource_limits import WorkerResourceLimits
from codesentinel.execution.worker_protocol import (
    WorkerExecutionRequest,
    WorkerExecutionResponse,
)

logger = logging.getLogger(__name__)


class WorkerExecutionError(RuntimeError):
    """Raised when the isolated worker fails to start or returns malformed output."""


@runtime_checkable
class WorkerClient(Protocol):
    """Abstraction over isolated untrusted code execution."""

    async def execute(
        self,
        request: WorkerExecutionRequest,
        *,
        limits: WorkerResourceLimits | None = None,
    ) -> WorkerExecutionResponse:
        """Execute a trusted harness in isolation and return a validated response."""


class DockerWorkerClient:
    """Runs disposable, hardened Docker containers for untrusted Python execution."""

    def __init__(
        self,
        *,
        image: str | None = None,
        max_concurrent: int | None = None,
    ) -> None:
        self._image = image or settings.worker_image
        self._semaphore = asyncio.Semaphore(max_concurrent or settings.worker_max_concurrent)

    def build_docker_args(
        self,
        container_name: str,
        limits: WorkerResourceLimits,
    ) -> list[str]:
        """Construct hardened `docker run` arguments without any host mounts or secrets."""
        return [
            "docker",
            "run",
            "--rm",
            "-i",
            "--init",
            "--name",
            container_name,
            "--network=none",
            "--read-only",
            "--tmpfs",
            f"/tmp:rw,noexec,nosuid,size={limits.tmpfs_size}",  # noqa: S108
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges:true",
            "--user=10001:10001",
            f"--memory={limits.memory_limit}",
            f"--memory-swap={limits.memory_limit}",
            f"--cpus={limits.cpu_limit}",
            f"--pids-limit={limits.pids_limit}",
            self._image,
        ]

    async def _force_remove_container(self, container_name: str) -> None:
        try:
            proc = await asyncio.create_subprocess_exec(
                "docker",
                "rm",
                "-f",
                container_name,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
            await asyncio.wait_for(proc.wait(), timeout=5.0)
        except Exception:
            logger.warning("Failed to force-remove timed-out container %s", container_name)

    async def execute(
        self,
        request: WorkerExecutionRequest,
        *,
        limits: WorkerResourceLimits | None = None,
    ) -> WorkerExecutionResponse:
        active_limits = limits or WorkerResourceLimits()
        container_name = f"cs_worker_{request.execution_id[:24]}"
        args = self.build_docker_args(container_name, active_limits)
        payload_bytes = request.model_dump_json(by_alias=True).encode("utf-8")

        async with self._semaphore:
            try:
                proc = await asyncio.create_subprocess_exec(
                    *args,
                    stdin=asyncio.subprocess.PIPE,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )
            except FileNotFoundError as exc:
                msg = "Docker CLI is not available on this host."
                raise WorkerExecutionError(msg) from exc

            try:
                stdout_b, stderr_b = await asyncio.wait_for(
                    proc.communicate(input=payload_bytes),
                    timeout=float(active_limits.timeout_seconds),
                )
            except asyncio.CancelledError:
                proc.kill()
                await self._force_remove_container(container_name)
                raise
            except TimeoutError:
                proc.kill()
                await self._force_remove_container(container_name)
                return WorkerExecutionResponse(
                    execution_id=request.execution_id,
                    worker_status="timeout",
                    test_status="timeout",
                    tests_executed=0,
                    tests_passed=0,
                    tests_failed=0,
                    tests_skipped=0,
                    duration_ms=active_limits.timeout_seconds * 1000,
                    stderr=f"Execution terminated after {active_limits.timeout_seconds}s timeout.",
                    failure_category="execution_timeout",
                    timed_out=True,
                )

        if len(stdout_b) > active_limits.max_output_bytes:
            msg = "Worker stdout exceeded maximum allowed size."
            raise WorkerExecutionError(msg)

        if proc.returncode == 137:
            return WorkerExecutionResponse(
                execution_id=request.execution_id,
                worker_status="resource_limit_exceeded",
                test_status="resource_limit_exceeded",
                tests_executed=0,
                tests_passed=0,
                tests_failed=0,
                tests_skipped=0,
                duration_ms=0,
                stderr=stderr_b.decode("utf-8", errors="replace")[:1000],
                failure_category="oom_or_sigkill",
                resource_limit_exceeded=True,
            )

        raw_stdout = stdout_b.decode("utf-8", errors="replace").strip()
        if not raw_stdout:
            err_preview = stderr_b.decode("utf-8", errors="replace")[:500]
            msg = f"Worker exited ({proc.returncode}) with empty stdout: {err_preview}"
            raise WorkerExecutionError(msg)

        try:
            data = json.loads(raw_stdout)
            parsed = WorkerExecutionResponse.model_validate(data)
        except (json.JSONDecodeError, ValidationError) as exc:
            msg = f"Worker returned malformed response: {type(exc).__name__}"
            raise WorkerExecutionError(msg) from exc

        if parsed.execution_id != request.execution_id:
            msg = (
                f"Worker returned mismatched executionId "
                f"'{parsed.execution_id}' (expected '{request.execution_id}')."
            )
            raise WorkerExecutionError(msg)

        return parsed
