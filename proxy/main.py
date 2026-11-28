"""FastAPI proxy application entrypoint, CORS configuration, and mock routes."""

import os

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from mock import get_mock_response
from models import ChatRequest, ChatResponse, ErrorBody, ErrorCode, ErrorDetail

app = FastAPI(title="NEXORA Proxy", version="0.1.0")

allowed_origin = os.getenv("ALLOWED_ORIGIN", "").strip()
allow_origins = [allowed_origin] if allowed_origin else []

app.add_middleware(
    CORSMiddleware,
    allow_origins=allow_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Return 400 VALIDATION_ERROR instead of FastAPI's default 422."""
    first_err = exc.errors()[0] if exc.errors() else {}
    loc = ".".join(str(part) for part in first_err.get("loc", []))
    msg = first_err.get("msg", "Invalid request body")
    detail = f"{loc}: {msg}" if loc else msg
    body = ErrorBody(
        error=ErrorDetail(code=ErrorCode.VALIDATION_ERROR, message=detail)
    )
    return JSONResponse(status_code=400, content=body.model_dump())


@app.get("/api/health")
async def health() -> dict[str, str]:
    """Health check endpoint returning status only."""
    return {"status": "ok"}


@app.post("/api/analyst/chat", response_model=ChatResponse)
async def analyst_chat(payload: ChatRequest):
    """Chat endpoint: returns mock when MOCK=true, else 503 placeholder."""
    if os.getenv("MOCK", "").lower() == "true":
        return get_mock_response(payload.request_id, payload.session_id)

    body = ErrorBody(
        error=ErrorDetail(
            code=ErrorCode.UPSTREAM_ERROR,
            message="not implemented yet",
        )
    )
    return JSONResponse(status_code=503, content=body.model_dump())
