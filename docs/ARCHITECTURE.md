# NEXORA Architecture – P2 (Dashboard & Proxy)

This document specifies the technical architecture, sequence flows, error handling, environment configurations, and open questions for the **P2 – Dashboard & Proxy** role of the NEXORA system, conforming to NEXORA Integration Requirements & API Contracts v1.4.2 (specifically Appendices A, B, D, and F).

---

## 1. System Context Diagram

```mermaid
flowchart TD
    subgraph Client ["Client Browser (Static HTML/JS)"]
        UI["Frontend UI (chat.html, login.html)"]
        AuthModule["js/auth.js (Supabase Client)"]
        ApiModule["js/api.js (Fetch client)"]
    end

    subgraph Supabase ["Supabase Managed Cloud"]
        SupaAuth["Supabase Auth (Users, Sessions)"]
        SupaDB["PostgreSQL (chat_sessions table)"]
        SupaStorage["Supabase Storage (reports private bucket)"]
    end

    subgraph ProxyServer ["FastAPI Proxy (proxy/)"]
        FastAPI["FastAPI App (main.py)"]
        AuthMiddleware["auth.py (JWT Verification)"]
        RateLimiter["ratelimit.py (In-Memory 20 req/min)"]
        SessionCheck["Ownership Guard (chat_sessions)"]
        N8nClient["n8n_client.py (httpx client)"]
        ReportsHandler["reports.py (Storage Client)"]
    end

    subgraph N8nCluster ["n8n Workflows"]
        WF1["WF-1 Orchestrator (/webhook/nexora-chat)"]
        WF7["WF-7 Digest Generator"]
    end

    %% Client Auth Flow
    AuthModule -- "1. signInWithPassword(email, pass)" --> SupaAuth
    SupaAuth -- "2. Return Session & JWT" --> AuthModule

    %% Client Chat Flow
    ApiModule -- "3. POST /api/analyst/chat (Bearer JWT)" --> FastAPI
    FastAPI --> AuthMiddleware
    AuthMiddleware -- "Verify JWT (JWKS or Secret)" --> FastAPI
    FastAPI --> RateLimiter
    FastAPI --> SessionCheck
    SessionCheck -- "service_role insert / check ownership" --> SupaDB
    FastAPI --> N8nClient
    N8nClient -- "4. POST /webhook/nexora-chat + x-nexora-webhook-secret (timeout 60s)" --> WF1
    WF1 -- "5. Return ChatResponse (JSON)" --> N8nClient
    FastAPI -- "6. Return ChatResponse (JSON)" --> ApiModule

    %% Internal Reports Flow
    WF7 -- "POST /api/internal/reports + x-nexora-webhook-secret" --> FastAPI
    FastAPI --> ReportsHandler
    ReportsHandler -- "Upload HTML (service_role)" --> SupaStorage
```

### Explanation
1. **Authentication**: The browser communicates directly with Supabase Auth using the public `SUPABASE_ANON_KEY` to authenticate the user and obtain a JWT access token.
2. **Proxy Mediation**: The browser never communicates with n8n directly and does not hold any database credentials or webhook secrets. All analyst chat requests go through the FastAPI proxy with an `Authorization: Bearer <JWT>` header.
3. **Session Ownership & Data Integrity**: FastAPI verifies the JWT, ensures rate limits (20 req/min per user), checks/claims session ownership in the `chat_sessions` table in Supabase via `SUPABASE_SERVICE_ROLE_KEY`, builds the sanitized `InternalChatRequest`, and dispatches it to n8n WF-1.
4. **Internal Reporting**: n8n WF-7 periodically pushes generated executive digests to `POST /api/internal/reports` authenticated via `x-nexora-webhook-secret`. FastAPI validates the payload and stores the digest into the private Supabase storage bucket (`REPORTS_BUCKET`) using `SUPABASE_SERVICE_ROLE_KEY`.

---

## 2. File Tree (`frontend/` and `proxy/`)

