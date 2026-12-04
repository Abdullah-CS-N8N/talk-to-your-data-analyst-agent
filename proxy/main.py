"""FastAPI proxy application entrypoint, CORS configuration, and routes."""

from contextlib import asynccontextmanager
import os
from typing import Optional

from fastapi import Depends, FastAPI, File, Form, Header, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse

from auth import AuthError, verify_bearer_token
from knowledge import (
    KnowledgeDuplicateError,
    KnowledgeNotFoundError,
    KnowledgeUpstreamError,
    KnowledgeValidationError,
    delete_document,
    get_document_signed_url,
    list_documents,
    upload_knowledge_pdf,
)
from mock import get_mock_response
from monitoring import MonitoringUpstreamError, get_monitoring_snapshot
from models import (
    ChatRequest,
    ChatResponse,
    ErrorBody,
    ErrorCode,
    ErrorDetail,
    InternalChatRequest,
    build_empty_failed_response,
)
from n8n_client import call_n8n
from ratelimit import RateLimitExceededError, SlidingWindowRateLimiter
from reports import (
    ReportAuthError,
    ReportNotFoundError,
    ReportRequest,
    ReportStorageError,
    ReportValidationError,
    get_report_html,
    list_reports,
    upload_report,
    verify_webhook_secret,
)
from sessions import SessionNotFoundError, SessionStore, SessionStoreError


def validate_startup_env() -> None:
    """Fail fast at startup when MOCK is not true and required env vars are missing."""
    if os.getenv("MOCK", "").lower() == "true":
        return

    required = [
        "SUPABASE_URL",
        "SUPABASE_SERVICE_ROLE_KEY",
        "REPORTS_BUCKET",
        "N8N_CHAT_WEBHOOK_URL",
        "NEXORA_N8N_WEBHOOK_SECRET",
        "ALLOWED_ORIGIN",
    ]
    missing = [name for name in required if not os.getenv(name, "").strip()]
    if not os.getenv("SUPABASE_JWT_SECRET", "").strip() and not os.getenv("SUPABASE_JWKS_URL", "").strip():
        missing.append("SUPABASE_JWT_SECRET or SUPABASE_JWKS_URL")

    if missing:
        raise RuntimeError(
            "Missing required environment variables for non-mock mode: " + ", ".join(missing)
        )


@asynccontextmanager
async def lifespan(app: FastAPI):
    validate_startup_env()
    yield


app = FastAPI(title="NEXORA Proxy", version="0.1.0", lifespan=lifespan)
session_store = SessionStore()
rate_limiter = SlidingWindowRateLimiter(max_requests=20, window_seconds=60)

allowed_origin = os.getenv("ALLOWED_ORIGIN", "").strip()
allow_origins = [o.strip() for o in allowed_origin.split(",") if o.strip()] if allowed_origin else []
if "http://localhost:5500" in allow_origins and "http://127.0.0.1:5500" not in allow_origins:
    allow_origins.append("http://127.0.0.1:5500")
elif "http://127.0.0.1:5500" in allow_origins and "http://localhost:5500" not in allow_origins:
    allow_origins.append("http://localhost:5500")

# Any localhost port is accepted only for local development, i.e. when ALLOWED_ORIGIN itself is a
# localhost origin. A deployed proxy with a real ALLOWED_ORIGIN accepts exactly that origin.
_local_dev = any(o.startswith(("http://localhost", "http://127.0.0.1")) for o in allow_origins)

