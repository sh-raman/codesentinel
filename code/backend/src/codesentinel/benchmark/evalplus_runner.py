"""Isolated Docker worker adapter for EvalPlus base/plus tests and oracle checks."""

from __future__ import annotations

import json
import uuid
from typing import Any

from pydantic import BaseModel, Field

from codesentinel.benchmark.datasets import BenchmarkProblem
from codesentinel.execution.resource_limits import WorkerResourceLimits
from codesentinel.execution.worker_client import WorkerClient
from codesentinel.execution.worker_protocol import (
    WorkerExecutionRequest,
    WorkerExecutionResponse,
)


class EvalPlusBaselineOutcome(BaseModel):
    """Result of executing EvalPlus base and plus suites inside the Docker worker."""

    task_id: str
    worker_status: str
    test_status: str
    base_total: int = Field(ge=0)
    base_passed: int = Field(ge=0)
    plus_total: int = Field(ge=0)
    plus_passed: int = Field(ge=0)
    detected_by_base: bool
    detected_by_plus: bool
    detected_by_evalplus: bool
    inconclusive: bool = False
    failure_category: str | None = None
    first_failing_suite: str | None = None
    failure_detail: str | None = None
    counterexample: dict[str, Any] | None = None
    duration_ms: int = Field(ge=0, default=0)


class OracleDisagreementOutcome(BaseModel):
    """Result of checking candidate vs. reference on a CodeSentinel counterexample."""

    checked: bool
    disagrees: bool
    inconclusive: bool = False
    candidate_output: Any = None
    reference_output: Any = None
    detail: str = ""


def build_evalplus_harness(
    *,
    entry_point: str,
    reference_source: str,
    base_inputs: list[Any],
    plus_inputs: list[Any],
    atol: float = 0.0,
) -> str:
    """Build a self-contained harness executed inside the isolated Docker worker."""
    return f"""
import copy
import json
import math
import subject_mod

ENTRY_POINT = {entry_point!r}
REFERENCE_SOURCE = {reference_source!r}
BASE_INPUTS = json.loads({json.dumps(base_inputs)!r})
PLUS_INPUTS = json.loads({json.dumps(plus_inputs)!r})
ATOL = {float(atol)!r}


def _close_equal(actual, expected, atol: float) -> bool:
    if type(actual) is bool or type(expected) is bool:
        return actual is expected
    if isinstance(actual, (int, float)) and isinstance(expected, (int, float)):
        if math.isnan(actual) and math.isnan(expected):
            return True
        if atol > 0.0:
            return abs(float(actual) - float(expected)) <= atol
        return actual == expected
    if isinstance(actual, (list, tuple)) and isinstance(expected, (list, tuple)):
        if len(actual) != len(expected):
            return False
        return all(_close_equal(a, b, atol) for a, b in zip(actual, expected))
    if isinstance(actual, dict) and isinstance(expected, dict):
        if actual.keys() != expected.keys():
            return False
        return all(_close_equal(actual[k], expected[k], atol) for k in actual)
    return actual == expected


def _call_fn(fn, raw_args):
    args = copy.deepcopy(raw_args)
    if isinstance(args, list):
        return fn(*args)
    return fn(args)


def run_harness():
    ref_ns = {{}}
    exec(compile(REFERENCE_SOURCE, "<evalplus_reference>", "exec"), ref_ns)
    ref_fn = ref_ns.get(ENTRY_POINT)
    cand_fn = getattr(subject_mod, ENTRY_POINT, None)
    if not callable(ref_fn):
        return {{
            "testsExecuted": 0,
            "testsPassed": 0,
            "testsFailed": 0,
            "testsSkipped": 0,
            "testStatus": "error",
            "failureCategory": "missing_reference_entrypoint",
            "reproducibility": {{}},
        }}
    if not callable(cand_fn):
        return {{
            "testsExecuted": len(BASE_INPUTS) + len(PLUS_INPUTS),
            "testsPassed": 0,
            "testsFailed": len(BASE_INPUTS) + len(PLUS_INPUTS),
            "testsSkipped": 0,
            "testStatus": "failed",
            "failureCategory": "missing_candidate_entrypoint",
            "counterexample": {{
                "inputs": BASE_INPUTS[0] if BASE_INPUTS else None,
                "observedOutput": None,
                "expectedBehavior": f"Callable {{ENTRY_POINT}} defined",
                "failureMessage": f"Candidate does not define callable '{{ENTRY_POINT}}'.",
            }},
            "reproducibility": {{
                "baseTotal": len(BASE_INPUTS),
                "basePassed": 0,
                "plusTotal": len(PLUS_INPUTS),
                "plusPassed": 0,
                "firstFailingSuite": "base" if BASE_INPUTS else "plus",
            }},
        }}

    base_passed = 0
    plus_passed = 0
    first_failing_suite = None
    first_ce = None

    for suite_name, inputs in (("base", BASE_INPUTS), ("plus", PLUS_INPUTS)):
        for idx, case_args in enumerate(inputs):
            try:
                expected = _call_fn(ref_fn, case_args)
                ref_exc = None
            except Exception as exc:
                expected = None
                ref_exc = type(exc).__name__

            try:
                actual = _call_fn(cand_fn, case_args)
                cand_exc = None
            except Exception as exc:
                actual = None
                cand_exc = f"{{type(exc).__name__}}: {{exc}}"

            matched = False
            if ref_exc is not None:
                matched = cand_exc is not None and cand_exc.startswith(ref_exc)
            elif cand_exc is None:
                matched = _close_equal(actual, expected, ATOL)

            if matched:
                if suite_name == "base":
                    base_passed += 1
                else:
                    plus_passed += 1
            elif first_ce is None:
                first_failing_suite = suite_name
                first_ce = {{
                    "inputs": case_args,
                    "observedOutput": cand_exc if cand_exc is not None else actual,
                    "expectedBehavior": ref_exc if ref_exc is not None else repr(expected)[:300],
                    "failureMessage": (
                        f"EvalPlus {{suite_name}} case #{{idx}} failed for {{ENTRY_POINT}}."
                    ),
                }}

    total = len(BASE_INPUTS) + len(PLUS_INPUTS)
    passed = base_passed + plus_passed
    failed = total - passed
    return {{
        "testsExecuted": total,
        "testsPassed": passed,
        "testsFailed": failed,
        "testsSkipped": 0,
        "testStatus": "passed" if failed == 0 else "failed",
        "failureCategory": None if failed == 0 else f"evalplus_{{first_failing_suite}}_failure",
        "counterexample": first_ce,
        "reproducibility": {{
            "baseTotal": len(BASE_INPUTS),
            "basePassed": base_passed,
            "plusTotal": len(PLUS_INPUTS),
            "plusPassed": plus_passed,
            "firstFailingSuite": first_failing_suite,
        }},
    }}
"""