```text
frontend/
├── chat.html                  # Main chat interface (sidebar, message history, cards, table, charts)
├── login.html                 # Login page with email & password form using Supabase Auth
├── knowledge.html             # Static document status dashboard (hardcoded JSON snapshot)
├── monitoring.html            # Static operations & KPI metrics dashboard (hardcoded snapshot)
├── css/
│   └── style.css              # Unified responsive stylesheet with CSS variables and RTL support
└── js/
    ├── config.js              # Public runtime configuration (SUPABASE_URL, ANON_KEY, API_BASE_URL)
    ├── auth.js                # Supabase auth wrapper (signIn, signOut, getSession, getToken, redirect)
    ├── api.js                 # API caller for /api/analyst/chat (manages headers, errors, mock fallback)
    └── render.js              # DOM rendering engine (safe textContent, cards, tables, Chart.js, warnings)

proxy/
├── main.py                    # FastAPI entrypoint, route handlers (/api/analyst/chat, /api/internal/reports, /api/health), CORS
├── auth.py                    # JWT verification logic (JWKS / JWT secret, sub claim extraction)
├── models.py                  # Pydantic v2 data models for Appendix A (ChatRequest, InternalChatRequest, ChatResponse, Reports)
├── ratelimit.py               # In-memory sliding window / token bucket rate limiter (20 req/min per user_id)
├── n8n_client.py              # HTTP client (httpx) calling n8n WF-1 with 60s timeout, error envelope mapping
├── reports.py                 # Handler for saving digest HTML to Supabase private storage bucket
├── mock.py                    # Appendix B.1 mock generator echoing request_id and session_id
├── requirements.txt           # Minimal Python dependencies (fastapi, uvicorn, pydantic, httpx, PyJWT, supabase)
├── .env.example               # Template for environment variables (no secret values)
└── README.md                  # Development instructions, test execution guide, and deployment notes
```

---

## 3. Sequence Diagram: Chat Request

```mermaid
sequenceDiagram
    autonumber
    actor User as User Browser (Frontend)
    participant Proxy as FastAPI Proxy
    participant DB as Supabase DB (chat_sessions)
    participant N8N as n8n WF-1 (/webhook/nexora-chat)

    User->>Proxy: POST /api/analyst/chat<br/>Headers: Authorization: Bearer <JWT><br/>Body: ChatRequest {request_id, session_id, question, ...}

    %% 1. JWT Check
    alt Bad or Missing JWT
        Proxy-->>User: 401 UNAUTHORIZED<br/>{"error": {"code": "UNAUTHORIZED", "message": "Missing or invalid token"}}
    end

    %% 2. Body Validation
    alt Validation Failure (e.g. question > 1000 chars, invalid UUIDs)
        Proxy-->>User: 400 VALIDATION_ERROR<br/>{"error": {"code": "VALIDATION_ERROR", "message": "<validation details>"}}
    end

    %% 3. Rate Limit
    alt Rate limit exceeded (> 20 req/min for user_id)
        Proxy-->>User: 429 RATE_LIMITED<br/>{"error": {"code": "RATE_LIMITED", "message": "Too many requests. Limit is 20 per minute."}}
    end

    %% 4. Session Ownership
    Proxy->>DB: INSERT INTO chat_sessions (session_id, owner_id, channel) VALUES (...) ON CONFLICT (session_id) DO NOTHING
    Proxy->>DB: SELECT owner_id FROM chat_sessions WHERE session_id = :session_id
    alt owner_id != user_id (Session belongs to another user)
        Proxy-->>User: 404 NOT_FOUND<br/>{"error": {"code": "NOT_FOUND", "message": "Session not found"}}
    end

    %% 5. Upstream Call
    Note over Proxy: Construct InternalChatRequest<br/>(user_id=sub, actor=sub, channel='web')
    Proxy->>N8N: POST /webhook/nexora-chat<br/>Header: x-nexora-webhook-secret: <SECRET><br/>Timeout: 60s

    alt n8n Down or Connection Error / Invalid JSON
        Proxy-->>User: 502 Bad Gateway<br/>ChatResponse envelope (status="failed", error.code="UPSTREAM_ERROR")
    else n8n Timeout (> 60s)
        Proxy-->>User: 504 Gateway Timeout<br/>ChatResponse envelope (status="failed", error.code="TIMEOUT")
    else n8n Success (HTTP 200 with valid ChatResponse)
        Proxy-->>User: 200 OK<br/>ChatResponse envelope (pass-through)
    end
```

---

## 4. Sequence Diagram: Weekly Report (`/api/internal/reports`)

```mermaid
sequenceDiagram
    autonumber
    participant WF7 as n8n WF-7 (Digest Generator)
    participant Proxy as FastAPI Proxy (/api/internal/reports)
    participant Storage as Supabase Storage (REPORTS_BUCKET)

    WF7->>Proxy: POST /api/internal/reports<br/>Header: x-nexora-webhook-secret: <SECRET><br/>Body: {"filename": "2026-11-27_digest.html", "html": "..."}

    alt Invalid or Missing Secret (hmac.compare_digest fails)
        Proxy-->>WF7: 401 UNAUTHORIZED<br/>{"error": {"code": "UNAUTHORIZED", "message": "Invalid webhook secret"}}
    end

    alt Invalid Filename regex or HTML size > 1MB
        Proxy-->>WF7: 400 VALIDATION_ERROR<br/>{"error": {"code": "VALIDATION_ERROR", "message": "Invalid filename format or file exceeds 1MB"}}
    end

    Proxy->>Storage: upload(bucket=REPORTS_BUCKET, path=filename, file=html, upsert=True)

    alt Storage Upload Fails
        Proxy-->>WF7: 502 UPSTREAM_ERROR<br/>{"error": {"code": "UPSTREAM_ERROR", "message": "Failed to upload report to storage"}}
    else Upload Success
        Proxy-->>WF7: 201 Created<br/>{"path": "2026-11-27_digest.html"}
    end
```

