"""Tests for AnalysisService, database persistence, and POST /api/v1/analyze."""

from __future__ import annotations

from pathlib import Path

import pytest
from httpx import AsyncClient

from codesentinel.database.repositories import PipelineStageRepository, VerificationRunRepository
from codesentinel.pipeline.analysis_service import (
    AnalysisService,
    EmptySourceError,
    SourceSizeExceededError,
)


def test_analysis_service_valid_and_invalid_without_fastapi() -> None:
    service = AnalysisService(max_source_length=200)
    ok = service.analyze_source("def square(x: int) -> int:\n    return x * x\n")
    assert ok.analysis_status == "completed"
    assert ok.syntax_validation.is_valid is True
    assert ok.ast is not None
    assert ok.ast.function_name == "square"
    assert ok.model_dump(by_alias=True)["programSummary"]["functionCount"] == 1

    bad = service.analyze_source("def broken(:\n    pass\n")
    assert bad.analysis_status == "syntax_invalid"
    assert bad.syntax_validation.is_valid is False
    assert bad.ast is None
    assert bad.program_summary is None

    with pytest.raises(EmptySourceError):
        service.analyze_source("   ")

    with pytest.raises(SourceSizeExceededError):
        service.analyze_source("x = 1\n" * 50)


@pytest.mark.asyncio
async def test_api_analyze_valid_python_persists_run_and_stages(
    client: AsyncClient, isolated_db
) -> None:
    response = await client.post(
        "/api/v1/analyze",
        json={
            "sourceCode": "def add(a: int, b: int) -> int:\n    return a + b\n",
            "language": "python",
            "projectName": "add_project",
            "fileName": "add.py",
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["analysisStatus"] == "completed"
    assert payload["syntaxValidation"]["isValid"] is True
    assert payload["ast"]["functionName"] == "add"
    assert payload["programSummary"]["functionCount"] == 1
    run_id = payload["runId"]
    assert run_id is not None

    async with isolated_db() as session:
        run_repo = VerificationRunRepository(session)
        stage_repo = PipelineStageRepository(session)
        run = await run_repo.get_with_full_evidence(run_id)
        assert run is not None
        assert run.status == "passed"
        assert run.current_stage == "ast_analysis"
        assert run.ast_summary_json is not None
        assert run.source_program.file_name == "add.py"

        stages = await stage_repo.list_by_run(run_id)
        assert [(s.stage_id, s.status) for s in stages] == [
            ("submission", "completed"),
            ("syntax_validation", "completed"),
            ("ast_analysis", "completed"),
        ]


@pytest.mark.asyncio
async def test_api_analyze_syntax_invalid_persists_failure_and_skips_ast(
    client: AsyncClient, isolated_db
) -> None:
    response = await client.post(
        "/api/v1/analyze",
        json={"sourceCode": "def oops(:\n    return 1\n", "language": "python"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["analysisStatus"] == "syntax_invalid"
    assert payload["syntaxValidation"]["isValid"] is False
    assert payload["syntaxValidation"]["errorCount"] == 1
    assert payload["ast"] is None
    run_id = payload["runId"]

    async with isolated_db() as session:
        run_repo = VerificationRunRepository(session)
        stage_repo = PipelineStageRepository(session)
        run = await run_repo.get_by_id(run_id)
        assert run is not None
        assert run.status == "failed"
        assert run.current_stage == "syntax_validation"
        assert run.ast_summary_json is None

        stages = await stage_repo.list_by_run(run_id)
        assert [(s.stage_id, s.status) for s in stages] == [
            ("submission", "completed"),
            ("syntax_validation", "failed"),
            ("ast_analysis", "skipped"),
        ]


@pytest.mark.asyncio
async def test_api_analyze_rejects_empty_unsupported_and_oversized(client: AsyncClient) -> None:
    r_empty = await client.post(
        "/api/v1/analyze",
        json={"sourceCode": "   ", "language": "python"},
    )
    assert r_empty.status_code == 422

    r_lang = await client.post(
        "/api/v1/analyze",
        json={"sourceCode": "int main() {}", "language": "c"},
    )
    assert r_lang.status_code == 422

    r_big = await client.post(
        "/api/v1/analyze",
        json={"sourceCode": "x = 1\n" * 10_000, "language": "python"},
    )
    assert r_big.status_code == 413


@pytest.mark.asyncio
async def test_api_analyze_never_executes_submitted_code(
    client: AsyncClient, tmp_path: Path
) -> None:
    marker = tmp_path / "api_marker.txt"
    code = f"import pathlib\npathlib.Path({str(marker)!r}).write_text('executed')\n"
    response = await client.post(
        "/api/v1/analyze",
        json={"sourceCode": code, "language": "python"},
    )
    assert response.status_code == 200
    assert response.json()["analysisStatus"] == "completed"
    assert not marker.exists()
