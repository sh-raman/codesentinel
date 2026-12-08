"""Phase 9C permanent tests: CLI, datasets, Result A/B metrics, Docker EvalPlus, and reports."""

from __future__ import annotations

import gzip
import json
from pathlib import Path

import pytest
from mock_llm_provider import MockLLMProvider

from codesentinel.benchmark.datasets import (
    BenchmarkDatasetError,
    BenchmarkProblem,
    load_benchmark_dataset,
    load_candidate_samples,
)
from codesentinel.benchmark.evalplus_runner import (
    run_evalplus_baseline,
    verify_counterexample_against_reference,
)
from codesentinel.benchmark.metrics import (
    CandidateEvaluationRecord,
    MarginalDefectEvidence,
    PropertySoundnessRecord,
    RatioMetric,
    compute_result_a,
    compute_result_b,
)
from codesentinel.benchmark.report import write_benchmark_reports
from codesentinel.benchmark.runner import BenchmarkExperimentConfig, BenchmarkRunner
from codesentinel.cli import _config_from_args, build_parser, main
from codesentinel.execution.worker_client import DockerWorkerClient


def _write_jsonl_gz(path: Path, records: list[dict[str, object]]) -> None:
    with gzip.open(path, "wt", encoding="utf-8") as fh:
        for rec in records:
            fh.write(json.dumps(rec) + "\n")


def test_cli_help_validation_and_replay_errors(tmp_path: Path) -> None:
    """CLI parser validates arguments and rejects missing replay files cleanly."""
    parser = build_parser()
    args = parser.parse_args(
        ["benchmark", "--dataset", "humaneval-plus", "--limit", "5", "--output", str(tmp_path)]
    )
    cfg = _config_from_args(args)
    assert cfg.dataset == "humaneval-plus"
    assert cfg.limit == 5

    with pytest.raises(SystemExit):
        parser.parse_args(["benchmark", "--limit", "0"])

    rc = main(["benchmark", "--replay", str(tmp_path / "missing.json")])
    assert rc == 2


def test_dataset_loaders_checksums_and_malformed_handling(tmp_path: Path) -> None:
    """HumanEval+ and MBPP+ loaders preserve checksums, provenance, and malformed rows."""
    he_path = tmp_path / "humaneval.jsonl.gz"
    _write_jsonl_gz(
        he_path,
        [
            {
                "task_id": "HumanEval/0",
                "entry_point": "abs_val",
                "prompt": "def abs_val(x: int) -> int:\n    '''Return abs.'''\n",
                "canonical_solution": "    return -x if x < 0 else x\n",
                "base_input": [[0], [-3]],
                "plus_input": [[5]],
                "atol": 0.0,
            },
            {"task_id": "HumanEval/bad", "entry_point": "123_invalid", "canonical_solution": "x"},
        ],
    )
    loaded_he = load_benchmark_dataset("humaneval-plus", local_path=he_path, allow_download=False)
    assert loaded_he.metadata.dataset == "humaneval-plus"
    assert loaded_he.metadata.license_name == "Apache-2.0"
    assert len(loaded_he.metadata.sha256) == 64
    assert loaded_he.metadata.valid_records == 1
    assert loaded_he.metadata.malformed_records == 1
    assert loaded_he.problems[0].task_id == "HumanEval/0"

    mbpp_path = tmp_path / "mbpp.jsonl"
    mbpp_path.write_text(
        json.dumps(
            {
                "task_id": "Mbpp/1",
                "entry_point": "double_x",
                "prompt": "Write a function to double x.",
                "canonical_solution": "def double_x(x: int) -> int:\n    return x * 2\n",
                "base_input": [[2]],
                "plus_input": [[0], [-5]],
            }
        )
        + "\n",
        encoding="utf-8",
    )
    loaded_mbpp = load_benchmark_dataset("mbpp-plus", local_path=mbpp_path, allow_download=False)
    assert loaded_mbpp.metadata.valid_records == 1
    assert "def double_x" in loaded_mbpp.problems[0].reference_source

    samples_path = tmp_path / "samples.jsonl"
    samples_path.write_text(
        json.dumps({"task_id": "HumanEval/0", "completion": "    return x\n"}) + "\n",
        encoding="utf-8",
    )
    samples = load_candidate_samples(
        samples_path, problems_by_id={"HumanEval/0": loaded_he.problems[0]}
    )
    assert len(samples) == 1
    assert len(samples[0].source_hash) == 64

    with pytest.raises(BenchmarkDatasetError):
        load_benchmark_dataset(
            "humaneval-plus", local_path=tmp_path / "nonexistent.jsonl", allow_download=False
        )


