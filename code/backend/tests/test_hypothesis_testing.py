"""Unit tests for Hypothesis strategies, safe property compiler, harness, and Docker args."""

from __future__ import annotations

from codesentinel.execution.resource_limits import WorkerResourceLimits
from codesentinel.execution.worker_client import DockerWorkerClient
from codesentinel.testing.hypothesis.property_compiler import compile_formal_property
from codesentinel.testing.hypothesis.strategies import build_strategies_for_function
from codesentinel.testing.hypothesis.test_builder import build_hypothesis_harness
from codesentinel.testing.mutation.executor import generate_mutated_sources


def test_strategy_builder_maps_supported_and_flags_unsupported_types() -> None:
    params = [
        {"name": "a", "kind": "positional_or_keyword", "annotation": "int"},
        {"name": "b", "kind": "positional_or_keyword", "annotation": "list[str]"},
        {"name": "c", "kind": "positional_or_keyword", "annotation": "dict[str, int]"},
        {"name": "d", "kind": "positional_or_keyword", "annotation": "Optional[bool]"},
        {"name": "e", "kind": "positional_or_keyword", "annotation": "int | float"},
        {"name": "u", "kind": "positional_or_keyword", "annotation": None},
    ]
    specs, ok, limitations = build_strategies_for_function(params)
    assert ok is True
    assert limitations == []
    assert "st.integers" in (specs[0].strategy_expr or "")
    assert "st.lists(st.text" in (specs[1].strategy_expr or "")
    assert "st.dictionaries" in (specs[2].strategy_expr or "")
    assert "st.one_of(st.none(), st.booleans())" in (specs[3].strategy_expr or "")
    assert "st.one_of(st.integers" in (specs[4].strategy_expr or "")
    assert specs[5].method == "unannotated_primitive_fallback"

    bad_params = [{"name": "args", "kind": "var_positional", "annotation": None}]
    _, bad_ok, bad_lim = build_strategies_for_function(bad_params)
    assert bad_ok is False
    assert len(bad_lim) == 1


def test_property_compiler_whitelist_and_rejection_of_unsafe_expressions() -> None:
    ok = compile_formal_property(
        "res >= a and len(items) >= 0",
        parameter_names=["a", "items"],
        function_name="fn",
    )
    assert ok.compilable is True
    assert ok.assertion_expr is not None
    assert "_result" in ok.assertion_expr

    for unsafe in (
        None,
        "",
        "__import__('os').system('id')",
        "res.__class__.__mro__",
        "unknown_var == 1",
        "open('/etc/passwd')",
        "lambda x: x",
    ):
        res = compile_formal_property(
            unsafe,
            parameter_names=["a"],
            function_name="fn",
        )
        assert res.compilable is False


def test_harness_generation_and_mutation_generation() -> None:
    specs, ok, _ = build_strategies_for_function(
        [{"name": "x", "kind": "positional_or_keyword", "annotation": "int"}]
    )
    assert ok
    harness = build_hypothesis_harness(
        function_name="inc",
        is_async=False,
        strategies=specs,
        assertion_expr="_result == x + 1",
        expected_behavior="Returns x + 1",
        max_examples=20,
        deadline_ms=500,
    )
    assert "def run_harness():" in harness
    assert "max_examples=20" in harness

    src = "def inc(x: int) -> int:\n    if x > 0:\n        return x + 1\n    return 0\n"
    mutants = generate_mutated_sources(src, "inc", max_mutations=4)
    assert len(mutants) >= 2
    assert "x > 0" in src  # Original untouched


def test_docker_worker_client_security_flags() -> None:
    client = DockerWorkerClient()
    args = client.build_docker_args("cs_test", WorkerResourceLimits())
    joined = " ".join(args)
    assert "--network=none" in joined
    assert "--read-only" in joined
    assert "--cap-drop=ALL" in joined
    assert "--security-opt=no-new-privileges:true" in joined
    assert "--user=10001:10001" in joined
    assert "--pids-limit=32" in joined
    assert "docker.sock" not in joined
    assert "-v" not in args


def test_property_compiler_generator_expressions_and_scope() -> None:
    """Supported generator expressions compile while comprehension targets stay scoped."""
    for expr in (
        "all(result >= x for x in numbers)",
        "any(x > 0 for x in numbers)",
        "sum(x for x in numbers) >= 0",
    ):
        compiled = compile_formal_property(
            expr,
            parameter_names=["numbers"],
            function_name="find_maximum",
        )
        assert compiled.compilable is True, f"Expected {expr} to compile: {compiled.reason}"
        assert compiled.assertion_expr is not None

    out_of_scope = compile_formal_property(
        "sum(x for x in numbers) + x > 0",
        parameter_names=["numbers"],
        function_name="find_maximum",
    )
    assert out_of_scope.compilable is False
    assert out_of_scope.reason is not None and "x" in out_of_scope.reason

    undefined_inside = compile_formal_property(
        "all(result >= y for x in numbers)",
        parameter_names=["numbers"],
        function_name="find_maximum",
    )
    assert undefined_inside.compilable is False
    assert undefined_inside.reason is not None and "y" in undefined_inside.reason


def test_property_compiler_security_restrictions() -> None:
    """AST whitelist rejects lambdas, imports, arbitrary calls, dunders, and complexity bombs."""
    disallowed_cases = [
        "(lambda x: x > 0)(result)",
        "__import__('os').system('id')",
        "eval('1 + 1') == 2",
        "numbers.__class__.__name__ == 'list'",
        " + ".join(["1"] * 120),
        "[" * 14 + "1" + "]" * 14,
        "[x for row in numbers for x in row]",
    ]
    for expr in disallowed_cases:
        res = compile_formal_property(
            expr,
            parameter_names=["numbers"],
            function_name="find_maximum",
        )
        assert res.compilable is False, f"Unsafe expression unexpectedly compiled: {expr}"
        assert res.reason is not None
