"""Official HumanEval+ and MBPP+ dataset loading, validation, and provenance."""

from __future__ import annotations

import ast
import gzip
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

DatasetName = Literal["humaneval-plus", "mbpp-plus"]


class BenchmarkDatasetError(RuntimeError):
    """Raised when a benchmark dataset or sample file cannot be loaded or validated."""


@dataclass(frozen=True)
class OfficialDatasetSpec:
    """Official release metadata for an EvalPlus benchmark dataset."""

    name: DatasetName
    display_name: str
    version: str
    filename: str
    source_url: str
    license_name: str
    attribution: str


DATASET_SPECS: dict[DatasetName, OfficialDatasetSpec] = {
    "humaneval-plus": OfficialDatasetSpec(
        name="humaneval-plus",
        display_name="HumanEval+",
        version="v0.1.10",
        filename="HumanEvalPlus-v0.1.10.jsonl.gz",
        source_url=(
            "https://github.com/evalplus/humanevalplus_release/"
            "releases/download/v0.1.10/HumanEvalPlus.jsonl.gz"
        ),
        license_name="Apache-2.0",
        attribution="EvalPlus (Liu et al., NeurIPS 2023) — evalplus/humanevalplus_release",
    ),
    "mbpp-plus": OfficialDatasetSpec(
        name="mbpp-plus",
        display_name="MBPP+",
        version="v0.2.0",
        filename="MbppPlus-v0.2.0.jsonl.gz",
        source_url=(
            "https://github.com/evalplus/mbppplus_release/"
            "releases/download/v0.2.0/MbppPlus.jsonl.gz"
        ),
        license_name="Apache-2.0",
        attribution="EvalPlus (Liu et al., NeurIPS 2023) — evalplus/mbppplus_release",
    ),
}


class BenchmarkProblem(BaseModel):
    """Validated benchmark record preserving original EvalPlus fields."""

    model_config = ConfigDict(extra="allow")

    dataset: DatasetName
    task_id: str = Field(min_length=1)
    entry_point: str = Field(min_length=1)
    prompt: str = ""
    canonical_solution: str = Field(min_length=1)
    contract: str = ""
    base_input: list[Any] = Field(default_factory=list)
    plus_input: list[Any] = Field(default_factory=list)
    atol: float = 0.0
    reference_source: str = ""
    reference_source_hash: str = ""


class DatasetMetadata(BaseModel):
    """Reproducibility and provenance metadata for a loaded dataset."""

    dataset: DatasetName
    display_name: str
    version: str
    license_name: str
    attribution: str
    source_url: str
    local_path: str
    sha256: str
    total_records: int
    valid_records: int
    malformed_records: int


class LoadedBenchmarkDataset(BaseModel):
    """Container for validated problems, malformed records, and dataset metadata."""

    metadata: DatasetMetadata
    problems: list[BenchmarkProblem]
    malformed_records: list[dict[str, Any]] = Field(default_factory=list)


class CandidateSample(BaseModel):
    """External candidate solution loaded from an EvalPlus-style samples.jsonl file."""

    task_id: str = Field(min_length=1)
    candidate_id: str = Field(min_length=1)
    source_code: str = Field(min_length=1)
    source_hash: str = Field(min_length=64, max_length=64)
    raw_record_index: int = Field(ge=0)


def sha256_text(text: str) -> str:
    """Compute SHA-256 hex digest for source code."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_file(path: Path) -> str:
    """Compute SHA-256 hex digest for a file on disk."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _defines_function(code: str, entry_point: str) -> bool:
    """Check via AST (never executing code) whether `code` defines `entry_point`."""
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return False
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == entry_point:
            return True
    return False


def assemble_program_source(prompt: str, solution_or_completion: str, entry_point: str) -> str:
    """Assemble a complete Python module from prompt + solution without executing it."""
    if _defines_function(solution_or_completion, entry_point):
        return solution_or_completion.rstrip() + "\n"
    body = solution_or_completion.lstrip("\n")
    combined = f"{prompt.rstrip()}\n{body}"
    if _defines_function(combined, entry_point):
        return combined.rstrip() + "\n"
    # Fallback when prompt ends mid-block and completion is already indented
    raw_combined = f"{prompt}{solution_or_completion}"
    return raw_combined.rstrip() + "\n"


def _read_jsonl_lines(path: Path) -> list[str]:
    if path.suffix == ".gz" or path.name.endswith(".jsonl.gz"):
        with gzip.open(path, "rt", encoding="utf-8") as fh:
            return fh.read().splitlines()
    return path.read_text(encoding="utf-8").splitlines()


def _download_official_dataset(spec: OfficialDatasetSpec, target_path: Path) -> None:
    target_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target_path.with_suffix(target_path.suffix + ".tmp")
    try:
        with httpx.stream("GET", spec.source_url, follow_redirects=True, timeout=60.0) as resp:
            resp.raise_for_status()
            with tmp_path.open("wb") as fh:
                for chunk in resp.iter_bytes(chunk_size=65536):
                    fh.write(chunk)
        tmp_path.replace(target_path)
    except Exception as exc:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise BenchmarkDatasetError(
            f"Failed to download {spec.display_name} ({spec.version}) from {spec.source_url}: "
            f"{type(exc).__name__}: {exc}"
        ) from exc


