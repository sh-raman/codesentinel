# ruff: noqa: E501
"""Versioned JSON and standalone HTML research report generators."""

from __future__ import annotations

import html
from pathlib import Path

from codesentinel.benchmark.metrics import ResultASummary, ResultBSummary
from codesentinel.benchmark.runner import BenchmarkExperimentReport


def _esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def _render_result_a_table(summary: ResultASummary) -> str:
    return f"""
    <table>
      <thead>
        <tr>
          <th>Metric</th>
          <th>Value</th>
          <th>Numerator / Denominator</th>
        </tr>
      </thead>
      <tbody>
        <tr><td>Total Generated Properties</td><td>{summary.total_generated_properties}</td><td>{summary.total_generated_properties}</td></tr>
        <tr><td>Evaluated Properties (Sound + Over + Under)</td><td>{summary.evaluated_properties}</td><td>{summary.evaluated_properties}</td></tr>
        <tr><td>Sound Properties (validated_against_reference)</td><td>{_esc(summary.sound_rate.display)}</td><td>{summary.sound_rate.numerator} / {summary.sound_rate.denominator}</td></tr>
        <tr><td>Potentially Over-Constrained Properties</td><td>{_esc(summary.over_constrained_rate.display)}</td><td>{summary.over_constrained_rate.numerator} / {summary.over_constrained_rate.denominator}</td></tr>
        <tr><td>Potentially Under-Constrained Properties</td><td>{_esc(summary.under_constrained_rate.display)}</td><td>{summary.under_constrained_rate.numerator} / {summary.under_constrained_rate.denominator}</td></tr>
        <tr><td>Evaluation Coverage</td><td>{_esc(summary.evaluation_coverage.display)}</td><td>{summary.evaluation_coverage.numerator} / {summary.evaluation_coverage.denominator}</td></tr>
        <tr><td>Structurally Rejected (excluded from evaluated denominator)</td><td>{summary.structurally_rejected_count}</td><td>{summary.structurally_rejected_count} / {summary.total_generated_properties}</td></tr>
        <tr><td>Unsupported (excluded from evaluated denominator)</td><td>{summary.unsupported_count}</td><td>{summary.unsupported_count} / {summary.total_generated_properties}</td></tr>
        <tr><td>Inconclusive (excluded from evaluated denominator)</td><td>{summary.inconclusive_count}</td><td>{summary.inconclusive_count} / {summary.total_generated_properties}</td></tr>
        <tr><td>Not Evaluated (excluded from evaluated denominator)</td><td>{summary.not_evaluated_count}</td><td>{summary.not_evaluated_count} / {summary.total_generated_properties}</td></tr>
      </tbody>
    </table>
    """


def _render_result_b_table(summary: ResultBSummary) -> str:
    if not summary.available:
        return (
            f"<p class='note'><strong>Result B ({_esc(summary.scope)}): N/A</strong> — "
            f"{_esc(summary.unavailable_reason or 'No external candidate samples supplied.')}</p>"
        )
    return f"""
    <table>
      <thead>
        <tr>
          <th>Metric</th>
          <th>Value</th>
          <th>Numerator / Denominator</th>
        </tr>
      </thead>
      <tbody>
        <tr><td>Total Candidate Submissions</td><td>{summary.total_candidate_submissions}</td><td>{summary.total_candidate_submissions}</td></tr>
        <tr><td>Deduplicated Candidates ({_esc(summary.deduplication_key)})</td><td>{summary.deduplicated_candidates}</td><td>{summary.deduplicated_candidates}</td></tr>
        <tr><td>Inconclusive Candidates (reported separately)</td><td>{summary.inconclusive_candidates}</td><td>{summary.inconclusive_candidates}</td></tr>
        <tr><td>Detected by Original Benchmark Tests (base)</td><td>{summary.detected_by_original_tests_count}</td><td>{summary.detected_by_original_tests_count}</td></tr>
        <tr><td>Detected by EvalPlus (base + plus)</td><td>{summary.detected_by_evalplus_count}</td><td>{summary.detected_by_evalplus_count}</td></tr>
        <tr><td>Detected by Validated CodeSentinel Properties</td><td>{summary.detected_by_codesentinel_count}</td><td>{summary.detected_by_codesentinel_count}</td></tr>
        <tr><td>Detected by Both EvalPlus and CodeSentinel</td><td>{summary.detected_by_both_count}</td><td>{summary.detected_by_both_count}</td></tr>
        <tr><td><strong>Marginal Defects Detected Only by CodeSentinel</strong></td><td><strong>{summary.marginal_defects_only_codesentinel_count}</strong></td><td>{summary.marginal_defects_only_codesentinel_count}</td></tr>
        <tr><td>Detected Only by EvalPlus</td><td>{summary.detected_only_by_evalplus_count}</td><td>{summary.detected_only_by_evalplus_count}</td></tr>
        <tr><td>Missed by Both</td><td>{summary.missed_by_both_count}</td><td>{summary.missed_by_both_count}</td></tr>
        <tr><td>False Discovery Proportion (FP / (TP + FP))</td><td>{_esc(summary.false_discovery_proportion.display)}</td><td>{summary.false_discovery_proportion.numerator} / {summary.false_discovery_proportion.denominator}</td></tr>
        <tr><td>Conventional False-Positive Rate (FP / (FP + TN))</td><td>{_esc(summary.false_positive_rate.display)}</td><td>{summary.false_positive_rate.numerator} / {summary.false_positive_rate.denominator}</td></tr>
      </tbody>
    </table>
    """


