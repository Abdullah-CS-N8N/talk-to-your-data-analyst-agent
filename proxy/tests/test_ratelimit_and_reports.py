"""Tests for rate limiting, internal reports endpoint, and startup env validation."""

import importlib
import time
from uuid import uuid4

import httpx
import jwt
import pytest
from fastapi.testclient import TestClient

TEST_SECRET = "test-jwt-secret-32-chars-minimum!"


def _make_token(sub="user-a"):
    now = int(time.time())
    return jwt.encode(
        {"sub": sub, "aud": "authenticated", "iat": now, "exp": now + 300},
        TEST_SECRET,
        algorithm="HS256",
    )


def _setup_app(monkeypatch, mock_value="true"):
    monkeypatch.setenv("MOCK", mock_value)
    monkeypatch.setenv("ALLOWED_ORIGIN", "http://localhost:5500")
    monkeypatch.setenv("SUPABASE_JWT_SECRET", TEST_SECRET)
    monkeypatch.setenv("NEXORA_N8N_WEBHOOK_SECRET", "report-secret")
    monkeypatch.setenv("REPORTS_BUCKET", "nexora-reports")
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "service-role-secret")
    monkeypatch.setenv("N8N_CHAT_WEBHOOK_URL", "https://n8n.example.com/webhook")
    import main

    importlib.reload(main)
    main.rate_limiter.reset()
    return main, TestClient(main.app)


def test_rate_limit_21st_request_returns_429_and_other_user_unaffected(monkeypatch):
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.setenv("MOCK", "true")
    monkeypatch.setenv("ALLOWED_ORIGIN", "http://localhost:5500")
    monkeypatch.setenv("SUPABASE_JWT_SECRET", TEST_SECRET)

    import main

    importlib.reload(main)
    main.rate_limiter.reset()
    client = TestClient(main.app)

    token_a = _make_token(sub="user-a")
    token_b = _make_token(sub="user-b")

    for _ in range(20):
        res = client.post(
            "/api/analyst/chat",
            headers={"Authorization": f"Bearer {token_a}"},
            json={
                "request_id": str(uuid4()),
                "session_id": str(uuid4()),
                "question": "Hi",
                "locale": "en",
            },
        )
        assert res.status_code == 200

    res_21 = client.post(
        "/api/analyst/chat",
        headers={"Authorization": f"Bearer {token_a}"},
        json={
            "request_id": str(uuid4()),
            "session_id": str(uuid4()),
            "question": "Hi",
            "locale": "en",
        },
    )
    assert res_21.status_code == 429
    assert res_21.json()["error"]["code"] == "RATE_LIMITED"
    assert "Retry-After" in res_21.headers

    res_b = client.post(
        "/api/analyst/chat",
        headers={"Authorization": f"Bearer {token_b}"},
        json={
            "request_id": str(uuid4()),
            "session_id": str(uuid4()),
            "question": "Hi",
            "locale": "en",
        },
    )
    assert res_b.status_code == 200


def test_reports_wrong_secret_returns_401(monkeypatch):
    _, client = _setup_app(monkeypatch)
    res = client.post(
        "/api/internal/reports",
        headers={"x-nexora-webhook-secret": "wrong"},
        json={"filename": "2026-11-27_digest.html", "html": "<h1>Hi</h1>"},
    )
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "UNAUTHORIZED"


def test_reports_bad_filename_returns_400(monkeypatch):
    _, client = _setup_app(monkeypatch)
    res = client.post(
        "/api/internal/reports",
        headers={"x-nexora-webhook-secret": "report-secret"},
        json={"filename": "../evil.html", "html": "<h1>Hi</h1>"},
    )
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "VALIDATION_ERROR"


def test_reports_over_1mb_returns_400(monkeypatch):
    _, client = _setup_app(monkeypatch)
    res = client.post(
        "/api/internal/reports",
        headers={"x-nexora-webhook-secret": "report-secret"},
        json={"filename": "2026-11-27_digest.html", "html": "x" * (1024 * 1024 + 1)},
    )
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "VALIDATION_ERROR"


