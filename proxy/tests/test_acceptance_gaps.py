"""Acceptance gap tests: no secret leakage, no question echo, identity override, startup env."""

import importlib
import time
from uuid import uuid4

import jwt
import pytest
from fastapi.testclient import TestClient

from mock import get_mock_response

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
    main, client = _setup_app(monkeypatch, mock_value="false")
    token = _make_token(sub="user-leak-check")

    async def _noop(*args, **kwargs):
        return None

    monkeypatch.setattr(main.session_store, "ensure_owner", _noop)

    responses = [
        client.post("/api/analyst/chat", json={}),  # 401
        client.post(
            "/api/analyst/chat",
            headers={"Authorization": f"Bearer {token}"},
            json={"request_id": "bad", "session_id": "bad", "question": ""},
        ),  # 400
        client.post(
            "/api/internal/reports",
            headers={"x-nexora-webhook-secret": "wrong"},
            json={"filename": "2026-11-27_digest.html", "html": "<h1>x</h1>"},
        ),  # 401
        client.post(
            "/api/internal/reports",
            headers={"x-nexora-webhook-secret": FAKE_WEBHOOK_SECRET},
            json={"filename": "bad.html", "html": "<h1>x</h1>"},
        ),  # 400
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
