"""Tests for proxy health, mock mode, validation errors, and CORS."""

import importlib
import time
from uuid import uuid4

import jwt
from fastapi.testclient import TestClient

from models import ChatResponse, ErrorCode, build_empty_failed_response

TEST_SECRET = "test-jwt-secret-32-chars-minimum!"


def _make_token(sub: str = "user-a") -> str:
    now = int(time.time())
    return jwt.encode(
        {"sub": sub, "aud": "authenticated", "iat": now, "exp": now + 300},
        TEST_SECRET,
        algorithm="HS256",
    )


def _load_app(monkeypatch, mock_value="true", allowed_origin="http://localhost:5500"):
    monkeypatch.setenv("MOCK", mock_value)
    monkeypatch.setenv("ALLOWED_ORIGIN", allowed_origin)
    monkeypatch.setenv("SUPABASE_JWT_SECRET", TEST_SECRET)
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    import main

    importlib.reload(main)
    return TestClient(main.app)


def test_health(monkeypatch):
    client = _load_app(monkeypatch)
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok"}


def test_mock_chat_echoes_ids_and_valid_shape(monkeypatch):
    client = _load_app(monkeypatch, mock_value="true")
    req_id = str(uuid4())
    sess_id = str(uuid4())
    res = client.post(
        "/api/analyst/chat",
        headers={"Authorization": f"Bearer {_make_token()}"},
        json={
            "request_id": req_id,
            "session_id": sess_id,
            "question": "What is the revenue for the last 7 days?",
            "locale": "en",
        },
    )
    assert res.status_code == 200
    data = res.json()
    parsed = ChatResponse(**data)
    assert str(parsed.request_id) == req_id
    assert str(parsed.session_id) == sess_id
    assert parsed.version_contract == "1.3"
    assert parsed.status == "completed"


def test_non_mock_calls_n8n_and_returns_502_on_failure(monkeypatch):
    client = _load_app(monkeypatch, mock_value="false")
    import main

    async def _noop(*args, **kwargs):
        return None

    monkeypatch.setattr(main.session_store, "ensure_owner", _noop)
    res = client.post(
        "/api/analyst/chat",
        headers={"Authorization": f"Bearer {_make_token()}"},
        json={
            "request_id": str(uuid4()),
            "session_id": str(uuid4()),
            "question": "Hello",
            "locale": "en",
        },
    )
    assert res.status_code == 502
    data = res.json()
    assert data["status"] == "failed"
    assert data["error"]["code"] == "UPSTREAM_ERROR"


def test_validation_empty_question(monkeypatch):
    client = _load_app(monkeypatch)
    res = client.post(
        "/api/analyst/chat",
        headers={"Authorization": f"Bearer {_make_token()}"},
        json={
            "request_id": str(uuid4()),
            "session_id": str(uuid4()),
            "question": "",
            "locale": "en",
        },
    )
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "VALIDATION_ERROR"


def test_validation_question_too_long(monkeypatch):
    client = _load_app(monkeypatch)
    res = client.post(
        "/api/analyst/chat",
        headers={"Authorization": f"Bearer {_make_token()}"},
        json={
            "request_id": str(uuid4()),
            "session_id": str(uuid4()),
            "question": "a" * 1001,
            "locale": "en",
        },
    )
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "VALIDATION_ERROR"


def test_validation_bad_uuid(monkeypatch):
    client = _load_app(monkeypatch)
    res = client.post(
        "/api/analyst/chat",
        headers={"Authorization": f"Bearer {_make_token()}"},
        json={
            "request_id": "not-a-uuid",
            "session_id": str(uuid4()),
            "question": "Valid question",
            "locale": "en",
        },
    )
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "VALIDATION_ERROR"


def test_cors_allows_only_allowed_origin(monkeypatch):
    client = _load_app(monkeypatch, allowed_origin="http://localhost:5500")

    allowed_res = client.options(
        "/api/analyst/chat",
        headers={
            "Origin": "http://localhost:5500",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "Authorization, Content-Type",
        },
    )
    assert allowed_res.headers.get("access-control-allow-origin") == "http://localhost:5500"

    blocked_res = client.options(
        "/api/analyst/chat",
        headers={
            "Origin": "http://evil.example.com",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert "access-control-allow-origin" not in blocked_res.headers


def test_build_empty_failed_response():
    req_id = uuid4()
    sess_id = uuid4()
    resp = build_empty_failed_response(
        req_id, sess_id, ErrorCode.TIMEOUT, "Timed out"
    )
    assert resp.status == "failed"
    assert resp.intent == "data"
    assert resp.answer == ""
    assert resp.table.columns == []
    assert resp.table.rows == []
    assert resp.error is not None
    assert resp.error.code == ErrorCode.TIMEOUT
