"""Acceptance gap tests: no secret leakage, no question echo, identity override, startup env."""

import importlib
import json
import time
from uuid import uuid4

import httpx
import jwt
import pytest
from fastapi.testclient import TestClient

from mock import get_mock_response
from models import ErrorCode, build_empty_failed_response

TEST_SECRET = "test-jwt-secret-32-chars-minimum!"
FAKE_WEBHOOK_SECRET = "super-secret-webhook-token-xyz"
FAKE_N8N_URL = "https://internal-n8n.example.local/webhook/secret-path"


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
    monkeypatch.setenv("NEXORA_N8N_WEBHOOK_SECRET", FAKE_WEBHOOK_SECRET)
    monkeypatch.setenv("N8N_CHAT_WEBHOOK_URL", FAKE_N8N_URL)
    monkeypatch.setenv("REPORTS_BUCKET", "nexora-reports")
    monkeypatch.delenv("SUPABASE_URL", raising=False)

    import main

    importlib.reload(main)
    main.rate_limiter.reset()
    return main, TestClient(main.app)


def test_validation_errors_never_echo_question(monkeypatch):
    _, client = _setup_app(monkeypatch, mock_value="true")
    token = _make_token()
    secret_question = "UNIQUE_QUESTION_MARKER_12345" + ("x" * 1000)

    res = client.post(
        "/api/analyst/chat",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "request_id": str(uuid4()),
            "session_id": str(uuid4()),
            "question": secret_question,
            "locale": "en",
        },
    )
    assert res.status_code == 400
    assert "UNIQUE_QUESTION_MARKER_12345" not in res.text


def test_browser_identity_ignored_in_internal_chat_request(monkeypatch):
    main, client = _setup_app(monkeypatch, mock_value="false")
    captured = {}

    async def _noop(*args, **kwargs):
        return None

    async def _fake_call_n8n(internal_req):
        captured["user_id"] = internal_req.user_id
        captured["actor"] = internal_req.actor
        return 200, get_mock_response(internal_req.request_id, internal_req.session_id)

    monkeypatch.setattr(main.session_store, "ensure_owner", _noop)
    monkeypatch.setattr(main, "call_n8n", _fake_call_n8n)

    token = _make_token(sub="real-jwt-user-id")
    res = client.post(
        "/api/analyst/chat",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "request_id": str(uuid4()),
            "session_id": str(uuid4()),
            "question": "Total revenue?",
            "locale": "en",
            "user_id": "spoofed-user",
            "actor": "spoofed-actor",
        },
    )
    assert res.status_code == 200
    assert captured["user_id"] == "real-jwt-user-id"
    assert captured["actor"] == "real-jwt-user-id"


def test_error_responses_never_leak_secrets(monkeypatch):
    # Covers: chat 401, 400, 404, 429, 502, 504; reports 401, 400, 502.
    main, client = _setup_app(monkeypatch, mock_value="false")
    token = _make_token(sub="user-leak-check")
    token_b = _make_token(sub="user-leak-check-b")

    async def _noop(*args, **kwargs):
        return None

    monkeypatch.setattr(main.session_store, "ensure_owner", _noop)

    async def _fake_502(internal_req):
        return 502, build_empty_failed_response(
            internal_req.request_id,
            internal_req.session_id,
            ErrorCode.UPSTREAM_ERROR,
            "The data analyst service is currently unavailable. Please try again later.",
        )

    async def _fake_504(internal_req):
        return 504, build_empty_failed_response(
            internal_req.request_id,
            internal_req.session_id,
            ErrorCode.TIMEOUT,
            "Analysis query timed out after 60 seconds.",
        )

    monkeypatch.setattr(main, "call_n8n", _fake_502)
    res_502 = client.post(
        "/api/analyst/chat",
        headers={"Authorization": f"Bearer {token}"},
        json={"request_id": str(uuid4()), "session_id": str(uuid4()), "question": "Hi"},
    )
    assert res_502.status_code == 502

    monkeypatch.setattr(main, "call_n8n", _fake_504)
    res_504 = client.post(
        "/api/analyst/chat",
        headers={"Authorization": f"Bearer {token}"},
        json={"request_id": str(uuid4()), "session_id": str(uuid4()), "question": "Hi"},
    )
    assert res_504.status_code == 504

    # Trigger 404
    from sessions import SessionNotFoundError

    async def _raise_404(*args, **kwargs):
        raise SessionNotFoundError()

    monkeypatch.setattr(main.session_store, "ensure_owner", _raise_404)
    res_404 = client.post(
        "/api/analyst/chat",
        headers={"Authorization": f"Bearer {token_b}"},
        json={"request_id": str(uuid4()), "session_id": str(uuid4()), "question": "Hi"},
    )
    assert res_404.status_code == 404

    # Trigger 429
    monkeypatch.setattr(main.session_store, "ensure_owner", _noop)
    for _ in range(18):
        client.post(
            "/api/analyst/chat",
            headers={"Authorization": f"Bearer {token}"},
            json={"request_id": str(uuid4()), "session_id": str(uuid4()), "question": "Hi"},
        )
    res_429 = client.post(
        "/api/analyst/chat",
        headers={"Authorization": f"Bearer {token}"},
        json={"request_id": str(uuid4()), "session_id": str(uuid4()), "question": "Hi"},
    )
    assert res_429.status_code == 429

    # Trigger reports 502
    from reports import ReportStorageError

    async def _raise_storage(*args, **kwargs):
        raise ReportStorageError()

    monkeypatch.setattr(main, "upload_report", _raise_storage)
    res_rep_502 = client.post(
        "/api/internal/reports",
        headers={"x-nexora-webhook-secret": FAKE_WEBHOOK_SECRET},
        json={"filename": "2026-11-27_digest.html", "html": "<h1>x</h1>"},
    )
    assert res_rep_502.status_code == 502

    responses = [
        client.post("/api/analyst/chat", json={}),  # 401
        client.post(
            "/api/analyst/chat",
            headers={"Authorization": f"Bearer {token}"},
            json={"request_id": "bad", "session_id": "bad", "question": ""},
        ),  # 400
        res_404,
        res_429,
        res_502,
        res_504,
        client.post(
            "/api/internal/reports",
            headers={"x-nexora-webhook-secret": "wrong"},
            json={"filename": "2026-11-27_digest.html", "html": "<h1>x</h1>"},
        ),  # reports 401
        client.post(
            "/api/internal/reports",
            headers={"x-nexora-webhook-secret": FAKE_WEBHOOK_SECRET},
            json={"filename": "bad.html", "html": "<h1>x</h1>"},
        ),  # reports 400
        res_rep_502,
    ]

    for res in responses:
        body = res.text
        assert FAKE_WEBHOOK_SECRET not in body
        assert FAKE_N8N_URL not in body
        assert TEST_SECRET not in body
        assert token not in body
        assert "Traceback" not in body


