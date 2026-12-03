"""Knowledge base PDF upload and document listing (Supabase Storage + public.documents + n8n WF-6)."""

import hashlib
import logging
import os
import re
from typing import Any, Optional

import httpx

logger = logging.getLogger("nexora.knowledge")

MAX_PDF_BYTES = 20 * 1024 * 1024  # 20 MB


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


def _safe_filename(name: str) -> str:
    base = os.path.basename(name or "document.pdf")
    return re.sub(r"[^A-Za-z0-9._-]", "_", base)


async def list_documents(
    transport: Optional[httpx.AsyncBaseTransport] = None,
) -> list[dict[str, Any]]:
    supabase_url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    service_role_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    if not supabase_url or not service_role_key:
        raise KnowledgeUpstreamError("Supabase configuration missing.")

    headers = {
        "apikey": service_role_key,
        "Authorization": f"Bearer {service_role_key}",
    }
    async with httpx.AsyncClient(transport=transport, timeout=15.0) as client:
        res = await client.get(
            f"{supabase_url}/rest/v1/documents",
            headers=headers,
            params={"select": "*"},
        )
    if res.status_code >= 400:
        logger.error("Failed to list public.documents: status=%s", res.status_code)
        raise KnowledgeUpstreamError("Failed to load documents.")
    return res.json() if isinstance(res.json(), list) else []


async def upload_knowledge_pdf(
    filename: str,
    content_type: Optional[str],
    data: bytes,
    user_id: str,
    transport: Optional[httpx.AsyncBaseTransport] = None,
) -> dict[str, Any]:
    safe_name = _safe_filename(filename)
    if not safe_name.lower().endswith(".pdf") or (content_type and content_type != "application/pdf"):
        raise KnowledgeValidationError("Only PDF files (application/pdf) are allowed.")
    if not data or len(data) > MAX_PDF_BYTES:
        raise KnowledgeValidationError("PDF file must be between 1 byte and 20 MB.")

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
        # 1. Check duplicate indexed checksum
        dup_res = await client.get(
            f"{supabase_url}/rest/v1/documents",
            headers=rest_headers,
            params={"checksum": f"eq.{checksum}", "status": "eq.indexed", "select": "id"},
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
        ins_res = await client.post(
            f"{supabase_url}/rest/v1/documents",
            headers={**rest_headers, "Prefer": "return=representation"},
            json={
                "filename": safe_name,
                "bucket": bucket,
                "storage_path": storage_path,
                "checksum": checksum,
                "status": "uploaded",
                "visibility": "shared",
            },
        )
        if ins_res.status_code >= 400 or not ins_res.json():
            logger.error("Insert into public.documents failed: status=%s body=%s", ins_res.status_code, ins_res.text)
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
            raise KnowledgeUpstreamError("Failed to generate signed URL.")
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
                "signed_url": signed_url,
                "filename": safe_name,
                "checksum": checksum,
                "user_id": user_id,
            },
        )
        if wf_res.status_code >= 400:
            logger.error("WF-6 webhook failed: status=%s body=%s", wf_res.status_code, wf_res.text)
            raise KnowledgeUpstreamError("Failed to trigger document indexing.")

    return doc


async def get_document_signed_url(
    doc_id: str,
    transport: Optional[httpx.AsyncBaseTransport] = None,
) -> str:
    supabase_url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    service_role_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    bucket = os.getenv("DOCUMENTS_BUCKET", "").strip()
    if not supabase_url or not service_role_key or not bucket:
        raise KnowledgeUpstreamError("Knowledge storage configuration is incomplete.")

    headers = {
        "apikey": service_role_key,
        "Authorization": f"Bearer {service_role_key}",
        "Content-Type": "application/json",
    }
    async with httpx.AsyncClient(transport=transport, timeout=15.0) as client:
        res = await client.get(
            f"{supabase_url}/rest/v1/documents",
            headers=headers,
            params={"id": f"eq.{doc_id}", "select": "*"},
        )
        if res.status_code >= 400 or not res.json():
            raise KnowledgeUpstreamError("Document not found.")
        doc = res.json()[0]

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