def build_counterexample_oracle_harness(
    *,
    entry_point: str,
    reference_source: str,
    serialized_input: Any,
    atol: float = 0.0,
) -> str:
    """Build an isolated harness comparing candidate vs. reference on one counterexample."""
    return f"""
import copy
import json
import math
import subject_mod

ENTRY_POINT = {entry_point!r}
REFERENCE_SOURCE = {reference_source!r}
SERIALIZED_INPUT = json.loads({json.dumps(serialized_input)!r})
ATOL = {float(atol)!r}


def _close_equal(actual, expected, atol: float) -> bool:
    if type(actual) is bool or type(expected) is bool:
        return actual is expected
    if isinstance(actual, (int, float)) and isinstance(expected, (int, float)):
        if math.isnan(actual) and math.isnan(expected):
            return True
        if atol > 0.0:
            return abs(float(actual) - float(expected)) <= atol
        return actual == expected
    if isinstance(actual, (list, tuple)) and isinstance(expected, (list, tuple)):
        if len(actual) != len(expected):
            return False
        return all(_close_equal(a, b, atol) for a, b in zip(actual, expected))
    if isinstance(actual, dict) and isinstance(expected, dict):
        if actual.keys() != expected.keys():
            return False
        return all(_close_equal(actual[k], expected[k], atol) for k in actual)
    return actual == expected


def _invoke(fn, payload):
    data = copy.deepcopy(payload)
    if isinstance(data, dict):
        return fn(**data)
    if isinstance(data, list):
        return fn(*data)
    return fn(data)


def run_harness():
    ref_ns = {{}}
    exec(compile(REFERENCE_SOURCE, "<evalplus_reference>", "exec"), ref_ns)
    ref_fn = ref_ns.get(ENTRY_POINT)
    cand_fn = getattr(subject_mod, ENTRY_POINT, None)
    if not callable(ref_fn) or not callable(cand_fn):
        return {{
            "testsExecuted": 1,
            "testsPassed": 0,
            "testsFailed": 1,
            "testsSkipped": 0,
            "testStatus": "failed",
            "failureCategory": "missing_entrypoint",
            "reproducibility": {{"disagrees": True, "detail": "Missing callable entrypoint."}},
        }}

    try:
        ref_out = _invoke(ref_fn, SERIALIZED_INPUT)
        ref_exc = None
    except Exception as exc:
        ref_out = None
        ref_exc = type(exc).__name__

    try:
        cand_out = _invoke(cand_fn, SERIALIZED_INPUT)
        cand_exc = None
    except Exception as exc:
        cand_out = None
        cand_exc = type(exc).__name__

    if ref_exc is not None or cand_exc is not None:
        agrees = ref_exc == cand_exc
    else:
        agrees = _close_equal(cand_out, ref_out, ATOL)

    return {{
        "testsExecuted": 1,
        "testsPassed": 1 if agrees else 0,
        "testsFailed": 0 if agrees else 1,
        "testsSkipped": 0,
        "testStatus": "passed" if agrees else "failed",
        "failureCategory": None if agrees else "reference_disagreement",
        "counterexample": {{
            "inputs": SERIALIZED_INPUT,
            "observedOutput": cand_exc or cand_out,
            "expectedBehavior": ref_exc or repr(ref_out)[:300],
            "failureMessage": (
                "Candidate agrees with reference."
                if agrees
                else "Candidate disagrees with reference."
            ),
        }},
        "reproducibility": {{
            "disagrees": not agrees,
            "candidateOutput": cand_exc or repr(cand_out)[:200],
            "referenceOutput": ref_exc or repr(ref_out)[:200],
        }},
    }}
"""


