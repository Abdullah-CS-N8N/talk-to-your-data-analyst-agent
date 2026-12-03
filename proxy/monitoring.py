"""Live monitoring metrics aggregated from Supabase public.audit_log."""

from __future__ import annotations

import logging
import os
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import httpx

logger = logging.getLogger("nexora.monitoring")


class MonitoringUpstreamError(Exception):
    def __init__(self, message: str = "Failed to load monitoring data."):
        super().__init__(message)
        self.message = message


def _parse_dt(val: Any) -> Optional[datetime]:
    if not val or not isinstance(val, str):
        return None
    try:
        return datetime.fromisoformat(val.replace("Z", "+00:00"))
    except ValueError:
        return None


async def get_monitoring_snapshot(
    days_count: int = 7,
    transport: Optional[httpx.AsyncBaseTransport] = None,
) -> dict[str, Any]:
    """Fetch recent rows from public.audit_log and aggregate 7-day metrics."""
    supabase_url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    service_role_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    if not supabase_url or not service_role_key:
        raise MonitoringUpstreamError("Supabase configuration missing.")

    headers = {
        "apikey": service_role_key,
        "Authorization": f"Bearer {service_role_key}",
    }
    async with httpx.AsyncClient(transport=transport, timeout=15.0) as client:
        res = await client.get(
            f"{supabase_url}/rest/v1/audit_log",
            headers=headers,
            params={"select": "*", "order": "created_at.desc", "limit": "1000"},
        )
        if res.status_code >= 400:
            logger.error("Failed to query public.audit_log: status=%s body=%s", res.status_code, res.text)
            raise MonitoringUpstreamError("Failed to load audit_log from Supabase.")
        rows = res.json() if isinstance(res.json(), list) else []

    today = datetime.now(timezone.utc).date()
    day_keys = [(today - timedelta(days=i)) for i in range(days_count - 1, -1, -1)]
    buckets: dict[str, dict[str, Any]] = {
        d.isoformat(): {"label": d.strftime("%b %d"), "cost": 0.0, "completed": 0, "blocked": 0, "failed": 0}
        for d in day_keys
    }

    issues: list[dict[str, Any]] = []
    for row in rows:
        dt = _parse_dt(row.get("created_at") or row.get("timestamp"))
        status_raw = str(row.get("status") or "").lower()
        error_code = row.get("error_code")
        if not status_raw:
            status_raw = "failed" if error_code else "completed"

        is_blocked = status_raw == "blocked" or (error_code == "UNSAFE_REQUEST")
        is_failed = (not is_blocked) and (status_raw in {"failed", "error"} or bool(error_code))

        if dt is not None:
            d_key = dt.astimezone(timezone.utc).date().isoformat()
            if d_key in buckets:
                if is_blocked:
                    buckets[d_key]["blocked"] += 1
                elif is_failed:
                    buckets[d_key]["failed"] += 1
                else:
                    buckets[d_key]["completed"] += 1
                cost_val = row.get("cost_usd") or row.get("llm_cost_usd") or row.get("cost") or 0
                try:
                    buckets[d_key]["cost"] += float(cost_val or 0)
                except (TypeError, ValueError):
                    pass

        if (is_blocked or is_failed) and len(issues) < 20:
            dur = row.get("duration_ms") or row.get("latency_ms") or row.get("execution_time_ms") or 0
            try:
                dur_ms = int(float(dur or 0))
            except (TypeError, ValueError):
                dur_ms = 0
            issues.append(
                {
                    "time": dt.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M") if dt else "—",
                    "request_id": str(row.get("request_id") or row.get("id") or "—"),
                    "status": "blocked" if is_blocked else "failed",
                    "error_code": str(error_code or ("UNSAFE_REQUEST" if is_blocked else "UPSTREAM_ERROR")),
                    "duration_ms": dur_ms,
                }
            )

    ordered = [buckets[d.isoformat()] for d in day_keys]
    return {
        "days": [b["label"] for b in ordered],
        "dailyCost": [round(b["cost"], 4) for b in ordered],
        "completed": [b["completed"] for b in ordered],
        "blocked": [b["blocked"] for b in ordered],
        "failed": [b["failed"] for b in ordered],
        "issues": issues,
    }
