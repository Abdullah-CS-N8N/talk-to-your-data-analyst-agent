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


class KnowledgeNotFoundError(Exception):
    def __init__(self, message: str = "Document not found."):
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
        docs = res.json() if isinstance(res.json(), list) else []

        chunk_counts: dict[str, int] = {}
        try:
            chunks_res = await client.get(
                f"{supabase_url}/rest/v1/document_chunks",
                headers=headers,
                params={"select": "document_id"},
            )
            if chunks_res.status_code < 400 and isinstance(chunks_res.json(), list):
                for row in chunks_res.json():
                    did = str(row.get("document_id") or "")
                    if did:
                        chunk_counts[did] = chunk_counts.get(did, 0) + 1
        except Exception:
            pass

    for doc in docs:
        did = str(doc.get("id") or "")
        if did in chunk_counts:
            doc["chunks_count"] = chunk_counts[did]
    return docs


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
            logger.error("Storage upload failed: status=%s body=%s", up_res.status_code, up_res.text)
            print(f"UPLOAD_ERROR: storage_upload status={up_res.status_code} body={up_res.text}", flush=True)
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
            "visibility": "shared",
        }
        if user_id:
            insert_payload["uploaded_by"] = user_id

        ins_res = await client.post(
            f"{supabase_url}/rest/v1/documents",
            headers={**rest_headers, "Prefer": "return=representation"},
            json=insert_payload,
        )
        if ins_res.status_code >= 400 or not ins_res.json():
            logger.error("Insert into public.documents failed: status=%s body=%s", ins_res.status_code, ins_res.text)
            print(f"UPLOAD_ERROR: documents_insert status={ins_res.status_code} body={ins_res.text}", flush=True)
            raise KnowledgeUpstreamError(f"Failed to register document: {ins_res.text}")
        doc = ins_res.json()[0]
        doc_id = str(doc["id"])

        # 4. Generate 15-minute (900s) signed URL
        sign_res = await client.post(
            f"{supabase_url}/storage/v1/object/sign/{bucket}/{storage_path}",
            headers=rest_headers,
            json={"expiresIn": 900},
        )
        if sign_res.status_code >= 400:
            logger.error("Signed URL generation failed: status=%s body=%s", sign_res.status_code, sign_res.text)
            print(f"UPLOAD_ERROR: signed_url status={sign_res.status_code} body={sign_res.text}", flush=True)
            raise KnowledgeUpstreamError(f"Failed to generate signed URL: {sign_res.text}")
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
            logger.error("WF-6 webhook failed: status=%s body=%s", wf_res.status_code, wf_res.text)
            print(f"UPLOAD_ERROR: wf6_webhook status={wf_res.status_code} body={wf_res.text}", flush=True)
            raise KnowledgeUpstreamError(f"Failed to trigger document indexing: {wf_res.text}")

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


async def delete_document(
    doc_id: str,
    transport: Optional[httpx.AsyncBaseTransport] = None,
) -> dict[str, Any]:
    """Delete a document from Supabase Storage and public.documents."""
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
        res = await client.get(
            f"{supabase_url}/rest/v1/documents",
            headers=headers,
            params={"id": f"eq.{doc_id}", "select": "id,bucket,storage_path"},
        )
        if res.status_code >= 400:
            raise KnowledgeUpstreamError("Failed to look up document.")
        rows = res.json()
        if not rows:
            raise KnowledgeNotFoundError("Document not found.")

        doc = rows[0]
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
                logger.error("Storage delete failed: status=%s body=%s", del_storage.status_code, del_storage.text)
                raise KnowledgeUpstreamError("Failed to delete PDF from storage.")

        del_row = await client.delete(
            f"{supabase_url}/rest/v1/documents",
            headers=headers,
            params={"id": f"eq.{doc_id}"},
        )
        if del_row.status_code >= 400:
            logger.error("Document row delete failed: status=%s body=%s", del_row.status_code, del_row.text)
            raise KnowledgeUpstreamError("Failed to delete document record.")

    return {"deleted": True, "id": doc_id}