async def run_evalplus_baseline(
    *,
    worker_client: WorkerClient,
    problem: BenchmarkProblem,
    candidate_source: str,
    run_id: str,
    limits: WorkerResourceLimits | None = None,
) -> EvalPlusBaselineOutcome:
    """Execute EvalPlus base and plus inputs against a candidate in the Docker worker."""
    harness = build_evalplus_harness(
        entry_point=problem.entry_point,
        reference_source=problem.reference_source,
        base_inputs=problem.base_input,
        plus_inputs=problem.plus_input,
        atol=problem.atol,
    )
    req = WorkerExecutionRequest(
        execution_id=f"ep_{uuid.uuid4().hex[:20]}",
        verification_run_id=run_id[:64],
        source_code=candidate_source,
        harness_code=harness,
    )
    resp: WorkerExecutionResponse = await worker_client.execute(req, limits=limits)
    repro = resp.reproducibility or {}
    base_total = int(repro.get("baseTotal", len(problem.base_input)))
    plus_total = int(repro.get("plusTotal", len(problem.plus_input)))
    base_passed = int(repro.get("basePassed", 0))
    plus_passed = int(repro.get("plusPassed", 0))

    clean = (
        resp.worker_status == "completed"
        and not resp.timed_out
        and not resp.resource_limit_exceeded
        and resp.test_status in {"passed", "failed"}
    )
    if not clean:
        return EvalPlusBaselineOutcome(
            task_id=problem.task_id,
            worker_status=resp.worker_status,
            test_status=resp.test_status,
            base_total=base_total,
            base_passed=base_passed,
            plus_total=plus_total,
            plus_passed=plus_passed,
            detected_by_base=False,
            detected_by_plus=False,
            detected_by_evalplus=False,
            inconclusive=True,
            failure_category=resp.failure_category,
            first_failing_suite=repro.get("firstFailingSuite"),
            failure_detail=resp.stderr or resp.failure_category,
            counterexample=resp.counterexample.model_dump(by_alias=True)
            if resp.counterexample
            else None,
            duration_ms=resp.duration_ms,
        )

    detected_by_base = base_passed < base_total
    detected_by_plus = plus_passed < plus_total
    return EvalPlusBaselineOutcome(
        task_id=problem.task_id,
        worker_status=resp.worker_status,
        test_status=resp.test_status,
        base_total=base_total,
        base_passed=base_passed,
        plus_total=plus_total,
        plus_passed=plus_passed,
        detected_by_base=detected_by_base,
        detected_by_plus=detected_by_plus,
        detected_by_evalplus=detected_by_base or detected_by_plus,
        inconclusive=False,
        failure_category=resp.failure_category,
        first_failing_suite=repro.get("firstFailingSuite"),
        counterexample=resp.counterexample.model_dump(by_alias=True)
        if resp.counterexample
        else None,
        duration_ms=resp.duration_ms,
    )


async def verify_counterexample_against_reference(
    *,
    worker_client: WorkerClient,
    problem: BenchmarkProblem,
    candidate_source: str,
    serialized_input: Any,
    run_id: str,
    limits: WorkerResourceLimits | None = None,
) -> OracleDisagreementOutcome:
    """Confirm in Docker whether candidate and reference disagree on a counterexample input."""
    harness = build_counterexample_oracle_harness(
        entry_point=problem.entry_point,
        reference_source=problem.reference_source,
        serialized_input=serialized_input,
        atol=problem.atol,
    )
    req = WorkerExecutionRequest(
        execution_id=f"ce_{uuid.uuid4().hex[:20]}",
        verification_run_id=run_id[:64],
        source_code=candidate_source,
        harness_code=harness,
    )
    resp = await worker_client.execute(req, limits=limits)
    if (
        resp.worker_status != "completed"
        or resp.timed_out
        or resp.resource_limit_exceeded
        or resp.test_status not in {"passed", "failed"}
    ):
        return OracleDisagreementOutcome(
            checked=True,
            disagrees=False,
            inconclusive=True,
            detail=f"Worker did not complete cleanly: {resp.worker_status}/{resp.test_status}",
        )
    repro = resp.reproducibility or {}
    return OracleDisagreementOutcome(
        checked=True,
        disagrees=bool(repro.get("disagrees", resp.test_status == "failed")),
        inconclusive=False,
        candidate_output=repro.get("candidateOutput"),
        reference_output=repro.get("referenceOutput"),
        detail=(
            resp.counterexample.failure_message
            if resp.counterexample
            else "Counterexample oracle comparison completed."
        ),
    )
