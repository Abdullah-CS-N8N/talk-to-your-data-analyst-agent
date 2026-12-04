"""CORS: localhost origins are accepted only when ALLOWED_ORIGIN is itself a localhost (local development)."""

import importlib

from fastapi.testclient import TestClient

TEST_SECRET = "test-jwt-secret-32-chars-minimum!"


def _client(monkeypatch, allowed):
    monkeypatch.setenv("MOCK", "true")
    monkeypatch.setenv("ALLOWED_ORIGIN", allowed)
    monkeypatch.setenv("SUPABASE_JWT_SECRET", TEST_SECRET)
    import main
    importlib.reload(main)
    return TestClient(main.app)


def _preflight(client, origin):
    return client.options("/api/health", headers={"Origin": origin, "Access-Control-Request-Method": "GET"})


def test_deployed_origin_does_not_accept_localhost(monkeypatch):
    client = _client(monkeypatch, "https://nexora.example.com")
    assert _preflight(client, "https://nexora.example.com").headers.get("access-control-allow-origin") == "https://nexora.example.com"
    assert _preflight(client, "http://localhost:3000").headers.get("access-control-allow-origin") is None


def test_local_dev_accepts_other_localhost_ports(monkeypatch):
    client = _client(monkeypatch, "http://localhost:5500")
    assert _preflight(client, "http://localhost:5502").headers.get("access-control-allow-origin") == "http://localhost:5502"