def render_html_report(report: BenchmarkExperimentReport) -> str:
    """Render a standalone, traceable HTML research report."""
    dataset_rows = "".join(
        f"<tr><td>{_esc(meta.display_name)}</td><td>{_esc(meta.version)}</td>"
        f"<td>{_esc(meta.license_name)}</td><td><code>{_esc(meta.sha256[:16])}...</code></td>"
        f"<td>{meta.valid_records} / {meta.total_records} (malformed: {meta.malformed_records})</td>"
        f"<td>{_esc(meta.attribution)}</td></tr>"
        for meta in report.datasets.values()
    )

    he_a = report.result_a_by_dataset.get("humaneval-plus")
    mb_a = report.result_a_by_dataset.get("mbpp-plus")
    he_b = report.result_b_by_dataset.get("humaneval-plus")
    mb_b = report.result_b_by_dataset.get("mbpp-plus")

    marginal_rows = []
    prop_rows = []
    for prob in report.problem_results:
        for pr in prob.property_records:
            prop_rows.append(
                f"<tr><td>{_esc(pr.dataset)}</td><td>{_esc(pr.problem_id)}</td>"
                f"<td>{_esc(pr.function_name)}</td><td><code>{_esc(pr.formal_expression)}</code></td>"
                f"<td>{_esc(pr.soundness_bucket)}</td>"
                f"<td>{_esc(pr.reference_false_positive_rate.display)}</td>"
                f"<td>{_esc(pr.mutation_kill_rate.display)} "
                f"(equiv: {pr.mutants_equivalent_suspected}, excl: {pr.mutants_inconclusive_or_unsupported})</td></tr>"
            )
        for cand in prob.candidate_records:
            for ev in cand.property_evidences:
                if ev.classification == "detected_only_by_codesentinel":
                    marginal_rows.append(
                        f"<tr><td>{_esc(ev.dataset)}</td><td>{_esc(ev.problem_id)}</td>"
                        f"<td><code>{_esc(ev.candidate_source_hash[:12])}</code></td>"
                        f"<td><code>{_esc(ev.property_id[:12])}</code></td>"
                        f"<td><code>{_esc(ev.counterexample_input)}</code></td>"
                        f"<td><code>{_esc(ev.reference_result)}</code></td>"
                        f"<td><code>{_esc(ev.candidate_result)}</code></td>"
                        f"<td>{_esc(ev.evidence_provenance)}</td></tr>"
                    )

    inconc_rows = "".join(
        f"<tr><td>{_esc(item.get('dataset'))}</td><td>{_esc(item.get('task_id'))}</td>"
        f"<td>{_esc(item.get('status'))}</td><td>{_esc('; '.join(item.get('reasons') or []))}</td></tr>"
        for item in report.unsupported_or_inconclusive_cases
    )
    limitations_items = "".join(f"<li>{_esc(item)}</li>" for item in report.scientific_limitations)
    partial_banner = (
        f"<div class='banner'><strong>Partial / Bounded Run:</strong> {_esc(report.incomplete_reason)}</div>"
        if report.is_partial and report.incomplete_reason
        else ""
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>CodeSentinel AI Benchmark Report — {_esc(report.experiment_id)}</title>
  <style>
    body {{ font-family: system-ui, -apple-system, sans-serif; margin: 2rem auto; max-width: 1120px; color: #111827; line-height: 1.5; padding: 0 1rem; }}
    h1, h2, h3 {{ color: #0f172a; }}
    table {{ width: 100%; border-collapse: collapse; margin: 1rem 0 2rem; font-size: 0.92rem; }}
    th, td {{ border: 1px solid #cbd5e1; padding: 0.5rem 0.65rem; text-align: left; vertical-align: top; }}
    th {{ background: #f1f5f9; }}
    code, pre {{ background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 4px; padding: 0.15rem 0.35rem; font-size: 0.85rem; }}
    pre {{ padding: 0.75rem 1rem; overflow-x: auto; }}
    .banner {{ background: #fef3c7; border: 1px solid #f59e0b; padding: 0.75rem 1rem; border-radius: 6px; margin-bottom: 1.5rem; }}
    .note {{ background: #f8fafc; border-left: 4px solid #64748b; padding: 0.6rem 0.9rem; }}
  </style>
</head>
<body>
  <h1>CodeSentinel AI — Benchmark Evaluation Report</h1>
  {partial_banner}

  <h2>1. Project &amp; Experiment Information</h2>
  <ul>
    <li><strong>Experiment ID:</strong> <code>{_esc(report.experiment_id)}</code></li>
    <li><strong>Report Schema Version:</strong> {_esc(report.schema_version)}</li>
    <li><strong>Started / Completed:</strong> {_esc(report.started_at)} / {_esc(report.completed_at)}</li>
    <li><strong>Problems Requested / Completed / Errored:</strong> {report.problems_requested} / {report.problems_completed} / {report.problems_errored}</li>
    <li><strong>LLM Provider / Model / Prompt Version:</strong> {_esc(report.config.llm_provider)} / {_esc(report.config.llm_model)} / {_esc(report.config.prompt_version)}</li>
    <li><strong>Worker Image:</strong> <code>{_esc(report.config.worker_image)}</code></li>
  </ul>

  <h2>2. Dataset Information</h2>
  <table>
    <thead><tr><th>Dataset</th><th>Version</th><th>License</th><th>SHA-256</th><th>Valid / Total</th><th>Attribution</th></tr></thead>
    <tbody>{dataset_rows}</tbody>
  </table>

  <h2>3. Experimental Methodology</h2>
  <p><strong>Result A:</strong> Primary soundness proportions use denominator <code>evaluated_properties = sound + over_constrained + under_constrained</code>. Structurally rejected, unsupported, inconclusive, and not-evaluated properties are reported separately alongside evaluation coverage (<code>evaluated / total_generated</code>).</p>
  <p><strong>Result B:</strong> Candidate evaluations compare original benchmark tests (<code>base</code>), EvalPlus expanded suites (<code>base + plus</code>), and validated CodeSentinel semantic properties inside the isolated Docker worker. Marginal defects require a validated property failure, reproducible counterexample, reference disagreement, and non-detection by EvalPlus. Candidate deduplication key: <code>(dataset, problem_id, candidate_source_hash)</code>.</p>

  <h2>4. Result A (Combined)</h2>
  {_render_result_a_table(report.result_a_combined)}

  <h2>5. Result B (Combined)</h2>
  {_render_result_b_table(report.result_b_combined)}

  <h2>6. HumanEval+ Breakdown</h2>
  {_render_result_a_table(he_a) if he_a else "<p class='note'>HumanEval+ was not included in this run.</p>"}
  {_render_result_b_table(he_b) if he_b else ""}

  <h2>7. MBPP+ Breakdown</h2>
  {_render_result_a_table(mb_a) if mb_a else "<p class='note'>MBPP+ was not included in this run.</p>"}
  {_render_result_b_table(mb_b) if mb_b else ""}

  <h2>8. EvalPlus Comparison Summary</h2>
  {_render_result_b_table(report.result_b_combined)}

  <h2>9. Marginal Defect Examples (Detected Only by CodeSentinel)</h2>
  {"<table><thead><tr><th>Dataset</th><th>Problem</th><th>Candidate Hash</th><th>Property</th><th>Counterexample</th><th>Reference</th><th>Candidate</th><th>Provenance</th></tr></thead><tbody>" + "".join(marginal_rows) + "</tbody></table>" if marginal_rows else "<p class='note'>No marginal defects detected in this run.</p>"}

  <h2>10. Property Soundness Evidence</h2>
  <table>
    <thead><tr><th>Dataset</th><th>Problem</th><th>Function</th><th>Formal Property</th><th>Bucket</th><th>Reference FPR</th><th>Mutation-Kill Rate</th></tr></thead>
    <tbody>{"".join(prop_rows) if prop_rows else "<tr><td colspan='7'>No properties generated.</td></tr>"}</tbody>
  </table>

  <h2>11. Unsupported and Inconclusive Cases</h2>
  {"<table><thead><tr><th>Dataset</th><th>Problem</th><th>Status</th><th>Reasons</th></tr></thead><tbody>" + inconc_rows + "</tbody></table>" if inconc_rows else "<p class='note'>No unsupported or inconclusive problem-level cases recorded.</p>"}

  <h2>12. Limitations and Threats to Validity</h2>
  <ul>{limitations_items}</ul>

  <h2>13. Reproduction Instructions</h2>
  <pre>codesentinel benchmark --replay {_esc(Path(report.config.output_dir) / "experiment_config.json")}</pre>
</body>
</html>
"""


def write_benchmark_reports(
    report: BenchmarkExperimentReport,
    output_dir: Path,
) -> tuple[Path, Path]:
    """Write versioned JSON and standalone HTML benchmark reports to `output_dir`."""
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "benchmark_report.json"
    html_path = output_dir / "benchmark_report.html"
    json_path.write_text(report.model_dump_json(indent=2), encoding="utf-8")
    html_path.write_text(render_html_report(report), encoding="utf-8")
    return json_path, html_path
