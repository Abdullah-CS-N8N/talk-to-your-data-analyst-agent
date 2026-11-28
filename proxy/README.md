# NEXORA FastAPI Proxy

Thin FastAPI proxy between the static `frontend/` and n8n / Supabase.

## Setup (Python 3.11+)

```bash
cd proxy
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Set `MOCK=true` and `ALLOWED_ORIGIN=http://localhost:5500` in `.env` for mock mode.

## Run

Run as a **single uvicorn process without `--reload`** during tests (rate limiting is in-memory):

```bash
uvicorn main:app --port 8000
```

## Test with curl (Mock Mode)

```bash
curl -s http://localhost:8000/api/health

curl -s -X POST http://localhost:8000/api/analyst/chat \
  -H "Content-Type: application/json" \
  -d '{
    "request_id": "11111111-1111-1111-1111-111111111111",
    "session_id": "22222222-2222-2222-2222-222222222222",
    "question": "What is the revenue for the last 7 days?",
    "locale": "en"
  }'
```

## Run pytest

```bash
cd proxy
pytest
```
