"""Knowledge base PDF upload and document listing (Supabase Storage + public.documents + n8n WF-6)."""

import hashlib
import logging
import os
import re
from typing import Any, Optional

import httpx

logger = logging.getLogger("nexora.knowledge")

# Must match public.documents.file_size CHECK (<= 15,728,640 bytes) in db/migrations/003_app_tables.sql.
MAX_PDF_BYTES = 15 * 1024 * 1024  # 15 MB

ALLOWED_VISIBILITY = ("private", "shared")
DEFAULT_VISIBILITY = "private"  # same default as public.documents.visibility

# Columns returned to the browser. uploaded_by is used only to compute owned_by_me and is never returned.
_LIST_COLUMNS = "id,filename,visibility,status,chunk_count,uploaded_by,uploaded_at,indexed_at,error_code"

_UUID_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")


class KnowledgeValidationError(Exception):
    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class KnowledgeDuplicateError(Exception):
    def __init__(self, message: str = "This PDF is already uploaded and indexed."):
        super().__init__(message)
        self.message = message


class KnowledgeUpstreamError(Exception):
    def __init__(self, message: str = "Knowledge service error."):
        super().__init__(message)
        self.message = message


class KnowledgeNotFoundError(Exception):
    def __init__(self, message: str = "Document not found."):
        super().__init__(message)
        self.message = message


def _is_uuid(value: Optional[str]) -> bool:
    return isinstance(value, str) and bool(_UUID_RE.match(value))


def can_read(doc: dict[str, Any], user_id: str) -> bool:
    """Shared documents are readable by every signed-in user; private ones only by their owner.

    A record with missing or invalid ownership metadata is treated as not owned by anyone,
    so it is readable only if it is explicitly shared.
    """
    if doc.get("visibility") == "shared":
        return True
    owner = doc.get("uploaded_by")
    return bool(owner) and _is_uuid(user_id) and str(owner) == user_id


def can_delete(doc: dict[str, Any], user_id: str) -> bool:
    """Only the owner may delete a document, shared or private."""
    owner = doc.get("uploaded_by")
    return bool(owner) and _is_uuid(user_id) and str(owner) == user_id


def _safe_filename(name: str) -> str:
    base = os.path.basename(name or "document.pdf")
    return re.sub(r"[^A-Za-z0-9._-]", "_", base)


async def list_documents(
    user_id: str,
    transport: Optional[httpx.AsyncBaseTransport] = None,
) -> list[dict[str, Any]]:
    """Documents the user may see: shared ones plus the user's own private ones.

    The filter is built here from the verified JWT subject only; nothing from the request
    is added to it. The proxy uses the service role (RLS is bypassed), so this filter IS
    the authorization check.
    """
    supabase_url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    service_role_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    if not supabase_url or not service_role_key:
        raise KnowledgeUpstreamError("Supabase configuration missing.")

    if _is_uuid(user_id):
        visibility_filter = f"(visibility.eq.shared,uploaded_by.eq.{user_id})"
    else:
        # Not a Supabase user id: never build a filter from it; show shared documents only.
        visibility_filter = "(visibility.eq.shared)"

    headers = {
        "apikey": service_role_key,
        "Authorization": f"Bearer {service_role_key}",
    }
    async with httpx.AsyncClient(transport=transport, timeout=15.0) as client:
        res = await client.get(
            f"{supabase_url}/rest/v1/documents",
            headers=headers,
            params={"select": _LIST_COLUMNS, "or": visibility_filter, "order": "uploaded_at.desc"},
        )
        if res.status_code >= 400:
            logger.error("Failed to list public.documents: status=%s", res.status_code)
            raise KnowledgeUpstreamError("Failed to load documents.")
        rows = res.json() if isinstance(res.json(), list) else []
        # Defence in depth: apply the same rule in code in case the filter was not applied upstream.
        docs = [d for d in rows if isinstance(d, dict) and can_read(d, user_id)]

        chunk_counts: dict[str, int] = {}
        ids = [str(d.get("id")) for d in docs if _is_uuid(str(d.get("id") or ""))]
        if ids:
            try:
                chunks_res = await client.get(
                    f"{supabase_url}/rest/v1/document_chunks",
                    headers=headers,
                    params={"select": "document_id", "document_id": f"in.({','.join(ids)})"},
                )
                if chunks_res.status_code < 400 and isinstance(chunks_res.json(), list):
                    for row in chunks_res.json():
                        did = str(row.get("document_id") or "")
                        if did:
                            chunk_counts[did] = chunk_counts.get(did, 0) + 1
            except Exception:
                pass

    result = []
    for doc in docs:
        did = str(doc.get("id") or "")
        item = {k: v for k, v in doc.items() if k != "uploaded_by"}
        item["owned_by_me"] = can_delete(doc, user_id)
        if did in chunk_counts:
            item["chunks_count"] = chunk_counts[did]
        result.append(item)
    return result


