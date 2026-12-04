"""Knowledge endpoints: ownership and visibility checks (proxy uses the service role, so these checks ARE the authorization).

Supabase PostgREST and Storage are replaced by an in-memory fake behind httpx.MockTransport.
"""

import importlib
import time
from urllib.parse import unquote

import httpx
import jwt
import pytest
from fastapi.testclient import TestClient

TEST_SECRET = "test-jwt-secret-32-chars-minimum!"
USER_A = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
USER_B = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
DOC_A_PRIVATE = "11111111-1111-4111-8111-111111111111"
DOC_B_PRIVATE = "22222222-2222-4222-8222-222222222222"
DOC_B_SHARED = "33333333-3333-4333-8333-333333333333"
DOC_NO_OWNER = "44444444-4444-4444-8444-444444444444"
DOC_MISSING = "55555555-5555-4555-8555-555555555555"


def _token(sub):
    now = int(time.time())
    return jwt.encode({"sub": sub, "aud": "authenticated", "iat": now, "exp": now + 300}, TEST_SECRET, algorithm="HS256")


def _auth(sub):
    return {"Authorization": f"Bearer {_token(sub)}"}


class FakeSupabase:
    """Minimal PostgREST + Storage fake. `honor_filters=False` simulates an upstream that ignores the `or` filter."""

    def __init__(self, honor_filters=True):
        self.honor_filters = honor_filters
        self.requests = []
        self.signed = []
        self.deleted_rows = []
        self.deleted_objects = []
        self.inserted = []
        self.docs = [
            {"id": DOC_A_PRIVATE, "filename": "a_private.pdf", "visibility": "private", "uploaded_by": USER_A,
             "status": "indexed", "bucket": "knowledge", "storage_path": "aaa_a_private.pdf", "checksum": "a" * 64},
            {"id": DOC_B_PRIVATE, "filename": "b_private.pdf", "visibility": "private", "uploaded_by": USER_B,
             "status": "indexed", "bucket": "knowledge", "storage_path": "bbb_b_private.pdf", "checksum": "b" * 64},
            {"id": DOC_B_SHARED, "filename": "b_shared.pdf", "visibility": "shared", "uploaded_by": USER_B,
             "status": "indexed", "bucket": "knowledge", "storage_path": "ccc_b_shared.pdf", "checksum": "c" * 64},
            {"id": DOC_NO_OWNER, "filename": "no_owner.pdf", "visibility": "private", "uploaded_by": None,
             "status": "indexed", "bucket": "knowledge", "storage_path": "ddd_no_owner.pdf", "checksum": "d" * 64},
        ]

    @staticmethod
    def _eq(params, key, row):
        if key not in params:
            return True
        want = params[key].removeprefix("eq.")
        return str(row.get(key)) == want

    def _filter(self, params):
        rows = list(self.docs)
        if not self.honor_filters:
            return rows
        if "or" in params:
            parts = params["or"].strip("()").split(",")
            def ok(r):
                for p in parts:
                    col, _, val = p.partition(".eq.")
                    if str(r.get(col)) == val:
                        return True
                return False
            rows = [r for r in rows if ok(r)]
        for key in ("id", "checksum", "status", "uploaded_by"):
            rows = [r for r in rows if self._eq(params, key, r)]
        return rows

    def handler(self, request: httpx.Request) -> httpx.Response:
        path = unquote(request.url.path)
        params = dict(request.url.params)
        self.requests.append((request.method, path, params))
        if path == "/rest/v1/documents" and request.method == "GET":
            return httpx.Response(200, json=self._filter(params))
        if path == "/rest/v1/document_chunks":
            return httpx.Response(200, json=[])
        if path == "/rest/v1/documents" and request.method == "DELETE":
            rows = self._filter(params)
            self.deleted_rows += [r["id"] for r in rows]
            self.docs = [d for d in self.docs if d not in rows]
            return httpx.Response(204)
        if path == "/rest/v1/documents" and request.method == "POST":
            import json
            row = json.loads(request.content)
            row["id"] = "66666666-6666-4666-8666-666666666666"
            self.inserted.append(row)
            return httpx.Response(201, json=[row])
        if path.startswith("/storage/v1/object/sign/"):
            self.signed.append(path)
            return httpx.Response(200, json={"signedURL": "/object/sign/x?token=t"})
        if path.startswith("/storage/v1/object/") and request.method == "DELETE":
            self.deleted_objects.append(path)
            return httpx.Response(200, json={})
        if path.startswith("/storage/v1/object/") and request.method == "POST":
            return httpx.Response(200, json={"Key": path})
        if request.url.host == "n8n.example":
            return httpx.Response(200, json={"ok": True})
        return httpx.Response(404, json={})