def test_result_a_and_result_b_formulas_and_deduplication() -> None:
    """Result A and B match approved synopsis formulas, N/A rules, and candidate dedup."""
    empty_a = compute_result_a("humaneval-plus", [])
    assert empty_a.evaluated_properties == 0
    assert empty_a.sound_rate.percentage is None
    assert empty_a.sound_rate.display.startswith("N/A")

    props = [
        PropertySoundnessRecord(
            dataset="humaneval-plus",
            problem_id="HumanEval/0",
            property_id="p1",
            function_name="f",
            formal_expression="res >= 0",
            validation_status="structurally_valid",
            property_soundness="validated_against_reference",
            soundness_bucket="sound",
            reference_examples_executed=20,
            reference_examples_failed=0,
            reference_false_positive_rate=RatioMetric.from_counts(0, 20),
            mutants_generated=3,
            mutants_evaluated=2,
            mutants_killed=2,
            mutants_survived=0,
            mutants_equivalent_suspected=1,
            mutants_inconclusive_or_unsupported=0,
            mutation_kill_rate=RatioMetric.from_counts(2, 2),
        ),
        PropertySoundnessRecord(
            dataset="humaneval-plus",
            problem_id="HumanEval/0",
            property_id="p2",
            function_name="f",
            formal_expression="res > 0",
            validation_status="structurally_valid",
            property_soundness="potentially_over_constrained",
            soundness_bucket="over_constrained",
            reference_examples_executed=20,
            reference_examples_failed=1,
            reference_false_positive_rate=RatioMetric.from_counts(1, 20),
            mutation_kill_rate=RatioMetric.from_counts(0, 0),
        ),
        PropertySoundnessRecord(
            dataset="humaneval-plus",
            problem_id="HumanEval/0",
            property_id="p3",
            function_name="f",
            formal_expression="res is not None",
            validation_status="structurally_valid",
            property_soundness="potentially_under_constrained",
            soundness_bucket="under_constrained",
            reference_examples_executed=20,
            reference_examples_failed=0,
            reference_false_positive_rate=RatioMetric.from_counts(0, 20),
            mutants_generated=2,
            mutants_evaluated=2,
            mutants_killed=0,
            mutants_survived=2,
            mutation_kill_rate=RatioMetric.from_counts(0, 2),
        ),
        PropertySoundnessRecord(
            dataset="humaneval-plus",
            problem_id="HumanEval/0",
            property_id="p4",
            function_name="f",
            formal_expression="bad",
            validation_status="rejected",
            property_soundness="not_evaluated",
            soundness_bucket="structurally_rejected",
            reference_false_positive_rate=RatioMetric.from_counts(0, 0),
            mutation_kill_rate=RatioMetric.from_counts(0, 0),
        ),
        PropertySoundnessRecord(
            dataset="humaneval-plus",
            problem_id="HumanEval/0",
            property_id="p5",
            function_name="f",
            formal_expression="timeout",
            validation_status="structurally_valid",
            property_soundness="inconclusive",
            soundness_bucket="inconclusive",
            reference_false_positive_rate=RatioMetric.from_counts(0, 0),
            mutation_kill_rate=RatioMetric.from_counts(0, 0),
        ),
    ]
    res_a = compute_result_a("humaneval-plus", props)
    assert res_a.total_generated_properties == 5
    assert res_a.evaluated_properties == 3
    assert res_a.sound_rate.numerator == 1
    assert res_a.sound_rate.denominator == 3
    assert res_a.evaluation_coverage.numerator == 3
    assert res_a.evaluation_coverage.denominator == 5
    assert res_a.structurally_rejected_count == 1
    assert res_a.inconclusive_count == 1

    na_b = compute_result_b("humaneval-plus", [], samples_supplied=False)
    assert not na_b.available

    # Same candidate hash submitted twice -> deduplicated to 1 marginal defect
    ev = MarginalDefectEvidence(
        dataset="humaneval-plus",
        problem_id="HumanEval/0",
        candidate_id="c1",
        candidate_source_hash="a" * 64,
        property_id="p1",
        counterexample_input={"x": -1},
        reference_result=1,
        candidate_result=-1,
        evalplus_detected=False,
        codesentinel_detected=True,
        classification="detected_only_by_codesentinel",
        evidence_provenance="test",
    )
    cand_recs = [
        CandidateEvaluationRecord(
            dataset="humaneval-plus",
            problem_id="HumanEval/0",
            candidate_id="c1",
            candidate_source_hash="a" * 64,
            detected_by_original_tests=False,
            detected_by_evalplus=False,
            detected_by_codesentinel=True,
            false_positive_by_codesentinel=False,
            classification="detected_only_by_codesentinel",
            property_evidences=[ev],
        ),
        CandidateEvaluationRecord(
            dataset="humaneval-plus",
            problem_id="HumanEval/0",
            candidate_id="c1-dup",
            candidate_source_hash="a" * 64,
            detected_by_original_tests=False,
            detected_by_evalplus=False,
            detected_by_codesentinel=True,
            false_positive_by_codesentinel=False,
            classification="detected_only_by_codesentinel",
            property_evidences=[ev],
        ),
        CandidateEvaluationRecord(
            dataset="humaneval-plus",
            problem_id="HumanEval/0",
            candidate_id="c2-clean",
            candidate_source_hash="b" * 64,
            detected_by_original_tests=False,
            detected_by_evalplus=False,
            detected_by_codesentinel=False,
            false_positive_by_codesentinel=False,
            classification="missed_by_both",
        ),
    ]
    res_b = compute_result_b("humaneval-plus", cand_recs, samples_supplied=True)
    assert res_b.total_candidate_submissions == 3
    assert res_b.deduplicated_candidates == 2
    assert res_b.marginal_defects_only_codesentinel_count == 1
    assert res_b.true_negative_candidates == 1
    assert res_b.false_discovery_proportion.numerator == 0
    assert res_b.false_discovery_proportion.denominator == 1
    assert res_b.false_positive_rate.numerator == 0
    assert res_b.false_positive_rate.denominator == 1