async def _get_document(
    client: httpx.AsyncClient, supabase_url: str, headers: dict[str, str], doc_id: str
) -> Optional[dict[str, Any]]:
    """Load one document record by id (a trusted DB record). None if absent or the id is not a UUID."""
    if not _is_uuid(doc_id):
        return None
    res = await client.get(
        f"{supabase_url}/rest/v1/documents",
        headers=headers,
        params={"id": f"eq.{doc_id}", "select": "id,filename,bucket,storage_path,checksum,visibility,uploaded_by"},
    )
    if res.status_code >= 400:
        logger.error("Document lookup failed: status=%s", res.status_code)
        raise KnowledgeUpstreamError("Failed to look up document.")
    rows = res.json() if isinstance(res.json(), list) else []
    return rows[0] if rows else None


async def upload_knowledge_pdf(
    filename: str,
    content_type: Optional[str],
    data: bytes,
    user_id: str,
    visibility: Optional[str] = None,
    transport: Optional[httpx.AsyncBaseTransport] = None,
) -> dict[str, Any]:
    safe_name = _safe_filename(filename)
    vis = (visibility or DEFAULT_VISIBILITY).strip().lower()
    if vis not in ALLOWED_VISIBILITY:
        raise KnowledgeValidationError("visibility must be 'private' or 'shared'.")
    if not _is_uuid(user_id):
        # documents.uploaded_by is a NOT NULL uuid: refuse instead of inventing an owner.
        raise KnowledgeValidationError("Uploads need a signed-in Supabase user.")
    if not safe_name.lower().endswith(".pdf") or (content_type and content_type != "application/pdf"):
        raise KnowledgeValidationError("Only PDF files (application/pdf) are allowed.")
    if not data or len(data) > MAX_PDF_BYTES:
        raise KnowledgeValidationError("PDF file must be between 1 byte and 15 MB.")

    checksum = hashlib.sha256(data).hexdigest()

    supabase_url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    service_role_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    bucket = os.getenv("DOCUMENTS_BUCKET", "").strip()
    wf6_url = os.getenv("N8N_WF6_WEBHOOK_URL", "").strip()
    wf6_secret = os.getenv("NEXORA_N8N_WEBHOOK_SECRET", "").strip()

    if not supabase_url or not service_role_key or not bucket or not wf6_url or not wf6_secret:
        logger.error("Missing knowledge upload configuration.")
        raise KnowledgeUpstreamError("Knowledge upload configuration is incomplete.")

    rest_headers = {
        "apikey": service_role_key,
        "Authorization": f"Bearer {service_role_key}",
        "Content-Type": "application/json",
    }

    async with httpx.AsyncClient(transport=transport, timeout=20.0) as client:
        # 1. Same user + same checksum + indexed -> duplicate (contract 5.4; unique index
        #    documents_owner_checksum_indexed_uq). Other users' files are not checked, so an
        #    upload never reveals that someone else holds the same file.
        dup_res = await client.get(
            f"{supabase_url}/rest/v1/documents",
            headers=rest_headers,
            params={
                "checksum": f"eq.{checksum}",
                "status": "eq.indexed",
                "uploaded_by": f"eq.{user_id}",
                "select": "id",
            },
        )
        if dup_res.status_code >= 400:
            raise KnowledgeUpstreamError("Failed to check existing documents.")
        if dup_res.json():
            raise KnowledgeDuplicateError()

        # 2. Upload PDF to Supabase Storage
        storage_path = f"{checksum[:12]}_{safe_name}"
        up_res = await client.post(
            f"{supabase_url}/storage/v1/object/{bucket}/{storage_path}",
            headers={
                "apikey": service_role_key,
                "Authorization": f"Bearer {service_role_key}",
                "Content-Type": "application/pdf",
                "x-upsert": "true",
            },
            content=data,
        )
        if up_res.status_code >= 400:
            logger.error("Storage upload failed: status=%s", up_res.status_code)
            raise KnowledgeUpstreamError("Failed to upload PDF to storage.")

        # 3. Insert row into public.documents
        insert_payload: dict[str, Any] = {
            "filename": safe_name,
            "bucket": bucket,
            "storage_path": storage_path,
            "mime_type": "application/pdf",
            "file_size": len(data),
            "checksum": checksum,
            "status": "uploaded",
            "visibility": vis,
            "uploaded_by": user_id,
        }

        ins_res = await client.post(
            f"{supabase_url}/rest/v1/documents",
            headers={**rest_headers, "Prefer": "return=representation"},
            json=insert_payload,
        )
        if ins_res.status_code >= 400 or not ins_res.json():
            logger.error("Insert into public.documents failed: status=%s", ins_res.status_code)
            raise KnowledgeUpstreamError("Failed to register document.")
        doc = ins_res.json()[0]
        doc_id = str(doc["id"])

        # 4. Generate 15-minute (900s) signed URL
        sign_res = await client.post(
            f"{supabase_url}/storage/v1/object/sign/{bucket}/{storage_path}",
            headers=rest_headers,
            json={"expiresIn": 900},
        )
        if sign_res.status_code >= 400:
            logger.error("Signed URL generation failed: status=%s", sign_res.status_code)
            raise KnowledgeUpstreamError("Failed to prepare the document for indexing.")
        signed_path = sign_res.json().get("signedURL") or sign_res.json().get("signedUrl") or ""
        signed_url = signed_path if signed_path.startswith("http") else f"{supabase_url}/storage/v1{signed_path}"

        # 5. Trigger n8n WF-6 webhook
        wf_res = await client.post(
            wf6_url,
            headers={
                "Content-Type": "application/json",
                "x-nexora-webhook-secret": wf6_secret,
            },
            json={
                "document_id": doc_id,
                "bucket": bucket,
                "path": storage_path,
                "signed_url": signed_url,
                "filename": safe_name,
                "checksum": checksum,
                "user_id": user_id,
            },
        )
        if wf_res.status_code >= 400:
            logger.error("WF-6 webhook failed: status=%s", wf_res.status_code)
            raise KnowledgeUpstreamError("Failed to trigger document indexing.")

    return doc


