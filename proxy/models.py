"""Pydantic v2 models for NEXORA ChatRequest, InternalChatRequest, ChatResponse, and errors."""

from enum import Enum
from typing import Any, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class ErrorCode(str, Enum):
    UNAUTHORIZED = "UNAUTHORIZED"
    VALIDATION_ERROR = "VALIDATION_ERROR"
    RATE_LIMITED = "RATE_LIMITED"
    NOT_FOUND = "NOT_FOUND"
    UPSTREAM_ERROR = "UPSTREAM_ERROR"
    TIMEOUT = "TIMEOUT"


class ErrorDetail(BaseModel):
    code: ErrorCode
    message: str


class ErrorBody(BaseModel):
    error: ErrorDetail


class ChatRequest(BaseModel):
    request_id: UUID
    session_id: UUID
    question: str = Field(..., min_length=1, max_length=1000)
    locale: Literal["en", "ar"] = "en"
    timezone: str = "Africa/Cairo"
    channel: Literal["web", "slack"] = "web"


class InternalChatRequest(ChatRequest):
    user_id: str
    actor: str


class TableData(BaseModel):
    columns: list[str] = Field(default_factory=list)
    rows: list[dict[str, Any]] = Field(default_factory=list)


class ChatResponse(BaseModel):
    version_contract: Literal["1.3"] = "1.3"
    request_id: UUID
    session_id: UUID
    status: Literal["completed", "blocked", "failed"]
    intent: Literal["data", "definition", "unknown"]
    answer: str
    key_numbers: list[dict[str, Any]] = Field(default_factory=list)
    table: TableData = Field(default_factory=TableData)
    chart: Optional[dict[str, Any]] = None
    data_period: Optional[dict[str, Any]] = None
    source: Optional[str] = None
    sql: Optional[str] = None
    grounded: Optional[bool] = None
    citations: list[dict[str, Any]] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    execution: Optional[dict[str, Any]] = None
    error: Optional[ErrorDetail] = None


def build_empty_failed_response(
    request_id: UUID,
    session_id: UUID,
    code: ErrorCode,
    message: str,
) -> ChatResponse:
    """Build the empty failed ChatResponse envelope used for 502/504 upstream errors."""
    return ChatResponse(
        version_contract="1.3",
        request_id=request_id,
        session_id=session_id,
        status="failed",
        intent="data",
        answer="",
        key_numbers=[],
        table=TableData(columns=[], rows=[]),
        chart=None,
        data_period=None,
        source=None,
        sql=None,
        grounded=None,
        citations=[],
        warnings=[],
        execution=None,
        error=ErrorDetail(code=code, message=message),
    )