@pytest.mark.asyncio
async def test_live_docker_evalplus_runner_and_benchmark_pipeline(tmp_path: Path) -> None:
    """Runs isolated EvalPlus baseline + full BenchmarkRunner with live Docker worker."""
    he_path = tmp_path / "he.jsonl"
    he_path.write_text(
        json.dumps(
            {
                "task_id": "HumanEval/0",
                "entry_point": "add_one",
                "prompt": "def add_one(x: int) -> int:\n    '''Return x + 1.'''\n",
                "canonical_solution": "    return x + 1\n",
                "base_input": [[0], [5]],
                "plus_input": [[10]],
                "atol": 0.0,
            }
        )
        + "\n",
        encoding="utf-8",
    )
    # Candidate passes base ([0], [5]) and plus ([10]), but fails on negative inputs (-1)
    samples_path = tmp_path / "samples.jsonl"
    samples_path.write_text(
        json.dumps({"task_id": "HumanEval/0", "completion": "    return x + 1 if x >= 0 else x\n"})
        + "\n",
        encoding="utf-8",
    )

    worker = DockerWorkerClient()
    problem = BenchmarkProblem(
        dataset="humaneval-plus",
        task_id="HumanEval/0",
        entry_point="add_one",
        canonical_solution="    return x + 1\n",
        reference_source="def add_one(x: int) -> int:\n    return x + 1\n",
        base_input=[[0], [5]],
        plus_input=[[10]],
    )
    baseline = await run_evalplus_baseline(
        worker_client=worker,
        problem=problem,
        candidate_source="def add_one(x: int) -> int:\n    return x + 1 if x >= 0 else x\n",
        run_id="test_ep_run",
    )
    assert not baseline.inconclusive
    assert not baseline.detected_by_evalplus

    disagree = await verify_counterexample_against_reference(
        worker_client=worker,
        problem=problem,
        candidate_source="def add_one(x: int) -> int:\n    return x + 1 if x >= 0 else x\n",
        serialized_input={"x": -3},
        run_id="test_ce_run",
    )
    assert disagree.checked and disagree.disagrees

    mock_llm = MockLLMProvider(
        responses=[
            json.dumps(
                {
                    "properties": [
                        {
                            "function_name": "add_one",
                            "category": "invariant",
                            "description": "Output is always exactly one greater than x.",
                            "preconditions": ["isinstance(x, int)"],
                            "expected_behavior": "res == x + 1",
                            "formal_representation": "res == x + 1",
                            "explanation": "Increment invariant.",
                        }
                    ]
                }
            )
        ]
    )
    out_dir = tmp_path / "out"
    config = BenchmarkExperimentConfig(
        dataset="humaneval-plus",
        limit=1,
        output_dir=str(out_dir),
        humaneval_path=str(he_path),
        samples_path=str(samples_path),
        allow_download=False,
        max_examples=20,
        run_mutations=True,
    )
    runner = BenchmarkRunner(llm_provider=mock_llm, worker_client=worker)
    report = await runner.run(config)
    assert report.problems_completed == 1
    assert report.result_a_combined.sound_count == 1
    assert report.result_b_combined.available
    assert report.result_b_combined.marginal_defects_only_codesentinel_count == 1

    json_path, html_path = write_benchmark_reports(report, out_dir)
    assert json_path.exists()
    assert html_path.exists()
    parsed_json = json.loads(json_path.read_text(encoding="utf-8"))
    assert parsed_json["schema_version"] == "1.0.0"
    html_text = html_path.read_text(encoding="utf-8")
    assert "CodeSentinel AI — Benchmark Evaluation Report" in html_text
    assert "HumanEval/0" in html_text
