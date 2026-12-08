"""Tests for FastAPI application initialization and health-check endpoints."""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from codesentinel.main import create_app


@pytest.mark.asyncio
async def test_root_health_check(client: AsyncClient) -> None:
    """GET /health returns 200 with expected metadata and no DB probe."""
    response = await client.get("/health")
    assert response.status_code == 200

    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["appName"] == "CodeSentinel AI"
    assert payload["version"] == "0.1.0"
    assert payload["databaseStatus"] == "not_checked"
    assert "timestamp" in payload
    # Ensure no sensitive fields are leaked
    assert "database_url" not in payload
    assert "databaseUrl" not in payload


@pytest.mark.asyncio
async def test_v1_health_check_success(client: AsyncClient) -> None:
    """GET /api/v1/health returns 200 and reports databaseStatus='ok'."""
    response = await client.get("/api/v1/health")
    assert response.status_code == 200

    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["appName"] == "CodeSentinel AI"
    assert payload["version"] == "0.1.0"
    assert payload["databaseStatus"] == "ok"


@pytest.mark.asyncio
async def test_v1_health_check_database_failure(
    isolated_db, monkeypatch: pytest.MonkeyPatch
) -> None:
    """GET /api/v1/health returns 503 and status='degraded' when DB probe fails."""

    async def failing_probe() -> bool:
        return False

    import codesentinel.routes.health as health_route

    monkeypatch.setattr(health_route, "check_database_connectivity", failing_probe)

    app = create_app()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        response = await ac.get("/api/v1/health")

    assert response.status_code == 503
    payload = response.json()
    assert payload["status"] == "degraded"
    assert payload["databaseStatus"] == "unavailable"


@pytest.mark.asyncio
async def test_app_routes_registered() -> None:
    """Verify expected Phase 1 routes are registered on the FastAPI app."""
    app = create_app()
    paths = set(app.openapi()["paths"].keys())
    assert "/health" in paths
    assert "/api/v1/health" in paths


@pytest.mark.asyncio
async def test_cors_allows_configured_frontend_origin(client: AsyncClient) -> None:
    """Verify CORS headers are returned for http://localhost:5173."""
    response = await client.options(
        "/api/v1/health",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == "http://localhost:5173"


@pytest.mark.asyncio
async def test_cors_blocks_unlisted_origin(client: AsyncClient) -> None:
    """Verify CORS does not allow arbitrary unlisted origins."""
    response = await client.options(
        "/api/v1/health",
        headers={
            "Origin": "https://untrusted.example.com",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert "access-control-allow-origin" not in response.headers
