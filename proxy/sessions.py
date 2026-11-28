"""Session ownership store backed by Supabase PostgREST (or in-memory when MOCK=true and SUPABASE_URL is empty)."""

import logging
import os
from typing import Optional
from uuid import UUID

import httpx

logger = logging.getLogger("nexora.sessions")


class SessionNotFoundError(Exception):
    """Raised when a session_id belongs to another user (404 without leaking existence)."""


class SessionStoreError(Exception):
    """Raised when Supabase PostgREST fails unexpectedly."""


class SessionStore:
    def __init__(self, transport: Optional[httpx.AsyncBaseTransport] = None):
        self._memory_owners: dict[str, str] = {}
        self._transport = transport

    async def ensure_owner(self, session_id: UUID, user_id: str, channel: str) -> None:
        supabase_url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
        service_role_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
        is_mock = os.getenv("MOCK", "").lower() == "true"

        if is_mock and not supabase_url:
            logger.warning("Using in-memory SessionStore (MOCK=true and SUPABASE_URL is empty).")
            sid = str(session_id)
            if sid not in self._memory_owners:
                self._memory_owners[sid] = user_id
            if self._memory_owners[sid] != user_id:
                raise SessionNotFoundError()
            return

        if not supabase_url or not service_role_key:
            raise SessionStoreError("Supabase configuration missing for SessionStore.")

        headers = {
            "apikey": service_role_key,
            "Authorization": f"Bearer {service_role_key}",
            "Content-Type": "application/json",
        }
        sid = str(session_id)

        async with httpx.AsyncClient(transport=self._transport, timeout=10.0) as client:
            insert_res = await client.post(
                f"{supabase_url}/rest/v1/chat_sessions",
                headers={**headers, "Prefer": "resolution=ignore-duplicates"},
                json={"session_id": sid, "owner_id": user_id, "channel": channel},
            )
            if insert_res.status_code >= 400:
                logger.error("chat_sessions insert failed: status=%s", insert_res.status_code)
                raise SessionStoreError("Failed to persist session.")

            get_res = await client.get(
                f"{supabase_url}/rest/v1/chat_sessions",
                headers=headers,
                params={"session_id": f"eq.{sid}", "select": "owner_id"},
            )
            if get_res.status_code >= 400:
                logger.error("chat_sessions select failed: status=%s", get_res.status_code)
                raise SessionStoreError("Failed to read session.")

            rows = get_res.json()
            if not rows or rows[0].get("owner_id") != user_id:
                raise SessionNotFoundError()