---

## 5. Auth Flow Diagram

```mermaid
sequenceDiagram
    autonumber
    actor User as User
    participant Login as login.html (Frontend)
    participant SupaAuth as Supabase Auth Service
    participant Chat as chat.html (Frontend)
    participant Proxy as FastAPI Proxy (/api/analyst/chat)

    User->>Login: Enter Email & Password, click "Sign In"
    Login->>SupaAuth: supabase.auth.signInWithPassword({ email, password })
    
    alt Invalid Credentials
        SupaAuth-->>Login: AuthError (e.g. Invalid login credentials)
        Login-->>User: Render inline error message (no hardcoded credentials)
    else Successful Login
        SupaAuth-->>Login: Session { access_token (JWT), refresh_token, user }
        Login->>Login: Store session in localStorage / memory
        Login->>Chat: Redirect to chat.html
    end

    User->>Chat: Ask question & click Send
    Chat->>Chat: token = await getToken()
    alt Token Missing or Expired
        Chat->>Login: Redirect to login.html
    end

    Chat->>Proxy: POST /api/analyst/chat<br/>Authorization: Bearer <access_token>
    
    Proxy->>Proxy: Verify JWT signature & expiration (via JWKS or SUPABASE_JWT_SECRET)<br/>Verify aud == "authenticated"<br/>Extract user_id = payload["sub"]
    
    alt Token Invalid / Expired
        Proxy-->>Chat: 401 UNAUTHORIZED
        Chat->>Login: Redirect to login.html
    else Token Valid
        Proxy->>Proxy: Proceed with rate limiting, session ownership & n8n invocation
    end
```

---

## 6. Error Mapping Table

| Situation / Trigger | HTTP Status | Response Envelope / Shape | `error.code` | Error Message Strategy |
| :--- | :---: | :--- | :--- | :--- |
| **Missing or Invalid Bearer Token** | `401` | `{"error": {"code": "UNAUTHORIZED", "message": string}}` | `UNAUTHORIZED` | Generic ("Invalid or expired authentication credentials.") |
| **Invalid Request Body** (Schema mismatch, question empty or >1000 chars, invalid UUIDs) | `400` | `{"error": {"code": "VALIDATION_ERROR", "message": string}}` | `VALIDATION_ERROR` | High-level validation message detailing the invalid field |
| **User Rate Limit Exceeded** (>20 requests / minute) | `429` | `{"error": {"code": "RATE_LIMITED", "message": string}}` | `RATE_LIMITED` | "Rate limit exceeded. Maximum 20 requests per minute allowed." |
| **Session Ownership Conflict** (Session exists but owned by another user) | `404` | `{"error": {"code": "NOT_FOUND", "message": string}}` | `NOT_FOUND` | "Session not found." (Does not reveal session existence) |
| **n8n Down / HTTP 5xx / Network Error / Malformed JSON** | `502` | **Full `ChatResponse`** (Appendix A.1)<br/>`status="failed"`, `error.code="UPSTREAM_ERROR"` | `UPSTREAM_ERROR` | User-friendly message ("The data analyst service is currently unavailable. Please try again later.") |
| **n8n Answers 401 / 403 (Webhook Secret Rejected)** | `502` | **Full `ChatResponse`** (Appendix A.1)<br/>`status="failed"`, `error.code="UPSTREAM_ERROR"` | `UPSTREAM_ERROR` | User-friendly message ("The data analyst service is currently unavailable. Please try again later.") |
| **n8n Returns Valid JSON Not Matching `ChatResponse` Model** | `502` | **Full `ChatResponse`** (Appendix A.1)<br/>`status="failed"`, `error.code="UPSTREAM_ERROR"` | `UPSTREAM_ERROR` | User-friendly message ("The data analyst service returned an unexpected response. Please try again later.") |
| **n8n Request Timeout** (>60 seconds) | `504` | **Full `ChatResponse`** (Appendix A.1)<br/>`status="failed"`, `error.code="TIMEOUT"` | `TIMEOUT` | User-friendly message ("Analysis query timed out after 60 seconds.") |
| **Reports: Invalid Secret** | `401` | `{"error": {"code": "UNAUTHORIZED", "message": string}}` | `UNAUTHORIZED` | "Invalid internal webhook secret." |
| **Reports: Invalid Filename or HTML > 1MB** | `400` | `{"error": {"code": "VALIDATION_ERROR", "message": string}}` | `VALIDATION_ERROR` | Specific formatting requirement failure description |
| **Reports: Supabase Storage Failure** | `502` | `{"error": {"code": "UPSTREAM_ERROR", "message": string}}` | `UPSTREAM_ERROR` | "Failed to persist report to storage." |