app.add_middleware(
    CORSMiddleware,
    allow_origins=allow_origins,
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$" if _local_dev else None,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


def _error_response(
    status_code: int,
    code: ErrorCode,
    message: str,
    headers: Optional[dict[str, str]] = None,
) -> JSONResponse:
    body = ErrorBody(error=ErrorDetail(code=code, message=message))
    return JSONResponse(status_code=status_code, content=body.model_dump(), headers=headers)


@app.exception_handler(AuthError)
async def auth_exception_handler(request: Request, exc: AuthError) -> JSONResponse:
    return _error_response(401, ErrorCode.UNAUTHORIZED, exc.message)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Return 400 VALIDATION_ERROR instead of FastAPI's default 422, without echoing input."""
    first_err = exc.errors()[0] if exc.errors() else {}
    loc = ".".join(str(part) for part in first_err.get("loc", []))
    msg = first_err.get("msg", "Invalid request body")
    detail = f"{loc}: {msg}" if loc else msg
    return _error_response(400, ErrorCode.VALIDATION_ERROR, detail)


async def get_current_user(authorization: Optional[str] = Header(default=None)) -> str:
    return verify_bearer_token(authorization)


@app.get("/api/health")
async def health() -> dict[str, str]:
    """Health check endpoint returning status only."""
    return {"status": "ok"}


@app.post("/api/analyst/chat", response_model=ChatResponse)
async def analyst_chat(
    payload: ChatRequest,
    user_id: str = Depends(get_current_user),
):
    """Chat endpoint: JWT -> validation -> rate limit -> ownership -> mock/n8n."""
    try:
        rate_limiter.check(user_id)
    except RateLimitExceededError as exc:
        return _error_response(
            429,
            ErrorCode.RATE_LIMITED,
            str(exc),
            headers={"Retry-After": str(exc.retry_after)},
        )

    try:
        await session_store.ensure_owner(payload.session_id, user_id, payload.channel)
    except SessionNotFoundError:
        return _error_response(404, ErrorCode.NOT_FOUND, "Session not found.")
    except SessionStoreError:
        failed = build_empty_failed_response(
            payload.request_id,
            payload.session_id,
            ErrorCode.UPSTREAM_ERROR,
            "Unable to verify session ownership. Please try again later.",
        )
        return JSONResponse(status_code=502, content=failed.model_dump(mode="json"))

    internal_req = InternalChatRequest(
        **payload.model_dump(),
        user_id=user_id,
        actor=user_id,
    )

    if os.getenv("MOCK", "").lower() == "true":
        return get_mock_response(internal_req.request_id, internal_req.session_id)

    status_code, chat_resp = await call_n8n(internal_req)
    return JSONResponse(status_code=status_code, content=chat_resp.model_dump(mode="json"))


@app.post("/api/internal/reports", status_code=201)
async def internal_reports(
    payload: ReportRequest,
    x_nexora_webhook_secret: Optional[str] = Header(default=None),
):
    """Internal endpoint for WF-7 to upload weekly HTML digests to private Supabase Storage."""
    try:
        verify_webhook_secret(x_nexora_webhook_secret)
    except ReportAuthError:
        return _error_response(401, ErrorCode.UNAUTHORIZED, "Invalid internal webhook secret.")

    try:
        path = await upload_report(payload)
    except ReportValidationError as exc:
        return _error_response(400, ErrorCode.VALIDATION_ERROR, exc.message)
    except ReportStorageError:
        return _error_response(502, ErrorCode.UPSTREAM_ERROR, "Failed to persist report to storage.")

    return JSONResponse(status_code=201, content={"path": path})


@app.get("/api/reports")
async def get_reports(user_id: str = Depends(get_current_user)):
    """List weekly digest reports from private Supabase Storage."""
    try:
        items = await list_reports()
    except ReportStorageError:
        return _error_response(502, ErrorCode.UPSTREAM_ERROR, "Failed to list reports from storage.")
    return {"reports": items}


@app.get("/api/reports/{filename}")
async def get_report_content(filename: str, user_id: str = Depends(get_current_user)):
    """Fetch HTML content of a specific weekly digest report."""
    try:
        html = await get_report_html(filename)
    except ReportValidationError as exc:
        return _error_response(400, ErrorCode.VALIDATION_ERROR, exc.message)
    except ReportNotFoundError:
        return _error_response(404, ErrorCode.NOT_FOUND, "Report not found.")
    except ReportStorageError:
        return _error_response(502, ErrorCode.UPSTREAM_ERROR, "Failed to fetch report from storage.")
    return HTMLResponse(content=html, status_code=200)


@app.get("/api/knowledge/documents")
async def get_knowledge_documents(user_id: str = Depends(get_current_user)):
    """List the documents this user may see: shared ones and the user's own private ones."""
    try:
        docs = await list_documents(user_id)
    except KnowledgeUpstreamError as exc:
        return _error_response(502, ErrorCode.UPSTREAM_ERROR, exc.message)
    return {"documents": docs}


@app.post("/api/knowledge/upload", status_code=201)
async def upload_knowledge_document(
    file: UploadFile = File(...),
    visibility: Optional[str] = Form(default=None),
    user_id: str = Depends(get_current_user),
):
    """Upload a PDF (owner = JWT subject; visibility private by default), register it, and trigger WF-6."""
    data = await file.read()
    try:
        doc = await upload_knowledge_pdf(
            file.filename or "document.pdf", file.content_type, data, user_id, visibility
        )
    except KnowledgeValidationError as exc:
        return _error_response(400, ErrorCode.VALIDATION_ERROR, exc.message)
    except KnowledgeDuplicateError as exc:
        return _error_response(409, ErrorCode.VALIDATION_ERROR, exc.message)
    except KnowledgeUpstreamError as exc:
        return _error_response(502, ErrorCode.UPSTREAM_ERROR, exc.message)
    return JSONResponse(status_code=201, content={"document": doc})


@app.get("/api/knowledge/documents/{doc_id}/view")
async def view_knowledge_document(doc_id: str, user_id: str = Depends(get_current_user)):
    """Return a short-lived signed URL for a document the user may read (404 otherwise)."""
    try:
        url = await get_document_signed_url(doc_id, user_id)
    except KnowledgeNotFoundError:
        return _error_response(404, ErrorCode.NOT_FOUND, "Document not found.")
    except KnowledgeUpstreamError as exc:
        return _error_response(502, ErrorCode.UPSTREAM_ERROR, exc.message)
    return {"url": url}


@app.delete("/api/knowledge/documents/{doc_id}")
async def delete_knowledge_document(doc_id: str, user_id: str = Depends(get_current_user)):
    """Delete a document the user owns (404 for missing or not owned)."""
    try:
        result = await delete_document(doc_id, user_id)
    except KnowledgeNotFoundError:
        return _error_response(404, ErrorCode.NOT_FOUND, "Document not found.")
    except KnowledgeUpstreamError as exc:
        return _error_response(502, ErrorCode.UPSTREAM_ERROR, exc.message)
    return result


@app.get("/api/monitoring")
async def get_monitoring(user_id: str = Depends(get_current_user)):
    """Return 7-day monitoring metrics aggregated from public.audit_log."""
    try:
        return await get_monitoring_snapshot()
    except MonitoringUpstreamError as exc:
        return _error_response(502, ErrorCode.UPSTREAM_ERROR, exc.message)
