"""Tests for n8n_client: 502/504 full failed ChatResponse and valid pass-through."""

from uuid import uuid4

import httpx
import pytest

from mock import get_mock_response
from models import ChatResponse, ErrorCode, InternalChatRequest
from n8n_client import call_n8n


def _internal_req():
    return InternalChatRequest(
        request_id=uuid4(),
        session_id=uuid4(),
        question="Total revenue?",
        locale="en",
        user_id="user-a",
        actor="user-a",
    )


@pytest.mark.anyio
async def test_n8n_unreachable_returns_502(monkeypatch):
    monkeypatch.setenv("N8N_CHAT_WEBHOOK_URL", "https://n8n.example.com/webhook")
    monkeypatch.setenv("NEXORA_N8N_WEBHOOK_SECRET", "secret")

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    req = _internal_req()
    status, resp = await call_n8n(req, transport=httpx.MockTransport(handler))
    assert status == 502
    assert isinstance(resp, ChatResponse)
    assert resp.status == "failed"
    assert resp.error.code == ErrorCode.UPSTREAM_ERROR


@pytest.mark.anyio
async def test_n8n_timeout_returns_504(monkeypatch):
    monkeypatch.setenv("N8N_CHAT_WEBHOOK_URL", "https://n8n.example.com/webhook")
    monkeypatch.setenv("NEXORA_N8N_WEBHOOK_SECRET", "secret")

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=request)

    req = _internal_req()
    status, resp = await call_n8n(req, transport=httpx.MockTransport(handler))
    assert status == 504
    assert resp.status == "failed"
    assert resp.error.code == ErrorCode.TIMEOUT


@pytest.mark.anyio
async def test_n8n_401_returns_502(monkeypatch):
    monkeypatch.setenv("N8N_CHAT_WEBHOOK_URL", "https://n8n.example.com/webhook")
    monkeypatch.setenv("NEXORA_N8N_WEBHOOK_SECRET", "secret")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": "unauthorized"})

    req = _internal_req()
    status, resp = await call_n8n(req, transport=httpx.MockTransport(handler))
    assert status == 502
    assert resp.status == "failed"
    assert resp.error.code == ErrorCode.UPSTREAM_ERROR


@pytest.mark.anyio
async def test_n8n_invalid_body_returns_502(monkeypatch):
    monkeypatch.setenv("N8N_CHAT_WEBHOOK_URL", "https://n8n.example.com/webhook")
    monkeypatch.setenv("NEXORA_N8N_WEBHOOK_SECRET", "secret")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"unexpected": "shape"})

    req = _internal_req()
    status, resp = await call_n8n(req, transport=httpx.MockTransport(handler))
    assert status == 502
    assert resp.status == "failed"
    assert resp.error.code == ErrorCode.UPSTREAM_ERROR


@pytest.mark.anyio
async def test_n8n_mismatched_ids_returns_502(monkeypatch):
    monkeypatch.setenv("N8N_CHAT_WEBHOOK_URL", "https://n8n.example.com/webhook")
    monkeypatch.setenv("NEXORA_N8N_WEBHOOK_SECRET", "secret")

    def handler(request: httpx.Request) -> httpx.Response:
        wrong = get_mock_response(uuid4(), uuid4())
        return httpx.Response(200, json=wrong.model_dump(mode="json"))

    req = _internal_req()
    status, resp = await call_n8n(req, transport=httpx.MockTransport(handler))
    assert status == 502
    assert resp.status == "failed"
    assert resp.error.code == ErrorCode.UPSTREAM_ERROR


@pytest.mark.anyio
async def test_n8n_valid_reply_passes_through(monkeypatch):
    monkeypatch.setenv("N8N_CHAT_WEBHOOK_URL", "https://n8n.example.com/webhook")
    monkeypatch.setenv("NEXORA_N8N_WEBHOOK_SECRET", "secret")

    req = _internal_req()
    expected = get_mock_response(req.request_id, req.session_id)

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers.get("x-nexora-webhook-secret") == "secret"
        return httpx.Response(200, json=expected.model_dump(mode="json"))

    status, resp = await call_n8n(req, transport=httpx.MockTransport(handler))
    assert status == 200
    assert resp.status == "completed"
    assert resp.request_id == req.request_id
    assert resp.session_id == req.session_id