> **Empty Failed `ChatResponse` (for 502/504)**: `status="failed"`, `intent="data"`, `request_id` and `session_id` echoed from the request, `answer=""` (empty string), `error={"code": ..., "message": ...}`, `table={"columns": [], "rows": []}`, all arrays `[]`, all other fields `null`.

> **Crucial Rule**: Technical stack traces, SQL errors, internal URLs, and secrets are logged to server console/logs only and are NEVER leaked in HTTP response bodies.

---

## 7. Environment Variables Table

| Variable Name | Location | Secret / Public | Required By | Description / Default |
| :--- | :--- | :--- | :--- | :--- |
| `API_BASE_URL` | `frontend/js/config.js` | **Public** | Frontend | Base URL of FastAPI Proxy (e.g. `http://localhost:8000`) |
| `SUPABASE_URL` | `frontend/js/config.js` & `proxy/.env` | **Public** | Frontend & Proxy | Supabase Project URL (`https://<project>.supabase.co`) |
| `SUPABASE_ANON_KEY` | `frontend/js/config.js` | **Public** | Frontend | Supabase anonymous public client key |
| `ALLOWED_ORIGIN` | `proxy/.env` | **Config** | Proxy | CORS origin allowed to access FastAPI (e.g. `http://localhost:5500`) |
| `MOCK` | `proxy/.env` | **Config** | Proxy | Boolean flag (`true`/`false`). If `true`, returns Appendix B.1 mock |
| `REPORTS_BUCKET` | `proxy/.env` | **Config** | Proxy | Name of private Supabase bucket (required; proxy fails at startup with a clear error if unset) |
| `SUPABASE_SERVICE_ROLE_KEY` | `proxy/.env` | **Secret** | Proxy | Supabase service role secret (for `chat_sessions` and Storage) |
| `SUPABASE_JWT_SECRET` | `proxy/.env` | **Secret** | Proxy | HMAC secret for verifying Supabase JWTs (optional if JWKS used) |
| `SUPABASE_JWKS_URL` | `proxy/.env` | **Config** | Proxy | JWKS endpoint URL for asymmetric Supabase JWT verification |
| `N8N_CHAT_WEBHOOK_URL` | `proxy/.env` | **Secret** | Proxy | Endpoint for n8n WF-1 (`https://<n8n>/webhook/nexora-chat`) |
| `NEXORA_N8N_WEBHOOK_SECRET` | `proxy/.env` | **Secret** | Proxy | Secret token passed via `x-nexora-webhook-secret` |

---

## 8. Open Questions & Ambiguities in Contracts

1. **Exact Storage Bucket Name (`REPORTS_BUCKET`)**:
   - The exact private bucket name is still unconfirmed by P1. `REPORTS_BUCKET` has no default value and is required; the proxy must fail at startup with a clear error message if it is not set.
2. **Supabase JWT Verification Method**:
   - Supabase projects can sign JWTs using either HMAC-SHA256 (with legacy JWT Secret) or RS256/ES256 (via JWKS endpoint `https://<ref>.supabase.co/auth/v1/.well-known/jwks.json`).
   - *Resolution*: FastAPI `auth.py` will support both `SUPABASE_JWKS_URL` and `SUPABASE_JWT_SECRET`. If `SUPABASE_JWKS_URL` is configured, it fetches public keys; if `SUPABASE_JWT_SECRET` is configured, it verifies via HMAC.
3. **Local Development Hosting & Tunneling**:
   - When running locally, frontend (e.g., Live Server on port 5500), FastAPI (port 8000), and n8n (cloud or local) need to communicate. If n8n WF-7 runs in cloud while FastAPI runs on localhost, a tunnel (e.g. ngrok/localtunnel) or deployed FastAPI instance is required for `/api/internal/reports`.
4. **`chat_sessions` Schema & Auth Sign-Up**:
   - P1 must confirm that `session_id` is the `PRIMARY KEY` of `chat_sessions` (required for `INSERT INTO chat_sessions (session_id, owner_id, channel) VALUES (...) ON CONFLICT (session_id) DO NOTHING`, followed by `SELECT owner_id FROM chat_sessions WHERE session_id = :session_id`), and that public sign-up is disabled in Supabase Auth.
