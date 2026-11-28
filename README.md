# NEXORA

Ask your sales data in plain language, with the SQL, source, and period shown for every answer.

## Screenshots

| Chat (Light) | Chat (Dark) |
| :---: | :---: |
| ![NEXORA Chat Light](docs/images/chat-light.png) | ![NEXORA Chat Dark](docs/images/chat-dark.png) |

| Knowledge Base | System Monitoring |
| :---: | :---: |
| ![NEXORA Knowledge](docs/images/knowledge.png) | ![NEXORA Monitoring](docs/images/monitoring.png) |

## Overview

NEXORA is an AI sales analyst for real-estate data. Users ask natural-language questions in English or Arabic and receive structured answers with KPIs, tables, charts, and the underlying SQL, or policy answers grounded in indexed documents with page citations.

| Role | Scope | Status in this Repo |
| :--- | :--- | :--- |
| **P1 – Database & Data** | Supabase Auth, `chat_sessions`, private reports bucket, indexed docs | Owned by P1 (not in this repo) |
| **P2 – Dashboard & Proxy** | Static `frontend/` + thin FastAPI `proxy/` | **Implemented here** |
| **P3 – n8n Chat Core** | WF-1 chat workflow, SQL generation, RAG | Owned by P3 (not in this repo) |
| **P4 – Ops & Quality** | `contracts/`, `eval/`, WF-7 weekly digest | Owned by P4 (not in this repo) |

## Key Features (P2)

* **Chat (`frontend/chat.html`):** Data, definition (`Grounded` + citations), `blocked`, and `failed` (with `Retry` using a new `request_id`) states; KPI cards; `Chart | Table` segmented view; always-visible SQL block with line numbers and Copy; `Source` and `Period` metadata; Arabic RTL (`dir="auto"`); Copy answer, Copy CSV (formula-neutralized), Download PNG, Copy SQL; skeleton loading with elapsed timer; light/dark theme toggle. *(Currently verified in `USE_MOCK=true` mode.)*
* **Static Pages:** `frontend/knowledge.html` (searchable, filterable, sortable document cards from a static snapshot) and `frontend/monitoring.html` (computed KPIs, daily cost & status charts, sortable/filterable issues table from a static snapshot).
* **Auth & Ownership (`proxy/`):** Real Supabase login (`signInWithPassword` in `login.html`), server-side JWT verification (`sub` as `user_id`), and `chat_sessions` ownership check (`404 NOT_FOUND` on foreign sessions).
* **Reliability & Internal API (`proxy/`):** Per-user sliding-window rate limit (20 req/min -> `429`), `502`/`504` full `ChatResponse` failure envelopes, and `POST /api/internal/reports` for WF-7 digest uploads.

## Architecture

```mermaid
sequenceDiagram
    participant Browser as Browser (frontend/)
    participant Auth as Supabase Auth
    participant Proxy as FastAPI Proxy (proxy/)
    participant DB as Supabase (chat_sessions / Storage)
    participant N8N as n8n (WF-1 / WF-7)

    Browser->>Auth: signInWithPassword (anon key)
    Browser->>Proxy: POST /api/analyst/chat (Bearer JWT)
    Proxy->>DB: Ensure session ownership (service_role)
    Proxy->>N8N: POST WF-1 (x-nexora-webhook-secret, 60s timeout)
    N8N->>Proxy: POST /api/internal/reports (x-nexora-webhook-secret)
    Proxy->>DB: Upload HTML digest to REPORTS_BUCKET
```

The browser **never** talks to n8n or Postgres directly. All secrets (`SUPABASE_SERVICE_ROLE_KEY`, `NEXORA_N8N_WEBHOOK_SECRET`, `N8N_CHAT_WEBHOOK_URL`) live exclusively on the FastAPI proxy, which verifies the user's JWT and enforces session ownership before forwarding any request.

## Tech Stack

| Layer | Technology |
| :--- | :--- |
| **Frontend** | Static HTML/CSS/JS (no build step), Chart.js `4.4.1` (cdnjs), `@supabase/supabase-js@2.47.10` (jsDelivr) |
| **Proxy** | Python 3.11+, FastAPI, Pydantic v2, `httpx`, `PyJWT[crypto]`, `uvicorn`, `pytest` |
| **Upstream (Contract)** | n8n (WF-1, WF-7), Supabase (Auth, Postgres, Storage), LLM (owned by P1/P3/P4) |

