"""Controlled resource limits and execution status enums for Phase 6."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from codesentinel.config import settings


class ExecutionOutcomeStatus(StrEnum):
    """Granular execution outcome status (mapped cleanly to DB TestExecutionRecord)."""

    PASSED = "passed"
    FAILED = "failed"
    ERROR = "error"
    TIMEOUT = "timeout"
    RESOURCE_LIMIT_EXCEEDED = "resource_limit_exceeded"
    SKIPPED = "skipped"
    INCONCLUSIVE = "inconclusive"
    UNSUPPORTED = "unsupported"


class MutationOutcomeStatus(StrEnum):
    """Classification of a mutation execution."""

    KILLED = "killed"
    SURVIVED = "survived"
    INVALID = "invalid"
    INCONCLUSIVE = "inconclusive"
    EQUIVALENT_SUSPECTED = "equivalent_suspected"
    NOT_APPLICABLE = "not_applicable"


@dataclass(frozen=True)
class WorkerResourceLimits:
    """Security and resource bounds enforced on disposable worker containers."""

    timeout_seconds: int = settings.worker_timeout_seconds
    memory_limit: str = settings.worker_memory_limit
    cpu_limit: str = settings.worker_cpu_limit
    pids_limit: int = settings.worker_pids_limit
    max_output_bytes: int = settings.worker_max_output_bytes
    tmpfs_size: str = "32m"
