# CodeSentinel AI — Benchmark Methodology (Phase 9C)

This document records the exact mathematical definitions, dataset provenance, and reproducibility guarantees implemented for `codesentinel benchmark` in accordance with `documents/Major_Project_Synopsis_v2.pdf`.

## 1. Datasets & Provenance
- **HumanEval+** (`v0.1.10`, Apache-2.0): `evalplus/humanevalplus_release` (`HumanEvalPlus.jsonl.gz`)
- **MBPP+** (`v0.2.0`, Apache-2.0): `evalplus/mbppplus_release` (`MbppPlus.jsonl.gz`)
- Records are schema-validated, SHA-256 checksummed, and never modified or executed on the host.

## 2. Result A — Property Soundness Characterisation
- **Evaluated denominator**:
  `evaluated_properties = sound + over_constrained + under_constrained`
- **Classifications** (first-attempt generated properties, no silent regeneration):
  - `sound` (`validated_against_reference`): Clean reference execution passes AND `>= 1` non-equivalent reference mutant is killed.
  - `over_constrained` (`potentially_over_constrained`): Reference implementation fails on valid inputs (`ref_tests_executed >= 1`).
  - `under_constrained` (`potentially_under_constrained`): Reference passes, `evaluated_non_equivalent_mutants >= 1`, and `killed_non_equivalent_mutants == 0`.
- **Full accounting** (never dropped): `total_generated_properties`, `structurally_rejected`, `unsupported`, `inconclusive`, `not_evaluated`, and `evaluation_coverage = evaluated_properties / total_generated_properties`.
- **Per-property reference FPR**: `reference_examples_failed / reference_examples_executed` (only for completed reference runs; otherwise `N/A`).
- **Per-property mutation-kill rate**: `killed_non_equivalent_mutants / evaluated_non_equivalent_mutants` (excludes `equivalent_suspected`, `invalid`, `unsupported`, `inconclusive`).

## 3. Result B — Marginal Defect Detection vs. EvalPlus
- Requires external candidate implementations (`--samples <samples.jsonl>`). When omitted, Result B is reported as `N/A`.
- Candidate code runs inside the isolated Docker worker (`--network=none`, non-root, read-only rootfs) against:
  1. Original benchmark tests (`base_input`).
  2. EvalPlus expanded tests (`base_input + plus_input`).
  3. Validated (`sound`) CodeSentinel properties.
- **Marginal defect criteria**:
  1. A validated CodeSentinel property fails on the candidate.
  2. A reproducible counterexample is captured.
  3. Candidate and reference implementation disagree on that counterexample input (verified in Docker).
  4. EvalPlus (`base + plus`) did not detect the defect.
- **Deduplication**: Keyed by `(dataset, problem_id, candidate_source_hash)` so each faulty candidate contributes at most once to the primary candidate-level count while all property/counterexample evidence is preserved.
- **False-positive metrics**:
  - `False Discovery Proportion (FDP) = FP / (TP + FP)`
  - `False-Positive Rate (FPR) = FP / (FP + TN)` where `TN` are candidates passing EvalPlus with no false-positive property failures (`N/A` if `FP + TN == 0`).

## 4. Reproducibility Guarantees
1. **Metric aggregation**: Deterministic given saved per-problem records.
2. **Saved-property execution**: Reproducible within sandbox timeout/resource limits.
3. **LLM property generation**: Nondeterministic across runs; `experiment_config.json` preserves provider, model, prompt version, and settings for repeatable runs without persisting API keys.