## Project Structure

```text
frontend/
  chat.html          # Main chat interface (only dynamic page)
  login.html         # Supabase Auth sign-in page
  knowledge.html     # Static indexed documents snapshot
  monitoring.html    # Static monitoring KPIs, charts, and issues snapshot
  css/style.css      # Shared design system (light + dark theme)
  js/config.js       # Public browser config (API_BASE_URL, SUPABASE_URL, SUPABASE_ANON_KEY, USE_MOCK)
  js/auth.js         # Supabase session management and 401 redirect guard
  js/api.js          # Proxy API client and mock mode
  js/render.js       # XSS-safe ChatResponse renderer (textContent)
  js/charts.js       # Shared Chart.js 4.4.1 helpers
  js/ui.js           # Toast, countUp, copyText, downloadBlob, theme toggle, filter chips
proxy/
  main.py            # FastAPI app, CORS, routes, startup env validation
  auth.py            # Bearer JWT verification (HS256 or JWKS)
  sessions.py        # chat_sessions ownership check via Supabase PostgREST
  models.py          # Pydantic v2 models (Appendix A, contract_version "1.3")
  n8n_client.py      # Async WF-1 client with 60s timeout and 502/504 mapping
  ratelimit.py       # In-memory sliding-window rate limiter (20 req/min)
  reports.py         # POST /api/internal/reports handler
  mock.py            # Appendix B.1 mock response generator
  scripts/make_dev_token.py  # HS256 dev token generator for curl testing
  tests/             # Pytest suite (33 tests)
docs/
  ARCHITECTURE.md    # Sequence diagrams, error mapping, env vars, open questions
  ACCEPTANCE.md      # P2 verification matrix (Automated / Manual / Blocked)
  P2_PLAN.md         # Step-by-step P2 work plan
```

## Quick Start

### 1. Frontend (Mock Mode)
Open `frontend/chat.html` with VS Code Live Server on port `5500` (`http://localhost:5500/frontend/chat.html`). `frontend/js/config.js` defaults to `USE_MOCK: true`.

### 2. Proxy (Mock Mode)
The proxy does **not** load `.env` automatically; export variables in your shell first:

```bash
cd proxy
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Set MOCK=true, ALLOWED_ORIGIN=http://localhost:5500, SUPABASE_JWT_SECRET=<dev-secret>
set -a && source .env && set +a
uvicorn main:app --port 8000
```

> Run `uvicorn` as a **single process without `--reload`** during tests (rate limiting is in-memory).

Verify with `curl`:

```bash
curl -s http://localhost:8000/api/health

TOKEN=$(python scripts/make_dev_token.py user-a)
curl -s -X POST http://localhost:8000/api/analyst/chat \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $TOKEN" \
  -d '{"request_id":"11111111-1111-1111-1111-111111111111","session_id":"22222222-2222-2222-2222-222222222222","question":"Total revenue?","locale":"en"}'
```

### 3. Switching to Real Mode
Set `USE_MOCK: false` and real `API_BASE_URL`, `SUPABASE_URL`, `SUPABASE_ANON_KEY` in `frontend/js/config.js`. Set `MOCK=false` and all required variables in `proxy/.env` (the proxy fails fast at startup if any required variable is missing).

## Configuration

The browser (`frontend/js/config.js`) holds **only** `API_BASE_URL`, `SUPABASE_URL`, `SUPABASE_ANON_KEY`, and `USE_MOCK`.

| Variable | Location | Secret / Public | Purpose |
| :--- | :--- | :--- | :--- |
| `API_BASE_URL` | `frontend/js/config.js` | Public | FastAPI proxy base URL |
| `SUPABASE_URL` | `config.js` & `proxy/.env` | Public | Supabase project URL |
| `SUPABASE_ANON_KEY` | `frontend/js/config.js` | Public | Supabase anonymous client key |
| `ALLOWED_ORIGIN` | `proxy/.env` | Config | Allowed CORS origin |
| `MOCK` | `proxy/.env` | Config | `true` for Mock B.1, `false` for real n8n/Supabase |
| `REPORTS_BUCKET` | `proxy/.env` | Config | Private Supabase Storage bucket (required in real mode) |
| `N8N_TIMEOUT_SECONDS` | `proxy/.env` | Config | Optional WF-1 timeout in seconds (default `60`) |
| `SUPABASE_SERVICE_ROLE_KEY` | `proxy/.env` | **Secret** | PostgREST `chat_sessions` & Storage upload |
| `SUPABASE_JWT_SECRET` | `proxy/.env` | **Secret** | HS256 JWT verification (or use `SUPABASE_JWKS_URL`) |
| `SUPABASE_JWKS_URL` | `proxy/.env` | Config | Asymmetric JWKS URL |
| `N8N_CHAT_WEBHOOK_URL` | `proxy/.env` | **Secret** | n8n WF-1 webhook URL |
| `NEXORA_N8N_WEBHOOK_SECRET` | `proxy/.env` | **Secret** | Shared secret for `x-nexora-webhook-secret` |

