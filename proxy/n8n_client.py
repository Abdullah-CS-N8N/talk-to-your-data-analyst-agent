"""Async HTTP client for calling n8n WF-1 webhook with timeout and error mapping."""

import logging
import os
from typing import Optional

import httpx
from pydantic import ValidationError

from models import (
    ChatResponse,
    ErrorCode,
    InternalChatRequest,
    build_empty_failed_response,
)

logger = logging.getLogger("nexora.n8n")


async def call_n8n(
    payload: InternalChatRequest,
    transport: Optional[httpx.AsyncBaseTransport] = None,
) -> tuple[int, ChatResponse]:
    """POST InternalChatRequest to n8n WF-1 webhook and validate ChatResponse."""
    webhook_url = os.getenv("N8N_CHAT_WEBHOOK_URL", "").strip()
    webhook_secret = os.getenv("NEXORA_N8N_WEBHOOK_SECRET", "").strip()
    timeout_s = float(os.getenv("N8N_TIMEOUT_SECONDS", "60"))

    if not webhook_url or not webhook_secret:
        logger.error("n8n webhook URL or secret is not configured.")
        return 502, build_empty_failed_response(
            payload.request_id,
            payload.session_id,
            ErrorCode.UPSTREAM_ERROR,
            "The data analyst service is currently unavailable. Please try again later.",
        )

    try:
        async with httpx.AsyncClient(transport=transport, timeout=timeout_s) as client:
            res = await client.post(
                webhook_url,
                headers={
                    "Content-Type": "application/json",
                    "x-nexora-webhook-secret": webhook_secret,
                },
                json=payload.model_dump(mode="json"),
            )
    except httpx.TimeoutException:
        logger.warning("n8n request timed out after %ss.", timeout_s)
        return 504, build_empty_failed_response(
            payload.request_id,
            payload.session_id,
            ErrorCode.TIMEOUT,
            "Analysis query timed out after 60 seconds.",
        )
    except httpx.RequestError as exc:
        logger.error("n8n connection error: %s", type(exc).__name__)
        return 502, build_empty_failed_response(
            payload.request_id,
            payload.session_id,
            ErrorCode.UPSTREAM_ERROR,
            "The data analyst service is currently unavailable. Please try again later.",
        )

    if res.status_code in (401, 403) or res.status_code >= 500 or res.status_code >= 400:
        logger.error("n8n returned HTTP %s.", res.status_code)
        return 502, build_empty_failed_response(
            payload.request_id,
            payload.session_id,
            ErrorCode.UPSTREAM_ERROR,
            "The data analyst service is currently unavailable. Please try again later.",
        )

    try:
        raw = res.json()
        validated = ChatResponse(**raw)
    except (ValueError, ValidationError) as exc:
        logger.error("n8n returned invalid JSON or schema mismatch: %s", type(exc).__name__)
        return 502, build_empty_failed_response(
            payload.request_id,
            payload.session_id,
            ErrorCode.UPSTREAM_ERROR,
            "The data analyst service returned an unexpected response. Please try again later.",
        )

    if validated.request_id != payload.request_id or validated.session_id != payload.session_id:
        logger.error("n8n response request_id/session_id mismatch.")
        return 502, build_empty_failed_response(
            payload.request_id,
            payload.session_id,
            ErrorCode.UPSTREAM_ERROR,
            "The data analyst service returned an unexpected response. Please try again later.",
        )

    return 200, validated
