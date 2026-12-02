"""Internal reports handler for POST /api/internal/reports (WF-7 -> Supabase Storage)."""

import hmac
import logging
import os
import re
from typing import Optional

import httpx
from pydantic import BaseModel

logger = logging.getLogger("nexora.reports")

FILENAME_RE = re.compile(r"^\d{4}-\d{2}-\d{2}(?:_[A-Za-z0-9-]+)?_digest\.html$")
MAX_HTML_BYTES = 1024 * 1024  # 1 MB


class ReportRequest(BaseModel):
    filename: str
    html: str


class ReportAuthError(Exception):
    pass


class ReportValidationError(Exception):
    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class ReportStorageError(Exception):
    pass


class ReportNotFoundError(Exception):
    pass


def verify_webhook_secret(provided: Optional[str]) -> None:
    expected = os.getenv("NEXORA_N8N_WEBHOOK_SECRET", "").strip()
    if not provided or not expected or not hmac.compare_digest(provided, expected):
        raise ReportAuthError()


async def upload_report(
    payload: ReportRequest,
    transport: Optional[httpx.AsyncBaseTransport] = None,
) -> str:
    if not FILENAME_RE.match(payload.filename):
        raise ReportValidationError("Invalid filename format. Expected YYYY-MM-DD_digest.html.")

    html_bytes = payload.html.encode("utf-8")
    if len(html_bytes) > MAX_HTML_BYTES:
        raise ReportValidationError("Report HTML exceeds 1 MB limit.")

    bucket = os.getenv("REPORTS_BUCKET", "").strip()
    supabase_url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    service_role_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()

    if not bucket or not supabase_url or not service_role_key:
        logger.error("Missing storage configuration for reports upload.")
        raise ReportStorageError()

    url = f"{supabase_url}/storage/v1/object/{bucket}/{payload.filename}"
    headers = {
        "apikey": service_role_key,
        "Authorization": f"Bearer {service_role_key}",
        "Content-Type": "text/html; charset=utf-8",
        "x-upsert": "true",
    }

    try:
        async with httpx.AsyncClient(transport=transport, timeout=15.0) as client:
            res = await client.post(url, headers=headers, content=html_bytes)
    except httpx.RequestError as exc:
        logger.error("Supabase Storage connection error: %s", type(exc).__name__)
        raise ReportStorageError()

    if res.status_code >= 400:
        logger.error("Supabase Storage upload failed: status=%s", res.status_code)
        raise ReportStorageError()

    return f"{bucket}/{payload.filename}"


async def list_reports(
    transport: Optional[httpx.AsyncBaseTransport] = None,
) -> list[dict[str, str]]:
    bucket = os.getenv("REPORTS_BUCKET", "").strip()
    supabase_url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    service_role_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()

    if not bucket or not supabase_url or not service_role_key:
        logger.error("Missing storage configuration for listing reports.")
        raise ReportStorageError()

    url = f"{supabase_url}/storage/v1/object/list/{bucket}"
    headers = {
        "apikey": service_role_key,
        "Authorization": f"Bearer {service_role_key}",
        "Content-Type": "application/json",
    }

    try:
        async with httpx.AsyncClient(transport=transport, timeout=15.0) as client:
            res = await client.post(url, headers=headers, json={"prefix": "", "limit": 100})
    except httpx.RequestError as exc:
        logger.error("Supabase Storage list error: %s", type(exc).__name__)
        raise ReportStorageError()

    if res.status_code >= 400:
        logger.error("Supabase Storage list failed: status=%s", res.status_code)
        raise ReportStorageError()

    items = res.json() if isinstance(res.json(), list) else []
    reports = []
    for item in items:
        name = item.get("name", "")
        if FILENAME_RE.match(name):
            reports.append({
                "filename": name,
                "date": name[:10],
            })
    reports.sort(key=lambda r: r["date"], reverse=True)
    return reports


async def get_report_html(
    filename: str,
    transport: Optional[httpx.AsyncBaseTransport] = None,
) -> str:
    if not FILENAME_RE.match(filename):
        raise ReportValidationError("Invalid filename format. Expected YYYY-MM-DD_digest.html.")

    bucket = os.getenv("REPORTS_BUCKET", "").strip()
    supabase_url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    service_role_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()

    if not bucket or not supabase_url or not service_role_key:
        logger.error("Missing storage configuration for fetching report.")
        raise ReportStorageError()

    url = f"{supabase_url}/storage/v1/object/{bucket}/{filename}"
    headers = {
        "apikey": service_role_key,
        "Authorization": f"Bearer {service_role_key}",
    }

    try:
        async with httpx.AsyncClient(transport=transport, timeout=15.0) as client:
            res = await client.get(url, headers=headers)
    except httpx.RequestError as exc:
        logger.error("Supabase Storage fetch error: %s", type(exc).__name__)
        raise ReportStorageError()

    if res.status_code == 404:
        raise ReportNotFoundError()
    if res.status_code >= 400:
        logger.error("Supabase Storage fetch failed: status=%s", res.status_code)
        raise ReportStorageError()

    return res.text
