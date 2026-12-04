"""Monitoring metrics for the Monitoring page, computed from public.audit_log.

Why not the ops views directly: ops.v_daily_cost / ops.v_daily_health / ops.v_recent_issues live in the
`ops` schema, which must stay out of Supabase's exposed Data API schemas (db/README.md), and the proxy has
no direct Postgres connection. This module therefore reads public.audit_log through PostgREST (service role,
server side only) and applies EXACTLY the rules of those views (db/migrations/005_views.sql):

- requests / completed / blocked / failed: only rows with event_type = 'chat_request' (WF-1 writes one per
  request, when it ends). llm_call, sql_exec, sql_guard, ingest, digest, workflow_error and escalated rows are
  NOT requests.
- escalations: rows with event_type = 'escalated' (WF-1 human escalation, WF-8 repeated failures and
  threshold alerts).
- cost: SUM(usd_cost) over rows with a model (like ops.v_daily_cost). usd_cost is filled by the audit_log
  trigger from ops.model_prices; a row whose model has no price keeps usd_cost NULL and is counted in
  `unpriced_llm_calls`, so the page never shows a missing price as a real zero.
- recent issues: the newest 20 chat_request rows with status blocked or failed (like ops.v_recent_issues).
- days: calendar days in Africa/Cairo.
"""

from __future__ import annotations

import logging
import math
import os
from datetime import datetime, time, timedelta, timezone
from typing import Any, Optional

import httpx

logger = logging.getLogger("nexora.monitoring")

try:  # Linux and macOS ship the tz database; on Windows install the `tzdata` package.
    from zoneinfo import ZoneInfo

    CAIRO = ZoneInfo("Africa/Cairo")
except Exception:  # pragma: no cover - fallback only when no tz database is installed
    CAIRO = timezone(timedelta(hours=2))

PAGE_SIZE = 1000
MAX_PAGES = 50  # at most 50,000 audit rows per 7-day window
COLUMNS = "created_at,event_type,status,error_code,duration_ms,request_id,model,usd_cost"


class MonitoringUpstreamError(Exception):
    def __init__(self, message: str = "Failed to load monitoring data."):
        super().__init__(message)
        self.message = message