async def get_document_signed_url(
    doc_id: str,
    user_id: str,
    transport: Optional[httpx.AsyncBaseTransport] = None,
) -> str:
    """Short-lived signed URL for a document the user may read.

    The storage path comes from the trusted documents record, never from the request.
    A document that does not exist and one the user may not read raise the same
    KnowledgeNotFoundError, so another user's private document cannot be detected.
    """
    supabase_url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    service_role_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    default_bucket = os.getenv("DOCUMENTS_BUCKET", "").strip()
    if not supabase_url or not service_role_key or not default_bucket:
        raise KnowledgeUpstreamError("Knowledge storage configuration is incomplete.")

    headers = {
        "apikey": service_role_key,
        "Authorization": f"Bearer {service_role_key}",
        "Content-Type": "application/json",
    }
    async with httpx.AsyncClient(transport=transport, timeout=15.0) as client:
        doc = await _get_document(client, supabase_url, headers, doc_id)
        if doc is None or not can_read(doc, user_id):
            raise KnowledgeNotFoundError("Document not found.")

        bucket = (doc.get("bucket") or default_bucket).strip()
        candidates = []
        if doc.get("storage_path"):
            candidates.append(doc["storage_path"])
        if doc.get("checksum") and doc.get("filename"):
            candidates.append(f"{doc['checksum'][:12]}_{_safe_filename(doc['filename'])}")
        if doc.get("filename"):
            candidates.append(doc["filename"])

        for path in candidates:
            sign_res = await client.post(
                f"{supabase_url}/storage/v1/object/sign/{bucket}/{path}",
                headers=headers,
                json={"expiresIn": 900},
            )
            if sign_res.status_code < 400:
                signed_path = sign_res.json().get("signedURL") or sign_res.json().get("signedUrl") or ""
                if signed_path:
                    return signed_path if signed_path.startswith("http") else f"{supabase_url}/storage/v1{signed_path}"

    raise KnowledgeUpstreamError("Could not generate PDF preview link.")


async def delete_document(
    doc_id: str,
    user_id: str,
    transport: Optional[httpx.AsyncBaseTransport] = None,
) -> dict[str, Any]:
    """Delete a document the user owns from Supabase Storage and public.documents.

    Not found, not owned (including shared documents of other users) and missing
    ownership metadata all raise the same KnowledgeNotFoundError.
    """
    supabase_url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    service_role_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    default_bucket = os.getenv("DOCUMENTS_BUCKET", "").strip()
    if not supabase_url or not service_role_key:
        raise KnowledgeUpstreamError("Knowledge storage configuration is incomplete.")

    headers = {
        "apikey": service_role_key,
        "Authorization": f"Bearer {service_role_key}",
        "Content-Type": "application/json",
    }
    async with httpx.AsyncClient(transport=transport, timeout=20.0) as client:
        doc = await _get_document(client, supabase_url, headers, doc_id)
        if doc is None or not can_delete(doc, user_id):
            raise KnowledgeNotFoundError("Document not found.")

        bucket = (doc.get("bucket") or default_bucket).strip()
        storage_path = (doc.get("storage_path") or "").strip()

        if bucket and storage_path:
            del_storage = await client.delete(
                f"{supabase_url}/storage/v1/object/{bucket}/{storage_path}",
                headers={
                    "apikey": service_role_key,
                    "Authorization": f"Bearer {service_role_key}",
                },
            )
            if del_storage.status_code >= 400 and del_storage.status_code != 404:
                logger.error("Storage delete failed: status=%s", del_storage.status_code)
                raise KnowledgeUpstreamError("Failed to delete PDF from storage.")

        # The owner filter is repeated in the DELETE itself, so the row cannot be removed
        # for another owner even if it changed between the read and the delete.
        del_row = await client.delete(
            f"{supabase_url}/rest/v1/documents",
            headers=headers,
            params={"id": f"eq.{doc_id}", "uploaded_by": f"eq.{user_id}"},
        )
        if del_row.status_code >= 400:
            logger.error("Document row delete failed: status=%s", del_row.status_code)
            raise KnowledgeUpstreamError("Failed to delete document record.")

    return {"deleted": True, "id": doc_id}
