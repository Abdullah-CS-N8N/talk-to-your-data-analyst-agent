"""FastAPI proxy application entrypoint, CORS configuration, and routes."""

import os
from typing import Optional

from fastapi import Depends, FastAPI, Header, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from auth import AuthError, verify_bearer_token
from mock import get_mock_response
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
from sessions import SessionNotFoundError, SessionStore, SessionStoreError

app = FastAPI(title="NEXORA Proxy", version="0.1.0")
session_store = SessionStore()

allowed_origin = os.getenv("ALLOWED_ORIGIN", "").strip()
allow_origins = [allowed_origin] if allowed_origin else []

app.add_middleware(
    CORSMiddleware,
    allow_origins=allow_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)


def _error_response(status_code: int, code: ErrorCode, message: str) -> JSONResponse:
    body = ErrorBody(error=ErrorDetail(code=code, message=message))
    return JSONResponse(status_code=status_code, content=body.model_dump())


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
    """Chat endpoint: JWT -> validation -> ownership -> mock/n8n."""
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