@pytest.fixture
def make_client(monkeypatch):
    def _make(fake):
        monkeypatch.setenv("MOCK", "true")
        monkeypatch.setenv("ALLOWED_ORIGIN", "http://localhost:5500")
        monkeypatch.setenv("SUPABASE_JWT_SECRET", TEST_SECRET)
        monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
        monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "test-service-role-key")
        monkeypatch.setenv("DOCUMENTS_BUCKET", "knowledge")
        monkeypatch.setenv("N8N_WF6_WEBHOOK_URL", "https://n8n.example/webhook/nexora-ingest")
        monkeypatch.setenv("NEXORA_N8N_WEBHOOK_SECRET", "test-webhook-secret")
        import knowledge
        import main
        importlib.reload(knowledge)
        importlib.reload(main)
        transport = httpx.MockTransport(fake.handler)
        real_client = httpx.AsyncClient
        monkeypatch.setattr(knowledge.httpx, "AsyncClient",
                            lambda *a, **kw: real_client(*a, **{**kw, "transport": transport}))
        return TestClient(main.app)
    return _make


def _ids(res):
    return {d["id"] for d in res.json()["documents"]}


def test_list_own_private_and_shared(make_client):
    fake = FakeSupabase()
    client = make_client(fake)
    res = client.get("/api/knowledge/documents", headers=_auth(USER_A))
    assert res.status_code == 200
    assert _ids(res) == {DOC_A_PRIVATE, DOC_B_SHARED}  # own private + shared
    sent = [p for m, path, p in fake.requests if path == "/rest/v1/documents"][0]
    assert sent["or"] == f"(visibility.eq.shared,uploaded_by.eq.{USER_A})"


def test_list_never_shows_other_users_private_even_if_upstream_ignores_filter(make_client):
    fake = FakeSupabase(honor_filters=False)
    client = make_client(fake)
    res = client.get("/api/knowledge/documents", headers=_auth(USER_A))
    assert DOC_B_PRIVATE not in _ids(res)
    assert DOC_NO_OWNER not in _ids(res)


def test_list_hides_owner_ids_and_marks_ownership(make_client):
    client = make_client(FakeSupabase())
    docs = {d["id"]: d for d in client.get("/api/knowledge/documents", headers=_auth(USER_A)).json()["documents"]}
    assert all("uploaded_by" not in d for d in docs.values())
    assert docs[DOC_A_PRIVATE]["owned_by_me"] is True
    assert docs[DOC_B_SHARED]["owned_by_me"] is False


def test_query_parameters_cannot_widen_the_list(make_client):
    fake = FakeSupabase()
    client = make_client(fake)
    res = client.get(f"/api/knowledge/documents?user_id={USER_B}&visibility=private&or=(visibility.eq.private)",
                     headers=_auth(USER_A))
    assert _ids(res) == {DOC_A_PRIVATE, DOC_B_SHARED}


def test_cannot_view_other_users_private_document(make_client):
    fake = FakeSupabase()
    client = make_client(fake)
    res = client.get(f"/api/knowledge/documents/{DOC_B_PRIVATE}/view", headers=_auth(USER_A))
    assert res.status_code == 404
    assert res.json()["error"]["code"] == "NOT_FOUND"
    assert fake.signed == []  # no signed URL was even requested


def test_forbidden_and_missing_documents_look_the_same(make_client):
    client = make_client(FakeSupabase())
    forbidden = client.get(f"/api/knowledge/documents/{DOC_B_PRIVATE}/view", headers=_auth(USER_A))
    missing = client.get(f"/api/knowledge/documents/{DOC_MISSING}/view", headers=_auth(USER_A))
    assert forbidden.status_code == missing.status_code == 404
    assert forbidden.json() == missing.json()


def test_owner_can_view_own_document_with_path_from_db(make_client):
    fake = FakeSupabase()
    client = make_client(fake)
    res = client.get(f"/api/knowledge/documents/{DOC_A_PRIVATE}/view", headers=_auth(USER_A))
    assert res.status_code == 200 and res.json()["url"].startswith("https://example.supabase.co/storage/v1")
    assert fake.signed[0] == "/storage/v1/object/sign/knowledge/aaa_a_private.pdf"


