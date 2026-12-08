"""
Isolated execution worker entrypoint.

Runs inside a disposable, network-disabled, read-only Docker container.
Reads a single JSON WorkerRequest from stdin, executes the trusted Hypothesis
test harness against the submitted Python module inside an ephemeral /tmp
workspace, and prints a single bounded JSON WorkerResponse to stdout.

Security invariants:
- No database access, no network access, no host mounts, no secrets.
- Never uses pickle.
- Cleans up its ephemeral /tmp directory in finally.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import platform
import sys
import tempfile
import time
import traceback
from pathlib import Path
from typing import Any

import hypothesis

RUNNER_VERSION = "1.0.0"
MAX_STDIO_CHARS = 16_384


def _to_json_safe(value: Any, *, depth: int = 0) -> tuple[Any, bool]:
    """Convert arbitrary Python values into bounded JSON-safe structures."""
    if depth > 6:
        return repr(value)[:200], True
    if value is None or isinstance(value, (bool, int, str)):
        if isinstance(value, str) and len(value) > 1000:
            return value[:1000] + "...[truncated]", True
        return value, False
    if isinstance(value, float):
        if value != value or value in (float("inf"), float("-inf")):
            return repr(value), True
        return value, False
    if isinstance(value, (list, tuple)):
        incomplete = False
        items = []
        for item in value[:50]:
            safe_item, inc = _to_json_safe(item, depth=depth + 1)
            items.append(safe_item)
            incomplete = incomplete or inc
        if len(value) > 50:
            incomplete = True
        return items, incomplete
    if isinstance(value, set):
        safe_items, inc = _to_json_safe(list(value), depth=depth + 1)
        return safe_items, True or inc
    if isinstance(value, dict):
        incomplete = False
        out: dict[str, Any] = {}
        for k, v in list(value.items())[:50]:
            safe_v, inc = _to_json_safe(v, depth=depth + 1)
            out[str(k)] = safe_v
            incomplete = incomplete or inc
        if len(value) > 50:
            incomplete = True
        return out, incomplete
    return repr(value)[:300], True


def _bounded_text(buf: io.StringIO, limit: int = MAX_STDIO_CHARS) -> str:
    val = buf.getvalue()
    if len(val) > limit:
        return val[:limit] + "\n...[output truncated]"
    return val


def main() -> int:
    start = time.perf_counter()
    raw_stdin = sys.stdin.read()
    try:
        req = json.loads(raw_stdin)
    except Exception as exc:
        resp = {
            "executionId": "unknown",
            "workerStatus": "error",
            "testStatus": "error",
            "testsExecuted": 0,
            "testsPassed": 0,
            "testsFailed": 0,
            "testsSkipped": 0,
            "durationMs": 0,
            "stdout": "",
            "stderr": f"Invalid worker request JSON: {type(exc).__name__}",
            "failureCategory": "malformed_worker_request",
            "counterexample": None,
            "timedOut": False,
            "resourceLimitExceeded": False,
            "workerVersion": RUNNER_VERSION,
            "hypothesisVersion": hypothesis.__version__,
            "pythonVersion": platform.python_version(),
            "reproducibility": {},
        }
        sys.stdout.write(json.dumps(resp))
        return 0

    execution_id = str(req.get("executionId") or "unknown")
    source_code = str(req.get("sourceCode") or "")
    harness_code = str(req.get("harnessCode") or "")

    stdout_buf = io.StringIO()
    stderr_buf = io.StringIO()

    with tempfile.TemporaryDirectory(dir="/tmp", prefix="cs_exec_") as tmp_dir:
        tmp_path = Path(tmp_dir)
        subject_path = tmp_path / "subject_mod.py"
        harness_path = tmp_path / "harness_mod.py"
        subject_path.write_text(source_code, encoding="utf-8")
        harness_path.write_text(harness_code, encoding="utf-8")

        sys.path.insert(0, str(tmp_path))
        os.environ["HYPOTHESIS_STORAGE_DIRECTORY"] = str(tmp_path / ".hypothesis")

        namespace: dict[str, Any] = {"__name__": "__codesentinel_harness__"}
        test_status = "error"
        worker_status = "completed"
        failure_category: str | None = None
        counterexample: dict[str, Any] | None = None
        tests_executed = 0
        tests_passed = 0
        tests_failed = 0
        tests_skipped = 0
        repro_meta: dict[str, Any] = {}

        try:
            with contextlib.redirect_stdout(stdout_buf), contextlib.redirect_stderr(stderr_buf):
                compiled = compile(harness_code, str(harness_path), "exec")
                exec(compiled, namespace)  # noqa: S102
                run_fn = namespace.get("run_harness")
                if not callable(run_fn):
                    raise RuntimeError("Trusted harness missing run_harness() entrypoint.")
                outcome = run_fn()

            tests_executed = int(outcome.get("testsExecuted", 0))
            tests_passed = int(outcome.get("testsPassed", 0))
            tests_failed = int(outcome.get("testsFailed", 0))
            tests_skipped = int(outcome.get("testsSkipped", 0))
            test_status = str(outcome.get("testStatus", "error"))
            failure_category = outcome.get("failureCategory")
            repro_meta = outcome.get("reproducibility") or {}

            raw_ce = outcome.get("counterexample")
            if isinstance(raw_ce, dict):
                safe_inputs, incomplete = _to_json_safe(raw_ce.get("inputs"))
                safe_obs, inc_obs = _to_json_safe(raw_ce.get("observedOutput"))
                counterexample = {
                    "inputs": safe_inputs,
                    "observedOutput": safe_obs,
                    "expectedBehavior": raw_ce.get("expectedBehavior"),
                    "failureMessage": str(raw_ce.get("failureMessage") or "")[:1000],
                    "serializationIncomplete": incomplete or inc_obs,
                }
        except MemoryError:
            worker_status = "resource_limit_exceeded"
            test_status = "resource_limit_exceeded"
            failure_category = "memory_limit_exceeded"
        except Exception as exc:
            worker_status = "error"
            test_status = "error"
            failure_category = f"harness_exception:{type(exc).__name__}"
            stderr_buf.write(traceback.format_exc(limit=5))
        finally:
            if str(tmp_path) in sys.path:
                sys.path.remove(str(tmp_path))

    duration_ms = max(0, int((time.perf_counter() - start) * 1000))
    resp = {
        "executionId": execution_id,
        "workerStatus": worker_status,
        "testStatus": test_status,
        "testsExecuted": tests_executed,
        "testsPassed": tests_passed,
        "testsFailed": tests_failed,
        "testsSkipped": tests_skipped,
        "durationMs": duration_ms,
        "stdout": _bounded_text(stdout_buf),
        "stderr": _bounded_text(stderr_buf),
        "failureCategory": failure_category,
        "counterexample": counterexample,
        "timedOut": False,
        "resourceLimitExceeded": worker_status == "resource_limit_exceeded",
        "workerVersion": RUNNER_VERSION,
        "hypothesisVersion": hypothesis.__version__,
        "pythonVersion": platform.python_version(),
        "reproducibility": repro_meta,
    }
    sys.stdout.write(json.dumps(resp))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
