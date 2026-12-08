"""Strict JSON-based Pydantic v2 protocol between orchestrator and isolated worker."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class _WorkerModel(BaseModel):
    model_config = ConfigDict(populate_by_name=True)


class WorkerCounterexample(_WorkerModel):
    """JSON-safe counterexample returned by the isolated worker."""

    inputs: Any
    observed_output: Any = Field(alias="observedOutput", default=None)
    expected_behavior: str | None = Field(alias="expectedBehavior", default=None)
    failure_message: str = Field(alias="failureMessage", default="")
    serialization_incomplete: bool = Field(alias="serializationIncomplete", default=False)


class WorkerExecutionRequest(_WorkerModel):
    """Bounded execution payload sent to the isolated container over stdin."""

    execution_id: str = Field(alias="executionId", min_length=1, max_length=64)
    verification_run_id: str = Field(alias="verificationRunId", min_length=1, max_length=64)
    source_code: str = Field(alias="sourceCode", min_length=1, max_length=50_000)
    harness_code: str = Field(alias="harnessCode", min_length=1, max_length=100_000)


class WorkerExecutionResponse(_WorkerModel):
    """Strict, validated response returned by the isolated worker over stdout."""

    execution_id: str = Field(alias="executionId")
    worker_status: str = Field(alias="workerStatus")
    test_status: str = Field(alias="testStatus")
    tests_executed: int = Field(alias="testsExecuted", ge=0)
    tests_passed: int = Field(alias="testsPassed", ge=0)
    tests_failed: int = Field(alias="testsFailed", ge=0)
    tests_skipped: int = Field(alias="testsSkipped", ge=0)
    duration_ms: int = Field(alias="durationMs", ge=0)
    stdout: str = Field(default="", max_length=32_768)
    stderr: str = Field(default="", max_length=32_768)
    failure_category: str | None = Field(alias="failureCategory", default=None)
    counterexample: WorkerCounterexample | None = None
    timed_out: bool = Field(alias="timedOut", default=False)
    resource_limit_exceeded: bool = Field(alias="resourceLimitExceeded", default=False)
    worker_version: str = Field(alias="workerVersion", default="unknown")
    hypothesis_version: str = Field(alias="hypothesisVersion", default="unknown")
    python_version: str = Field(alias="pythonVersion", default="unknown")
    reproducibility: dict[str, Any] = Field(default_factory=dict)