def test_shared_document_viewable_by_other_user(make_client):
    client = make_client(FakeSupabase())
    res = client.get(f"/api/knowledge/documents/{DOC_B_SHARED}/view", headers=_auth(USER_A))
    assert res.status_code == 200


def test_cannot_delete_other_users_private_document(make_client):
    fake = FakeSupabase()
    client = make_client(fake)
    res = client.delete(f"/api/knowledge/documents/{DOC_B_PRIVATE}", headers=_auth(USER_A))
    assert res.status_code == 404
    assert fake.deleted_rows == [] and fake.deleted_objects == []


def test_cannot_delete_other_users_shared_document(make_client):
    fake = FakeSupabase()
    client = make_client(fake)
    res = client.delete(f"/api/knowledge/documents/{DOC_B_SHARED}", headers=_auth(USER_A))
    assert res.status_code == 404
    assert fake.deleted_rows == []


def test_owner_can_delete_own_document(make_client):
    fake = FakeSupabase()
    client = make_client(fake)
    res = client.delete(f"/api/knowledge/documents/{DOC_A_PRIVATE}", headers=_auth(USER_A))
    assert res.status_code == 200 and res.json()["deleted"] is True
    assert fake.deleted_rows == [DOC_A_PRIVATE]
    delete_params = [p for m, path, p in fake.requests if m == "DELETE" and path == "/rest/v1/documents"][0]
    assert delete_params["uploaded_by"] == f"eq.{USER_A}"


def test_missing_owner_metadata_is_not_accessible(make_client):
    fake = FakeSupabase()
    client = make_client(fake)
    assert client.get(f"/api/knowledge/documents/{DOC_NO_OWNER}/view", headers=_auth(USER_A)).status_code == 404
    assert client.delete(f"/api/knowledge/documents/{DOC_NO_OWNER}", headers=_auth(USER_A)).status_code == 404


def test_non_uuid_document_id_is_404(make_client):
    fake = FakeSupabase()
    client = make_client(fake)
    res = client.get("/api/knowledge/documents/not-a-uuid/view", headers=_auth(USER_A))
    assert res.status_code == 404
    assert not any(path == "/rest/v1/documents" for _, path, _ in fake.requests)


def test_upload_defaults_to_private_and_owner_from_jwt(make_client):
    fake = FakeSupabase()
    client = make_client(fake)
    res = client.post(
        "/api/knowledge/upload",
        headers=_auth(USER_A),
        files={"file": ("policy.pdf", b"%PDF-1.4 test", "application/pdf")},
        data={"user_id": USER_B},  # must be ignored
    )
    assert res.status_code == 201
    row = fake.inserted[0]
    assert row["visibility"] == "private"
    assert row["uploaded_by"] == USER_A


def test_upload_can_be_shared_and_rejects_bad_visibility(make_client):
    fake = FakeSupabase()
    client = make_client(fake)
    ok = client.post("/api/knowledge/upload", headers=_auth(USER_A),
                     files={"file": ("p.pdf", b"%PDF-1.4 x", "application/pdf")}, data={"visibility": "shared"})
    assert ok.status_code == 201 and fake.inserted[0]["visibility"] == "shared"
    bad = client.post("/api/knowledge/upload", headers=_auth(USER_A),
                      files={"file": ("p.pdf", b"%PDF-1.4 y", "application/pdf")}, data={"visibility": "public"})
    assert bad.status_code == 400


def test_duplicate_check_is_scoped_to_the_uploader(make_client):
    fake = FakeSupabase()
    client = make_client(fake)
    client.post("/api/knowledge/upload", headers=_auth(USER_A),
                files={"file": ("p.pdf", b"%PDF-1.4 z", "application/pdf")})
    dup = [p for m, path, p in fake.requests if m == "GET" and path == "/rest/v1/documents" and "checksum" in p][0]
    assert dup["uploaded_by"] == f"eq.{USER_A}"


def test_upload_rejects_files_over_15mb(make_client):
    client = make_client(FakeSupabase())
    big = b"%PDF" + b"0" * (15 * 1024 * 1024)
    res = client.post("/api/knowledge/upload", headers=_auth(USER_A), files={"file": ("big.pdf", big, "application/pdf")})
    assert res.status_code == 400


def test_knowledge_requires_jwt(make_client):
    client = make_client(FakeSupabase())
    assert client.get("/api/knowledge/documents").status_code == 401
    assert client.delete(f"/api/knowledge/documents/{DOC_A_PRIVATE}").status_code == 401
