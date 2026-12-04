"""Monitoring metrics: only chat_request rows are requests, cost comes from usd_cost, days are Cairo days."""

import importlib
import time
from datetime import datetime, timezone

import httpx
import jwt
import pytest
from fastapi.testclient import TestClient

import monitoring

TEST_SECRET = "test-jwt-secret-32-chars-minimum!"
NOW = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)  # 14:00 in Cairo (UTC+2 in December)


def _row(created_at, event_type, status=None, **kw):
    return {"created_at": created_at, "event_type": event_type, "status": status, **kw}


ROWS = [
    _row("2026-12-04T09:00:00+00:00", "chat_request", "completed", duration_ms=1200, request_id="r1"),
    _row("2026-12-04T09:00:01+00:00", "llm_call", "completed", model="openai/gpt-oss-120b", usd_cost=None),
    _row("2026-12-04T09:00:02+00:00", "llm_call", "completed", model="gemini-embedding-001", usd_cost=0.002),
    _row("2026-12-04T09:00:03+00:00", "sql_exec", "completed", duration_ms=40),
    _row("2026-12-04T10:00:00+00:00", "chat_request", "blocked", error_code="UNSAFE_REQUEST", duration_ms=300, request_id="r2"),
    _row("2026-12-04T10:00:01+00:00", "sql_guard", "rejected", error_code="SQL_GUARD_REJECTED"),
    _row("2026-12-03T08:00:00+00:00", "chat_request", "failed", error_code="LLM_ERROR", duration_ms=5000, request_id="r3"),
    _row("2026-12-03T08:00:01+00:00", "escalated", "escalated"),
    _row("2026-12-03T08:00:02+00:00", "digest", "completed", model="gemini-3.5-flash-lite", usd_cost=None),
    _row("2026-12-03T08:00:03+00:00", "workflow_error", "failed"),
    _row("2026-12-03T08:00:04+00:00", "ingest", "completed", model="gemini-embedding-001", usd_cost=0.001),
    # 23:30 UTC on 2 Dec is 01:30 on 3 Dec in Cairo
    _row("2026-12-02T23:30:00+00:00", "chat_request", "completed", duration_ms=900, request_id="r4"),
    # outside the 7-day window
    _row("2026-11-20T10:00:00+00:00", "chat_request", "failed", request_id="old"),
]


def test_only_chat_request_rows_are_counted_as_requests():
    s = monitoring.summarize(ROWS, now=NOW)
    t = s["totals"]
    assert (t["requests"], t["completed"], t["blocked"], t["failed"]) == (4, 2, 1, 1)
    assert t["success_rate"] == 50.0


def test_other_events_are_not_requests():
    s = monitoring.summarize(ROWS, now=NOW)
    # llm_call x2, sql_exec, sql_guard, digest, workflow_error, ingest -> 7 non-request, non-escalation rows
    assert s["totals"]["other_events"] == 7


def test_days_are_cairo_days_and_escalations_separate():
    s = monitoring.summarize(ROWS, now=NOW)
    assert s["days"][-1] == "Dec 04" and s["days"][-2] == "Dec 03"
    assert s["completed"][-2] == 1  # the 23:30 UTC row belongs to 3 Dec (Cairo)
    assert s["failed"][-2] == 1
    assert s["escalations"][-2] == 1 and sum(s["escalations"]) == 1
    assert s["timezone"] == "Africa/Cairo" and s["currency"] == "USD"


def test_cost_uses_usd_cost_and_reports_unpriced_calls():
    s = monitoring.summarize(ROWS, now=NOW)
    assert s["dailyCost"][-1] == pytest.approx(0.002)
    assert s["dailyCost"][-2] == pytest.approx(0.001)
    assert s["totals"]["cost_usd"] == pytest.approx(0.003)
    assert s["totals"]["unpriced_llm_calls"] == 2  # gpt-oss-120b and flash-lite rows without a price


def test_recent_issues_are_blocked_or_failed_chat_requests_newest_first():
    s = monitoring.summarize(ROWS, now=NOW)
    assert [i["request_id"] for i in s["issues"]] == ["r2", "r3"]
    assert s["issues"][0]["error_code"] == "UNSAFE_REQUEST"


def test_issues_capped_at_20():
    rows = [_row(f"2026-12-04T0{i % 9}:{i:02d}:00+00:00", "chat_request", "failed", request_id=f"x{i}") for i in range(30)]
    assert len(monitoring.summarize(rows, now=NOW)["issues"]) == 20


def test_empty_dataset_gives_zeros_and_no_success_rate():
    s = monitoring.summarize([], now=NOW)
    assert s["completed"] == [0] * 7 and s["dailyCost"] == [0.0] * 7
    assert s["totals"]["success_rate"] is None and s["totals"]["p95_duration_ms"] is None
    assert s["issues"] == []


def test_p95_matches_percentile_cont():
    assert monitoring._p95([100, 200, 300, 400]) == 385  # percentile_cont(0.95)


# --- endpoint ---------------------------------------------------------------

def _token():
    now = int(time.time())
    return jwt.encode({"sub": "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa", "aud": "authenticated", "iat": now, "exp": now + 300},
                      TEST_SECRET, algorithm="HS256")


def _client(monkeypatch, handler):
    monkeypatch.setenv("MOCK", "true")
    monkeypatch.setenv("ALLOWED_ORIGIN", "http://localhost:5500")
    monkeypatch.setenv("SUPABASE_JWT_SECRET", TEST_SECRET)
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "test-service-role-key")
    import main
    importlib.reload(monitoring)
    importlib.reload(main)
    transport = httpx.MockTransport(handler)
    real = httpx.AsyncClient
    monkeypatch.setattr(monitoring.httpx, "AsyncClient", lambda *a, **kw: real(*a, **{**kw, "transport": transport}))
    return TestClient(main.app)


def test_endpoint_queries_only_needed_columns_and_window(monkeypatch):
    seen = []

    def handler(req):
        seen.append(dict(req.url.params))
        return httpx.Response(200, json=[])

    client = _client(monkeypatch, handler)
    res = client.get("/api/monitoring", headers={"Authorization": f"Bearer {_token()}"})
    assert res.status_code == 200 and res.json()["totals"]["requests"] == 0
    p = seen[0]
    assert p["select"] == monitoring.COLUMNS and "usd_cost" in p["select"]
    assert p["created_at"].startswith("gte.")


def test_endpoint_paginates(monkeypatch):
    calls = []

    def handler(req):
        offset = int(req.url.params["offset"])
        calls.append(offset)
        n = monitoring.PAGE_SIZE if offset == 0 else 3
        ts = datetime.now(timezone.utc).isoformat()
        return httpx.Response(200, json=[_row(ts, "chat_request", "completed")] * n)

    client = _client(monkeypatch, handler)
    res = client.get("/api/monitoring", headers={"Authorization": f"Bearer {_token()}"})
    assert calls == [0, monitoring.PAGE_SIZE]
    assert res.json()["totals"]["completed"] == monitoring.PAGE_SIZE + 3


def test_endpoint_upstream_error_is_502_without_fake_numbers(monkeypatch):
    client = _client(monkeypatch, lambda req: httpx.Response(500, json={"message": "boom"}))
    res = client.get("/api/monitoring", headers={"Authorization": f"Bearer {_token()}"})
    assert res.status_code == 502
    body = res.json()
    assert body["error"]["code"] == "UPSTREAM_ERROR" and "dailyCost" not in body


def test_endpoint_requires_jwt(monkeypatch):
    client = _client(monkeypatch, lambda req: httpx.Response(200, json=[]))
    assert client.get("/api/monitoring").status_code == 401
