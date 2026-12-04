# NEXORA FastAPI Proxy

Thin FastAPI proxy between the static `frontend/` and n8n / Supabase.

## Environment Variables

> **Note:** The proxy does **not** load `.env` automatically (`python-dotenv` is not used). Export variables in your shell before running `uvicorn` (e.g. `set -a && source .env && set +a`).

| Variable | Where | Secret / Public | Notes |
| :--- | :--- | :--- | :--- |
| `MOCK` | `proxy/.env` | Config | `true` for Mock B.1 mode; `false` for real n8n/Supabase |
| `ALLOWED_ORIGIN` | `proxy/.env` | Config | Exact frontend origin (e.g. `http://localhost:5500`) |
| `SUPABASE_URL` | `proxy/.env` | Public | Supabase project URL |
| `SUPABASE_SERVICE_ROLE_KEY` | `proxy/.env` | Secret | Used by `SessionStore` and `reports.py` |
| `SUPABASE_JWT_SECRET` | `proxy/.env` | Secret | HS256 JWT secret (or use `SUPABASE_JWKS_URL`) |
| `SUPABASE_JWKS_URL` | `proxy/.env` | Config | Asymmetric JWKS URL (used if `SUPABASE_JWT_SECRET` is unset) |
| `N8N_CHAT_WEBHOOK_URL` | `proxy/.env` | Secret | n8n WF-1 webhook URL |
| `NEXORA_N8N_WEBHOOK_SECRET` | `proxy/.env` | Secret | Shared secret for `x-nexora-webhook-secret` |
| `N8N_TIMEOUT_SECONDS` | `proxy/.env` | Config | Optional, defaults to `60` |
| `REPORTS_BUCKET` | `proxy/.env` | Config | **Required** in non-mock mode (no default) |
| `DOCUMENTS_BUCKET` | `proxy/.env` | Config | Private bucket for knowledge PDFs (needed for upload/view/delete) |
| `N8N_WF6_WEBHOOK_URL` | `proxy/.env` | Secret | n8n WF-6 ingestion webhook URL (called after a PDF upload) |

## Setup (Python 3.11+)

```bash
cd proxy
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Load `.env` into your shell:

```bash
set -a && source .env && set +a
```

## Run

Run as a **single uvicorn process without `--reload`** during tests (rate limiting is in-memory):

```bash
uvicorn main:app --port 8000
```

## Generate Dev Tokens (User A / User B)

```bash
export SUPABASE_JWT_SECRET="your-dev-secret"
python scripts/make_dev_token.py user-a
python scripts/make_dev_token.py user-b
```

## Run pytest

```bash
cd proxy
python -m pytest -v
```

## Test results

`python -m pytest -q` → **76 passed** (2026-12-04, Python 3.13), including document ownership (`test_knowledge_ownership.py`), monitoring (`test_monitoring.py`) and CORS (`test_cors_production.py`). The tests use `httpx.MockTransport` and HS256 test tokens; no network is needed.

## Endpoints

See the root `README.md` and `docs/03_Technical_Documentation.md` for the full list (chat, internal reports, reports, knowledge, monitoring, health).