@pytest.mark.anyio
async def test_reports_valid_upload_and_overwrite_returns_201(monkeypatch):
    monkeypatch.setenv("NEXORA_N8N_WEBHOOK_SECRET", "report-secret")
    monkeypatch.setenv("REPORTS_BUCKET", "nexora-reports")
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "service-role-secret")

    import reports

    stored = {}

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers.get("x-upsert") == "true"
        stored[request.url.path] = request.content.decode()
        return httpx.Response(200, json={"Key": "nexora-reports/2026-11-27_digest.html"})

    req = reports.ReportRequest(filename="2026-11-27_digest.html", html="<h1>v1</h1>")
    path1 = await reports.upload_report(req, transport=httpx.MockTransport(handler))
    assert path1 == "nexora-reports/2026-11-27_digest.html"

    req2 = reports.ReportRequest(filename="2026-11-27_digest.html", html="<h1>v2</h1>")
    path2 = await reports.upload_report(req2, transport=httpx.MockTransport(handler))
    assert path2 == "nexora-reports/2026-11-27_digest.html"
    assert stored["/storage/v1/object/nexora-reports/2026-11-27_digest.html"] == "<h1>v2</h1>"


@pytest.mark.anyio
async def test_reports_storage_failure_returns_502(monkeypatch):
    monkeypatch.setenv("REPORTS_BUCKET", "nexora-reports")
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "service-role-secret")

    import reports

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"error": "storage down"})

    req = reports.ReportRequest(filename="2026-11-27_digest.html", html="<h1>v1</h1>")
    with pytest.raises(reports.ReportStorageError):
        await reports.upload_report(req, transport=httpx.MockTransport(handler))


def test_startup_validation_fails_when_reports_bucket_missing(monkeypatch):
    monkeypatch.setenv("MOCK", "false")
    monkeypatch.delenv("REPORTS_BUCKET", raising=False)
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "service-role-secret")
    monkeypatch.setenv("N8N_CHAT_WEBHOOK_URL", "https://n8n.example.com/webhook")
    monkeypatch.setenv("NEXORA_N8N_WEBHOOK_SECRET", "report-secret")
    monkeypatch.setenv("ALLOWED_ORIGIN", "http://localhost:5500")
    monkeypatch.setenv("SUPABASE_JWT_SECRET", TEST_SECRET)

    import main

    with pytest.raises(RuntimeError, match="REPORTS_BUCKET"):
        main.validate_startup_env()


@pytest.mark.anyio
async def test_list_reports_and_fetch_html(monkeypatch):
    monkeypatch.setenv("REPORTS_BUCKET", "nexora-reports")
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "service-role-secret")

    import reports

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST" and request.url.path == "/storage/v1/object/list/nexora-reports":
            return httpx.Response(
                200,
                json=[
                    {"name": "2026-11-20_digest.html"},
                    {"name": "2026-11-27_digest.html"},
                    {"name": "ignore-me.txt"},
                ],
            )
        if request.method == "GET" and request.url.path == "/storage/v1/object/nexora-reports/2026-11-27_digest.html":
            return httpx.Response(200, text="<h1>Weekly Digest</h1>")
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    items = await reports.list_reports(transport=transport)
    assert items == [
        {"filename": "2026-11-27_digest.html", "date": "2026-11-27"},
        {"filename": "2026-11-20_digest.html", "date": "2026-11-20"},
    ]

    html = await reports.get_report_html("2026-11-27_digest.html", transport=transport)
    assert html == "<h1>Weekly Digest</h1>"

    with pytest.raises(reports.ReportValidationError):
        await reports.get_report_html("../evil.html", transport=transport)

    with pytest.raises(reports.ReportNotFoundError):
        await reports.get_report_html("2026-01-01_digest.html", transport=transport)

