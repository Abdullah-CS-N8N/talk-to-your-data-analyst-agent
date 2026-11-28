"""Tests for JWT verification and session ownership (IDOR protection)."""

import importlib
import time
from uuid import uuid4

import httpx
import jwt
from fastapi.testclient import TestClient

TEST_SECRET = "test-jwt-secret-32-chars-minimum!"


def _make_token(sub="user-a", aud="authenticated", exp_offset=300, secret=TEST_SECRET):
    now = int(time.time())
    return jwt.encode(
        {"sub": sub, "aud": aud, "iat": now, "exp": now + exp_offset},
        secret,
        algorithm="HS256",
    )


def _setup_app(monkeypatch, transport=None):
    monkeypatch.setenv("MOCK", "true")
    monkeypatch.setenv("ALLOWED_ORIGIN", "http://localhost:5500")
    monkeypatch.setenv("SUPABASE_JWT_SECRET", TEST_SECRET)
    if transport is not None:
        monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
        monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "test-service-role-key")
    else:
        monkeypatch.delenv("SUPABASE_URL", raising=False)

    import main
    import sessions

    importlib.reload(main)
    if transport is not None:
        main.session_store = sessions.SessionStore(transport=transport)
    return TestClient(main.app)


def _chat_body(session_id=None):
    return {
        "request_id": str(uuid4()),
        "session_id": session_id or str(uuid4()),
        "question": "Total revenue?",
        "locale": "en",
    }


def test_jwt_missing_returns_401(monkeypatch):
    client = _setup_app(monkeypatch)
    res = client.post("/api/analyst/chat", json=_chat_body())
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "UNAUTHORIZED"


def test_jwt_malformed_returns_401(monkeypatch):
    client = _setup_app(monkeypatch)
    res = client.post(
        "/api/analyst/chat",
        headers={"Authorization": "Bearer not.a.jwt"},
        json=_chat_body(),
    )
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "UNAUTHORIZED"


def test_jwt_expired_returns_401(monkeypatch):
    client = _setup_app(monkeypatch)
    token = _make_token(exp_offset=-10)
    res = client.post(
        "/api/analyst/chat",
        headers={"Authorization": f"Bearer {token}"},
        json=_chat_body(),
    )
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "UNAUTHORIZED"


def test_jwt_wrong_audience_returns_401(monkeypatch):
    client = _setup_app(monkeypatch)
    token = _make_token(aud="anon")
    res = client.post(
        "/api/analyst/chat",
        headers={"Authorization": f"Bearer {token}"},
        json=_chat_body(),
    )
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "UNAUTHORIZED"


def test_jwt_wrong_signature_returns_401(monkeypatch):
    client = _setup_app(monkeypatch)
    token = _make_token(secret="wrong-secret-32-chars-minimum-123")
    res = client.post(
        "/api/analyst/chat",
        headers={"Authorization": f"Bearer {token}"},
        json=_chat_body(),
    )
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "UNAUTHORIZED"


def test_ownership_user_b_on_user_a_session_returns_404(monkeypatch):
    owners = {}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST" and request.url.path == "/rest/v1/chat_sessions":
            import json

            body = json.loads(request.content.decode())
            owners.setdefault(body["session_id"], body["owner_id"])
            return httpx.Response(201, json=[])
        if request.method == "GET" and request.url.path == "/rest/v1/chat_sessions":
            sid = request.url.params["session_id"].replace("eq.", "")
            owner = owners.get(sid)
            return httpx.Response(200, json=[{"owner_id": owner}] if owner else [])
        return httpx.Response(500)

    client = _setup_app(monkeypatch, transport=httpx.MockTransport(handler))
    sess_id = str(uuid4())
    token_a = _make_token(sub="user-a")
    token_b = _make_token(sub="user-b")

    res_a1 = client.post(
        "/api/analyst/chat",
        headers={"Authorization": f"Bearer {token_a}"},
        json=_chat_body(session_id=sess_id),
    )
    assert res_a1.status_code == 200

    res_b = client.post(
        "/api/analyst/chat",
        headers={"Authorization": f"Bearer {token_b}"},
        json=_chat_body(session_id=sess_id),
    )
    assert res_b.status_code == 404
    assert res_b.json()["error"]["code"] == "NOT_FOUND"

    res_a2 = client.post(
        "/api/analyst/chat",
        headers={"Authorization": f"Bearer {token_a}"},
        json=_chat_body(session_id=sess_id),
    )
    assert res_a2.status_code == 200