## API Reference

Contract version: `"1.3"` (see `NEXORA_API_Contracts_v1.4.2.pdf` for full schemas).

* `GET /api/health` — Returns `{"status": "ok"}`.
* `POST /api/analyst/chat` — Accepts `ChatRequest` (`request_id`, `session_id`, `question` 1..1000 chars, `locale` `en|ar`, `timezone`, `channel`). Returns `ChatResponse`:
  * `200`: Full `ChatResponse` (`completed` / `blocked` / `failed`).
  * `400`: `{"error": {"code": "VALIDATION_ERROR", "message": ...}}`
  * `401`: `{"error": {"code": "UNAUTHORIZED", "message": ...}}`
  * `404`: `{"error": {"code": "NOT_FOUND", "message": "Session not found."}}`
  * `429`: `{"error": {"code": "RATE_LIMITED", "message": ...}}` + `Retry-After`
  * `502` / `504`: Full `ChatResponse` with `status="failed"` (`UPSTREAM_ERROR` / `TIMEOUT`).
* `POST /api/internal/reports` — Authenticated via `x-nexora-webhook-secret` (`hmac.compare_digest`). Accepts `{filename, html}` (`^\d{4}-\d{2}-\d{2}_digest\.html$`, <= 1 MB). Returns `201 {"path": "<bucket>/<filename>"}` or `401`/`400`/`502`.

## Security

* No secrets, `service_role` keys, or n8n URLs in `frontend/`.
* `user_id` is extracted exclusively from the verified JWT (`sub`); browser-supplied identity is ignored.
* Session ownership returns `404` on mismatch without revealing session existence.
* Rate limiting (20 req/min per `user_id`) and constant-time webhook secret comparison (`hmac.compare_digest`).
* All response strings rendered with `textContent` (no `innerHTML`) to prevent XSS.
* Generic error messages; `.env` is gitignored (only `proxy/.env.example` is tracked).

## Testing

```bash
cd proxy
.venv/bin/python -m pytest -v
```

**33 tests passing** (using `httpx.MockTransport` and HS256 test tokens; no network required), covering JWT validation, IDOR ownership, request validation, CORS, rate limiting, n8n 502/504 mapping, internal reports, startup env checks, and zero secret leakage. See [docs/ACCEPTANCE.md](docs/ACCEPTANCE.md) for the full automated and manual checklist.

## Current Status & Roadmap

| Component | Status |
| :--- | :--- |
| FastAPI Proxy (`proxy/`) | Done and tested with stubs (`33 passed`) |
| Frontend (`frontend/`) | Done, mock-verified (`USE_MOCK=true`) |
| Real Supabase Login & `chat_sessions` | Mock-verified, waiting for P1 |
| Real n8n WF-1 Integration | Mock-verified, waiting for P3 |
| Real WF-7 Weekly Reports Bucket | Mock-verified, waiting for P1 & P4 |

**Next steps:** Wire P1 Supabase credentials and `REPORTS_BUCKET`, wire P3 `N8N_CHAT_WEBHOOK_URL` and secret, and complete the live items in [docs/ACCEPTANCE.md](docs/ACCEPTANCE.md).

## Team & Contracts

* **P1:** Database & Data | **P2:** Dashboard & Proxy | **P3:** n8n Chat Core | **P4:** Ops & Quality.
* **Contract:** `NEXORA Integration Requirements & API Contracts v1.4.2` (`contract_version: "1.3"`). Contract changes are proposed through the contracts owner and recorded in the contract changelog.

## License

See [LICENSE](LICENSE).