def load_benchmark_dataset(
    dataset: DatasetName,
    *,
    local_path: Path | None = None,
    cache_dir: Path = Path("data/benchmarks"),
    allow_download: bool = True,
) -> LoadedBenchmarkDataset:
    """Load, checksum, and schema-validate HumanEval+ or MBPP+ without executing code."""
    if dataset not in DATASET_SPECS:
        raise BenchmarkDatasetError(f"Unsupported dataset '{dataset}'.")
    spec = DATASET_SPECS[dataset]

    resolved_path = local_path if local_path is not None else cache_dir / spec.filename
    if not resolved_path.exists():
        if local_path is not None or not allow_download:
            raise BenchmarkDatasetError(
                f"Benchmark dataset file not found at '{resolved_path}' and download is disabled."
            )
        _download_official_dataset(spec, resolved_path)

    file_sha256 = sha256_file(resolved_path)
    try:
        lines = _read_jsonl_lines(resolved_path)
    except Exception as exc:
        raise BenchmarkDatasetError(
            f"Unable to read dataset file '{resolved_path}': {type(exc).__name__}: {exc}"
        ) from exc

    problems: list[BenchmarkProblem] = []
    malformed: list[dict[str, Any]] = []

    for idx, line in enumerate(lines, start=1):
        stripped = line.strip()
        if not stripped:
            continue
        try:
            raw = json.loads(stripped)
            if not isinstance(raw, dict):
                raise ValueError("JSONL line must decode to an object.")
            entry_point = str(raw.get("entry_point") or "").strip()
            if not entry_point.isidentifier():
                raise ValueError(f"Invalid entry_point identifier: {entry_point!r}")

            prompt = str(raw.get("prompt") or "")
            canonical = str(raw.get("canonical_solution") or "")
            reference_source = assemble_program_source(prompt, canonical, entry_point)

            problem = BenchmarkProblem(
                dataset=dataset,
                task_id=str(raw["task_id"]),
                entry_point=entry_point,
                prompt=prompt,
                canonical_solution=canonical,
                contract=str(raw.get("contract") or ""),
                base_input=list(raw.get("base_input") or []),
                plus_input=list(raw.get("plus_input") or []),
                atol=float(raw.get("atol") or 0.0),
                reference_source=reference_source,
                reference_source_hash=sha256_text(reference_source),
            )
            problems.append(problem)
        except (json.JSONDecodeError, KeyError, TypeError, ValueError, ValidationError) as exc:
            malformed.append(
                {
                    "line": idx,
                    "task_id": raw.get("task_id")
                    if isinstance(locals().get("raw"), dict)
                    else None,
                    "error": f"{type(exc).__name__}: {exc}",
                }
            )

    if not problems:
        raise BenchmarkDatasetError(
            f"Dataset '{resolved_path}' contained no valid {spec.display_name} problems."
        )

    metadata = DatasetMetadata(
        dataset=dataset,
        display_name=spec.display_name,
        version=spec.version,
        license_name=spec.license_name,
        attribution=spec.attribution,
        source_url=spec.source_url,
        local_path=str(resolved_path),
        sha256=file_sha256,
        total_records=len(problems) + len(malformed),
        valid_records=len(problems),
        malformed_records=len(malformed),
    )
    return LoadedBenchmarkDataset(
        metadata=metadata,
        problems=problems,
        malformed_records=malformed,
    )


def load_candidate_samples(
    samples_path: Path,
    *,
    problems_by_id: dict[str, BenchmarkProblem] | None = None,
) -> list[CandidateSample]:
    """Load external candidate implementations from an EvalPlus-format samples.jsonl file."""
    if not samples_path.exists():
        raise BenchmarkDatasetError(f"Samples file not found: '{samples_path}'")

    samples: list[CandidateSample] = []
    lines = _read_jsonl_lines(samples_path)
    for idx, line in enumerate(lines):
        stripped = line.strip()
        if not stripped:
            continue
        try:
            raw = json.loads(stripped)
        except json.JSONDecodeError as exc:
            raise BenchmarkDatasetError(
                f"Malformed JSON in samples file '{samples_path}' at line {idx + 1}: {exc}"
            ) from exc

        task_id = str(raw.get("task_id") or "").strip()
        if not task_id:
            raise BenchmarkDatasetError(
                f"Sample record at line {idx + 1} in '{samples_path}' is missing 'task_id'."
            )
        completion = raw.get("solution")
        if completion is None:
            completion = raw.get("completion")
        if not isinstance(completion, str) or not completion.strip():
            raise BenchmarkDatasetError(
                f"Sample record for '{task_id}' at line {idx + 1} "
                "is missing 'completion'/'solution'."
            )

        if problems_by_id and task_id in problems_by_id:
            prob = problems_by_id[task_id]
            source_code = assemble_program_source(prob.prompt, completion, prob.entry_point)
        else:
            source_code = completion.rstrip() + "\n"

        source_hash = sha256_text(source_code)
        candidate_id = str(raw.get("candidate_id") or f"{task_id}#idx{idx}#{source_hash[:12]}")
        samples.append(
            CandidateSample(
                task_id=task_id,
                candidate_id=candidate_id,
                source_code=source_code,
                source_hash=source_hash,
                raw_record_index=idx,
            )
        )
    return samples
