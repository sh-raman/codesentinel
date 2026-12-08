"""Trusted, bounded Hypothesis test harness generator."""

from __future__ import annotations

from codesentinel.testing.hypothesis.strategies import StrategySpec

HARNESS_VERSION = "1.0.0"


def build_hypothesis_harness(
    *,
    function_name: str,
    is_async: bool,
    strategies: list[StrategySpec],
    assertion_expr: str | None = None,
    expected_behavior: str,
    max_examples: int,
    deadline_ms: int,
    precondition_exprs: list[str] | None = None,
    oracle_source: str | None = None,
    expected_exception: str | None = None,
    exception_condition_expr: str | None = None,
) -> str:
    """Generate a trusted, self-contained Hypothesis test harness script."""
    strategy_args = ", ".join(f"{s.parameter_name}={s.strategy_expr}" for s in strategies)
    param_list = ", ".join(s.parameter_name for s in strategies)
    input_dict = ", ".join(f"{s.parameter_name!r}: {s.parameter_name}" for s in strategies)

    call_expr = (
        f"asyncio.run(subject_mod.{function_name}({param_list}))"
        if is_async
        else f"subject_mod.{function_name}({param_list})"
    )

    oracle_block = ""
    oracle_check_zero = ""
    oracle_check_given = ""
    if oracle_source:
        oracle_block = (
            "_oracle_ns = {}\n"
            f"exec({oracle_source!r}, _oracle_ns)\n"
            f"_oracle_fn = _oracle_ns.get({function_name!r})\n"
        )
        oracle_check_zero = (
            "        if callable(_oracle_fn):\n"
            f"            _oracle_res = _oracle_fn({param_list})\n"
            "            assert _result == _oracle_res, (\n"
            "                f'Oracle mismatch: expected {_oracle_res!r}, got {_result!r}'\n"
            "            )\n"
        )
        oracle_check_given = (
            "            if callable(_oracle_fn):\n"
            f"                _oracle_res = _oracle_fn({param_list})\n"
            "                assert _result == _oracle_res, (\n"
            "                    f'Oracle mismatch: expected {_oracle_res!r}, got {_result!r}'\n"
            "                )\n"
        )

    if not strategies:
        if expected_exception:
            return f'''"""Auto-generated CodeSentinel harness v{HARNESS_VERSION} (zero-arg exc)."""
import asyncio
import subject_mod

def run_harness():
    try:
        _result = {call_expr}
    except {expected_exception}:
        return {{
            "testsExecuted": 1,
            "testsPassed": 1,
            "testsFailed": 0,
            "testsSkipped": 0,
            "testStatus": "passed",
            "failureCategory": None,
            "counterexample": None,
            "reproducibility": {{"harnessVersion": {HARNESS_VERSION!r}, "maxExamples": 1}},
        }}
    except Exception as exc:
        return {{
            "testsExecuted": 1,
            "testsPassed": 0,
            "testsFailed": 1,
            "testsSkipped": 0,
            "testStatus": "failed",
            "failureCategory": "unexpected_exception",
            "counterexample": {{
                "inputs": {{}},
                "observedOutput": None,
                "expectedBehavior": {expected_behavior!r},
                "failureMessage": (
                    f"Expected {expected_exception}, got {{type(exc).__name__}}: {{exc}}"
                ),
            }},
            "reproducibility": {{"harnessVersion": {HARNESS_VERSION!r}, "maxExamples": 1}},
        }}
    return {{
        "testsExecuted": 1,
        "testsPassed": 0,
        "testsFailed": 1,
        "testsSkipped": 0,
        "testStatus": "failed",
        "failureCategory": "missing_expected_exception",
        "counterexample": {{
            "inputs": {{}},
            "observedOutput": locals().get("_result"),
            "expectedBehavior": {expected_behavior!r},
            "failureMessage": (
                f"Expected {expected_exception} to be raised, but returned {{_result!r}}"
            ),
        }},
        "reproducibility": {{"harnessVersion": {HARNESS_VERSION!r}, "maxExamples": 1}},
    }}
'''
        return f'''"""Auto-generated trusted CodeSentinel harness v{HARNESS_VERSION} (zero-arg)."""
import asyncio
import subject_mod

{oracle_block}
def run_harness():
    try:
        _result = {call_expr}
        assert ({assertion_expr}), f"Property assertion failed for output {{_result!r}}"
{oracle_check_zero}        return {{
            "testsExecuted": 1,
            "testsPassed": 1,
            "testsFailed": 0,
            "testsSkipped": 0,
            "testStatus": "passed",
            "failureCategory": None,
            "counterexample": None,
            "reproducibility": {{"harnessVersion": {HARNESS_VERSION!r}, "maxExamples": 1}},
        }}
    except AssertionError as exc:
        return {{
            "testsExecuted": 1,
            "testsPassed": 0,
            "testsFailed": 1,
            "testsSkipped": 0,
            "testStatus": "failed",
            "failureCategory": "property_violation",
            "counterexample": {{
                "inputs": {{}},
                "observedOutput": locals().get("_result"),
                "expectedBehavior": {expected_behavior!r},
                "failureMessage": str(exc) or "AssertionError",
            }},
            "reproducibility": {{"harnessVersion": {HARNESS_VERSION!r}, "maxExamples": 1}},
        }}
'''

    all_preconditions = list(precondition_exprs or [])
    if exception_condition_expr and exception_condition_expr not in all_preconditions:
        all_preconditions.append(exception_condition_expr)
    assume_lines = "".join(f"        assume({cond})\n" for cond in all_preconditions)
    suppress_line = (
        "        suppress_health_check=[HealthCheck.filter_too_much],\n"
        if all_preconditions
        else ""
    )

    if expected_exception:
        test_body = (
            f"        try:\n"
            f"            _result = {call_expr}\n"
            f"        except {expected_exception}:\n"
            f"            stats['passed'] += 1\n"
            f"            return\n"
            f"        except Exception as exc:\n"
            f"            stats['failed'] += 1\n"
            f"            last_failure['inputs'] = _inputs\n"
            f"            last_failure['observedOutput'] = None\n"
            f"            last_failure['failureMessage'] = (\n"
            f"                f'Expected {expected_exception}, '\n"
            f"                f'got {{type(exc).__name__}}: {{exc}}'\n"
            f"            )\n"
            f"            raise AssertionError(last_failure['failureMessage']) from exc\n"
            f"        stats['failed'] += 1\n"
            f"        last_failure['inputs'] = _inputs\n"
            f"        last_failure['observedOutput'] = locals().get('_result')\n"
            f"        last_failure['failureMessage'] = (\n"
            f"            f'Expected {expected_exception} to be raised, '\n"
            f"            f'but returned {{_result!r}}'\n"
            f"        )\n"
            f"        raise AssertionError(last_failure['failureMessage'])\n"
        )
    else:
        test_body = (
            f"        try:\n"
            f"            _result = {call_expr}\n"
            f"            assert ({assertion_expr}), (\n"
            f'                f"Property assertion failed for output {{_result!r}}"\n'
            f"            )\n"
            f"{oracle_check_given}"
            f'            stats["passed"] += 1\n'
            f"        except AssertionError as exc:\n"
            f'            stats["failed"] += 1\n'
            f'            last_failure["inputs"] = _inputs\n'
            f'            last_failure["observedOutput"] = locals().get("_result")\n'
            f'            last_failure["failureMessage"] = str(exc) or "AssertionError"\n'
            f"            raise\n"
            f"        except Exception as exc:\n"
            f'            stats["failed"] += 1\n'
            f'            last_failure["inputs"] = _inputs\n'
            f'            last_failure["observedOutput"] = None\n'
            f'            last_failure["failureMessage"] = f"{{type(exc).__name__}}: {{exc}}"\n'
            f"            raise\n"
        )

    return f'''"""Auto-generated trusted CodeSentinel Hypothesis harness v{HARNESS_VERSION}."""
import asyncio
import inspect
from hypothesis import HealthCheck, Phase, assume, errors as hyp_errors, given, settings
from hypothesis import strategies as st
import subject_mod
from subject_mod import {function_name}

{oracle_block}
def run_harness():
    stats = {{"executed": 0, "passed": 0, "failed": 0}}
    last_failure = {{}}

    @settings(
        max_examples={max_examples},
        deadline={deadline_ms},
        database=None,
        phases=[Phase.explicit, Phase.reuse, Phase.generate, Phase.shrink],
{suppress_line}    )
    @given({strategy_args})
    def _test_prop({param_list}):
{assume_lines}        stats["executed"] += 1
        _inputs = {{{input_dict}}}
{test_body}

    try:
        _test_prop()
        return {{
            "testsExecuted": stats["executed"],
            "testsPassed": stats["passed"],
            "testsFailed": 0,
            "testsSkipped": 0,
            "testStatus": "passed",
            "failureCategory": None,
            "counterexample": None,
            "reproducibility": {{
                "harnessVersion": {HARNESS_VERSION!r},
                "maxExamples": {max_examples},
                "deadlineMs": {deadline_ms},
            }},
        }}
    except (hyp_errors.Unsatisfiable, hyp_errors.FailedHealthCheck):
        return {{
            "testsExecuted": stats["executed"],
            "testsPassed": stats["passed"],
            "testsFailed": 0,
            "testsSkipped": 1,
            "testStatus": "inconclusive",
            "failureCategory": "unsatisfiable_or_filtered_preconditions",
            "counterexample": None,
            "reproducibility": {{
                "harnessVersion": {HARNESS_VERSION!r},
                "maxExamples": {max_examples},
                "deadlineMs": {deadline_ms},
            }},
        }}
    except AssertionError:
        return {{
            "testsExecuted": stats["executed"],
            "testsPassed": stats["passed"],
            "testsFailed": 1,
            "testsSkipped": 0,
            "testStatus": "failed",
            "failureCategory": "property_violation",
            "counterexample": {{
                "inputs": last_failure.get("inputs"),
                "observedOutput": last_failure.get("observedOutput"),
                "expectedBehavior": {expected_behavior!r},
                "failureMessage": last_failure.get("failureMessage", "Property violated"),
            }},
            "reproducibility": {{
                "harnessVersion": {HARNESS_VERSION!r},
                "maxExamples": {max_examples},
                "deadlineMs": {deadline_ms},
            }},
        }}
    except Exception as exc:
        return {{
            "testsExecuted": stats["executed"],
            "testsPassed": stats["passed"],
            "testsFailed": 1,
            "testsSkipped": 0,
            "testStatus": "error",
            "failureCategory": f"runtime_exception:{{type(exc).__name__}}",
            "counterexample": {{
                "inputs": last_failure.get("inputs"),
                "observedOutput": None,
                "expectedBehavior": {expected_behavior!r},
                "failureMessage": f"{{type(exc).__name__}}: {{exc}}",
            }} if last_failure else None,
            "reproducibility": {{
                "harnessVersion": {HARNESS_VERSION!r},
                "maxExamples": {max_examples},
                "deadlineMs": {deadline_ms},
            }},
        }}
'''
