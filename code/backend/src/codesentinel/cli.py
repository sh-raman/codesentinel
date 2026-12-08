"""Standalone CLI deliverable for CodeSentinel AI benchmark evaluation."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from pydantic import ValidationError

from codesentinel.benchmark.datasets import BenchmarkDatasetError
from codesentinel.benchmark.report import write_benchmark_reports
from codesentinel.benchmark.runner import (
    BenchmarkExperimentConfig,
    BenchmarkExperimentReport,
    BenchmarkRunner,
)


def _positive_int(raw: str) -> int:
    val = int(raw)
    if val < 1:
        raise argparse.ArgumentTypeError(f"Expected positive integer >= 1, got {raw!r}.")
    return val


def build_parser() -> argparse.ArgumentParser:
    """Construct the CodeSentinel CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="codesentinel",
        description="CodeSentinel AI — Autonomous AI Red-Team & Benchmark Evaluation CLI",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    bench = subparsers.add_parser(
        "benchmark",
        help="Run or replay HumanEval+ / MBPP+ benchmark evaluations.",
    )
    bench.add_argument(
        "--dataset",
        choices=["humaneval-plus", "mbpp-plus", "all"],
        default="all",
        help="Benchmark dataset to evaluate (default: all).",
    )
    bench.add_argument(
        "--limit",
        type=_positive_int,
        default=None,
        help="Maximum number of benchmark problems to evaluate in this run.",
    )
    bench.add_argument(
        "--problem-id",
        default=None,
        help="Evaluate a single benchmark problem by task_id (e.g. HumanEval/0).",
    )
    bench.add_argument(
        "--samples",
        default=None,
        help="Optional EvalPlus-format samples.jsonl file for Result B candidate evaluation.",
    )
    bench.add_argument(
        "--output",
        default="./benchmark-results",
        help="Output directory for JSON/HTML reports, config, and checkpoints.",
    )
    bench.add_argument(
        "--humaneval-path",
        default=None,
        help="Optional local path to HumanEvalPlus .jsonl or .jsonl.gz.",
    )
    bench.add_argument(
        "--mbpp-path",
        default=None,
        help="Optional local path to MbppPlus .jsonl or .jsonl.gz.",
    )
    bench.add_argument(
        "--cache-dir",
        default="data/benchmarks",
        help="Local cache directory for downloaded official datasets.",
    )
    bench.add_argument(
        "--no-download",
        action="store_true",
        help="Disable automatic download of missing datasets.",
    )
    bench.add_argument(
        "--max-examples",
        type=_positive_int,
        default=None,
        help="Override Hypothesis max_examples per property (1..200).",
    )
    bench.add_argument(
        "--deadline-ms",
        type=_positive_int,
        default=None,
        help="Override Hypothesis deadline in milliseconds (50..5000).",
    )
    bench.add_argument(
        "--max-execution-seconds",
        type=_positive_int,
        default=None,
        help="Override per-execution Docker timeout in seconds (1..60).",
    )
    bench.add_argument(
        "--no-mutations",
        action="store_true",
        help="Disable reference-mutant execution (Result A strength check will be not_evaluated).",
    )
    bench.add_argument(
        "--no-resume",
        action="store_true",
        help="Ignore any existing checkpoint.json in the output directory.",
    )
    bench.add_argument(
        "--replay",
        default=None,
        help="Path to a saved experiment_config.json to replay an experiment.",
    )
    return parser


def _config_from_args(args: argparse.Namespace) -> BenchmarkExperimentConfig:
    if args.replay:
        replay_path = Path(args.replay)
        if not replay_path.exists():
            raise BenchmarkDatasetError(f"Replay config file not found: '{replay_path}'")
        try:
            raw = json.loads(replay_path.read_text(encoding="utf-8"))
            base = BenchmarkExperimentConfig.model_validate(raw)
        except (json.JSONDecodeError, ValidationError) as exc:
            raise BenchmarkDatasetError(f"Invalid replay config '{replay_path}': {exc}") from exc
        if args.output != "./benchmark-results":
            base.output_dir = args.output
        if args.no_resume:
            base.resume = False
        return base

    kwargs: dict[str, object] = {
        "dataset": args.dataset,
        "limit": args.limit,
        "problem_id": args.problem_id,
        "output_dir": args.output,
        "humaneval_path": args.humaneval_path,
        "mbpp_path": args.mbpp_path,
        "samples_path": args.samples,
        "cache_dir": args.cache_dir,
        "allow_download": not args.no_download,
        "run_mutations": not args.no_mutations,
        "resume": not args.no_resume,
    }
    if args.max_examples is not None:
        kwargs["max_examples"] = args.max_examples
    if args.deadline_ms is not None:
        kwargs["deadline_ms"] = args.deadline_ms
    if args.max_execution_seconds is not None:
        kwargs["max_execution_seconds"] = args.max_execution_seconds
    return BenchmarkExperimentConfig.model_validate(kwargs)


async def _execute_benchmark(
    config: BenchmarkExperimentConfig,
    *,
    runner: BenchmarkRunner | None = None,
) -> tuple[BenchmarkExperimentReport, Path, Path]:
    active_runner = runner or BenchmarkRunner(
        progress_callback=lambda msg: print(msg, file=sys.stderr)
    )
    report = await active_runner.run(config)
    json_path, html_path = write_benchmark_reports(report, Path(config.output_dir))
    return report, json_path, html_path


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint for `codesentinel`."""
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    if args.command == "benchmark":
        try:
            config = _config_from_args(args)
            report, json_path, html_path = asyncio.run(_execute_benchmark(config))
        except (BenchmarkDatasetError, ValidationError, ValueError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2

        print(f"Experiment ID : {report.experiment_id}")
        print(
            f"Problems      : {report.problems_completed}/{report.problems_requested} completed "
            f"(errors: {report.problems_errored})"
        )
        print(f"Result A      : sound={report.result_a_combined.sound_rate.display}")
        if report.result_b_combined.available:
            marginal = report.result_b_combined.marginal_defects_only_codesentinel_count
            print(f"Result B      : marginal={marginal}")
        else:
            print(f"Result B      : N/A ({report.result_b_combined.unavailable_reason})")
        print(f"JSON Report   : {json_path}")
        print(f"HTML Report   : {html_path}")
        return 0

    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