def _parse_dt(val: Any) -> Optional[datetime]:
    if not val or not isinstance(val, str):
        return None
    try:
        dt = datetime.fromisoformat(val.replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _num(val: Any) -> Optional[float]:
    try:
        n = float(val)
    except (TypeError, ValueError):
        return None
    return n if math.isfinite(n) else None


def _p95(values: list[int]) -> Optional[int]:
    """Continuous 95th percentile, same method as percentile_cont(0.95)."""
    if not values:
        return None
    s = sorted(values)
    k = (len(s) - 1) * 0.95
    lo, hi = math.floor(k), math.ceil(k)
    return int(round(s[lo] + (s[hi] - s[lo]) * (k - lo)))


def summarize(rows: list[dict[str, Any]], days_count: int = 7, now: Optional[datetime] = None) -> dict[str, Any]:
    """Aggregate audit_log rows into the Monitoring page payload (pure function, tested directly)."""
    now = now or datetime.now(timezone.utc)
    today = now.astimezone(CAIRO).date()
    day_keys = [today - timedelta(days=i) for i in range(days_count - 1, -1, -1)]
    buckets: dict[Any, dict[str, Any]] = {
        d: {"cost": 0.0, "completed": 0, "blocked": 0, "failed": 0, "escalations": 0} for d in day_keys
    }
    durations: list[int] = []
    issues: list[dict[str, Any]] = []
    unpriced = 0
    total_cost = 0.0
    other_events = 0

    for row in sorted(rows, key=lambda r: str(r.get("created_at") or ""), reverse=True):
        dt = _parse_dt(row.get("created_at"))
        if dt is None:
            continue
        day = dt.astimezone(CAIRO).date()
        if day not in buckets:
            continue
        b = buckets[day]
        event = row.get("event_type")
        status = row.get("status")

        if row.get("model"):
            cost = _num(row.get("usd_cost"))
            if cost is None:
                unpriced += 1
            else:
                b["cost"] += cost
                total_cost += cost

        if event == "chat_request":
            if status in ("completed", "blocked", "failed"):
                b[status] += 1
            dur = _num(row.get("duration_ms"))
            if dur is not None:
                durations.append(int(dur))
            if status in ("blocked", "failed") and len(issues) < 20:
                issues.append(
                    {
                        "time": dt.astimezone(CAIRO).strftime("%Y-%m-%d %H:%M"),
                        "request_id": str(row.get("request_id") or "—"),
                        "status": status,
                        "error_code": str(row.get("error_code") or "—"),
                        "duration_ms": int(dur) if dur is not None else 0,
                    }
                )
        elif event == "escalated":
            b["escalations"] += 1
        else:
            other_events += 1

    ordered = [buckets[d] for d in day_keys]
    completed = sum(b["completed"] for b in ordered)
    blocked = sum(b["blocked"] for b in ordered)
    failed = sum(b["failed"] for b in ordered)
    requests = completed + blocked + failed
    return {
        "days": [d.strftime("%b %d") for d in day_keys],
        "dailyCost": [round(b["cost"], 6) for b in ordered],
        "completed": [b["completed"] for b in ordered],
        "blocked": [b["blocked"] for b in ordered],
        "failed": [b["failed"] for b in ordered],
        "escalations": [b["escalations"] for b in ordered],
        "issues": issues,
        "totals": {
            "requests": requests,
            "completed": completed,
            "blocked": blocked,
            "failed": failed,
            "success_rate": round(completed / requests * 100, 1) if requests else None,
            "p95_duration_ms": _p95(durations),
            "cost_usd": round(total_cost, 6),
            "unpriced_llm_calls": unpriced,
            "other_events": other_events,
        },
        "timezone": "Africa/Cairo",
        "currency": "USD",
        "source": "public.audit_log",
    }


async def get_monitoring_snapshot(
    days_count: int = 7,
    transport: Optional[httpx.AsyncBaseTransport] = None,
    now: Optional[datetime] = None,
) -> dict[str, Any]:
    """Fetch the last `days_count` Cairo days of public.audit_log and aggregate them."""
    supabase_url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    service_role_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    if not supabase_url or not service_role_key:
        raise MonitoringUpstreamError("Supabase configuration missing.")

    now = now or datetime.now(timezone.utc)
    first_day = now.astimezone(CAIRO).date() - timedelta(days=days_count - 1)
    since = datetime.combine(first_day, time.min, tzinfo=CAIRO).astimezone(timezone.utc)

    headers = {"apikey": service_role_key, "Authorization": f"Bearer {service_role_key}"}
    rows: list[dict[str, Any]] = []
    async with httpx.AsyncClient(transport=transport, timeout=15.0) as client:
        for page in range(MAX_PAGES):
            res = await client.get(
                f"{supabase_url}/rest/v1/audit_log",
                headers=headers,
                params={
                    "select": COLUMNS,
                    "created_at": f"gte.{since.isoformat()}",
                    "order": "created_at.desc",
                    "limit": str(PAGE_SIZE),
                    "offset": str(page * PAGE_SIZE),
                },
            )
            if res.status_code >= 400:
                logger.error("Failed to query public.audit_log: status=%s", res.status_code)
                raise MonitoringUpstreamError("Failed to load audit_log from Supabase.")
            batch = res.json() if isinstance(res.json(), list) else []
            rows.extend(r for r in batch if isinstance(r, dict))
            if len(batch) < PAGE_SIZE:
                break
        else:
            logger.warning("Monitoring window exceeds %s rows; older rows ignored.", PAGE_SIZE * MAX_PAGES)

    return summarize(rows, days_count=days_count, now=now)