def test_startup_validation_lists_all_missing_variables(monkeypatch):
    monkeypatch.setenv("MOCK", "false")
    for var in [
        "SUPABASE_URL",
        "SUPABASE_SERVICE_ROLE_KEY",
        "REPORTS_BUCKET",
        "N8N_CHAT_WEBHOOK_URL",
        "NEXORA_N8N_WEBHOOK_SECRET",
        "ALLOWED_ORIGIN",
        "SUPABASE_JWT_SECRET",
        "SUPABASE_JWKS_URL",
    ]:
        monkeypatch.delenv(var, raising=False)

    import main

    with pytest.raises(RuntimeError) as exc_info:
        main.validate_startup_env()

    msg = str(exc_info.value)
    for expected in [
        "SUPABASE_URL",
        "SUPABASE_SERVICE_ROLE_KEY",
        "REPORTS_BUCKET",
        "N8N_CHAT_WEBHOOK_URL",
        "NEXORA_N8N_WEBHOOK_SECRET",
        "ALLOWED_ORIGIN",
        "SUPABASE_JWT_SECRET or SUPABASE_JWKS_URL",
    ]:
        assert expected in msg


def test_ownership_404_body_identical_to_nonexistent_session(monkeypatch):
    owners = {}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST" and request.url.path == "/rest/v1/chat_sessions":
            body = json.loads(request.content.decode())
            owners.setdefault(body["session_id"], body["owner_id"])
            return httpx.Response(201, json=[])
        if request.method == "GET" and request.url.path == "/rest/v1/chat_sessions":
            sid = request.url.params["session_id"].replace("eq.", "")
            owner = owners.get(sid)
            return httpx.Response(200, json=[{"owner_id": owner}] if owner else [])
        return httpx.Response(500)

    monkeypatch.setenv("MOCK", "true")
    monkeypatch.setenv("ALLOWED_ORIGIN", "http://localhost:5500")
    monkeypatch.setenv("SUPABASE_JWT_SECRET", TEST_SECRET)
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "service-role-secret")

    import main
    import sessions

    importlib.reload(main)
    main.rate_limiter.reset()
    main.session_store = sessions.SessionStore(transport=httpx.MockTransport(handler))
    client = TestClient(main.app)

    token_a = _make_token(sub="user-a")
    token_b = _make_token(sub="user-b")
    sess_a = str(uuid4())

    for _ in range(2):
        r = client.post(
            "/api/analyst/chat",
            headers={"Authorization": f"Bearer {token_a}"},
            json={"request_id": str(uuid4()), "session_id": sess_a, "question": "Hi"},
        )
        assert r.status_code == 200

    res_b_on_a = client.post(
        "/api/analyst/chat",
        headers={"Authorization": f"Bearer {token_b}"},
        json={"request_id": str(uuid4()), "session_id": sess_a, "question": "Hi"},
    )
    assert res_b_on_a.status_code == 404

    # Simulate a session that does not exist at all in DB
    async def _raise_not_found(*args, **kwargs):
        raise sessions.SessionNotFoundError()

    monkeypatch.setattr(main.session_store, "ensure_owner", _raise_not_found)
    res_nonexistent = client.post(
        "/api/analyst/chat",
        headers={"Authorization": f"Bearer {token_b}"},
        json={"request_id": str(uuid4()), "session_id": str(uuid4()), "question": "Hi"},
    )
    assert res_nonexistent.status_code == 404
    assert res_b_on_a.json() == res_nonexistent.json()


def test_rate_limit_retry_after_is_positive_int(monkeypatch):
    _, client = _setup_app(monkeypatch, mock_value="true")
    token = _make_token(sub="user-retry-after")

    for _ in range(20):
        res = client.post(
            "/api/analyst/chat",
            headers={"Authorization": f"Bearer {token}"},
            json={"request_id": str(uuid4()), "session_id": str(uuid4()), "question": "Hi"},
        )
        assert res.status_code == 200

    res_21 = client.post(
        "/api/analyst/chat",
        headers={"Authorization": f"Bearer {token}"},
        json={"request_id": str(uuid4()), "session_id": str(uuid4()), "question": "Hi"},
    )
    assert res_21.status_code == 429
    retry_after = res_21.headers.get("Retry-After")
    assert retry_after is not None
    assert int(retry_after) > 0

