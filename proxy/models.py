"""Pydantic v2 models for NEXORA ChatRequest, InternalChatRequest, ChatResponse, and errors.

Aligned with API Contracts v1.4.2 (Appendix A.1 / A.2 / B.1). The response field name stays
`version_contract` and its value stays "1.3" (the Chat response shape did not change).
"""

from enum import Enum
from typing import Any, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class ErrorCode(str, Enum):
    # Proxy-generated (HTTP errors / upstream failures)
    VALIDATION_ERROR = "VALIDATION_ERROR"
    NOT_FOUND = "NOT_FOUND"
    UNAUTHORIZED = "UNAUTHORIZED"
    RATE_LIMITED = "RATE_LIMITED"
    UPSTREAM_ERROR = "UPSTREAM_ERROR"
    TIMEOUT = "TIMEOUT"
    # Workflow-generated (WF-1 .. WF-5 inside a 200 ChatResponse envelope)
    UNSAFE_REQUEST = "UNSAFE_REQUEST"
    OUT_OF_SCOPE = "OUT_OF_SCOPE"
    SQL_GUARD_REJECTED = "SQL_GUARD_REJECTED"
    DATABASE_ERROR = "DATABASE_ERROR"
    LLM_ERROR = "LLM_ERROR"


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

    @field_validator("question")
    @classmethod
    def question_not_blank(cls, v: str) -> str:
        # A whitespace-only question would be rejected by n8n (400) and surface as 502.
        if not v.strip():
            raise ValueError("question must not be blank")
        return v


class InternalChatRequest(ChatRequest):
    user_id: str
    actor: str


class ColumnDef(BaseModel):
    key: str
    label: str
    type: Literal["string", "number", "date", "boolean"]


class TableData(BaseModel):
    columns: list[ColumnDef] = Field(default_factory=list)
    rows: list[dict[str, Any]] = Field(default_factory=list)


class ChatResponse(BaseModel):
    version_contract: Literal["1.3"] = "1.3"
    request_id: UUID
    session_id: UUID
    status: Literal["completed", "blocked", "failed"]
    intent: Literal["data", "definition", "out_of_scope", "unsafe"]
    answer: str
    key_numbers: list[dict[str, Any]] = Field(default_factory=list)
    table: TableData = Field(default_factory=TableData)
    chart: Optional[dict[str, Any]] = None
    sql: Optional[str] = None
    data_period: Optional[dict[str, Any]] = None
    source: list[str] = Field(default_factory=list)
    citations: list[dict[str, Any]] = Field(default_factory=list)
    grounded: Optional[bool] = None
    warnings: list[str] = Field(default_factory=list)
    error: Optional[ErrorDetail] = None
    execution: Optional[dict[str, Any]] = None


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
        sql=None,
        data_period=None,
        source=[],
        citations=[],
        grounded=None,
        warnings=[],
        error=ErrorDetail(code=code, message=message),
        execution=None,
    )
