# NEXORA P2 Acceptance Checklist

Verification checklist covering P2 Definition of Done (`docs/P2_PLAN.md`) and Appendix F15 items.

## 1. Automated & Manual Verification Matrix

| Item | Status | Verification Method / Command |
| :--- | :--- | :--- |
| `GET /api/health` returns `{"status": "ok"}` | Automated (pytest) | `cd proxy && python -m pytest tests/test_mock_and_health.py -k test_health` |
| Mock mode echoes `request_id` and `session_id` with valid `ChatResponse` v1.3 | Automated (pytest) | `cd proxy && python -m pytest tests/test_mock_and_health.py -k test_mock_chat` |
| Validation errors (empty question, >1000 chars, bad UUID) return `400 VALIDATION_ERROR` without echoing question | Automated (pytest) | `cd proxy && python -m pytest tests/test_mock_and_health.py -k test_validation` |
| CORS allows only `ALLOWED_ORIGIN` | Automated (pytest) | `cd proxy && python -m pytest tests/test_mock_and_health.py -k test_cors` |
| Missing, malformed, expired, wrong-audience, or wrong-signature JWT returns `401 UNAUTHORIZED` | Automated (pytest) | `cd proxy && python -m pytest tests/test_auth_and_ownership.py -k test_jwt` |
| User B accessing User A's `session_id` returns `404 NOT_FOUND` (IDOR protection) | Automated (pytest) | `cd proxy && python -m pytest tests/test_auth_and_ownership.py -k test_ownership` |
| Rate limit: 21st request in 1 minute returns `429 RATE_LIMITED` with `Retry-After`; other users unaffected | Automated (pytest) | `cd proxy && python -m pytest tests/test_ratelimit_and_reports.py -k test_rate_limit` |
| n8n unreachable / 401 / invalid JSON / mismatched IDs return `502` full failed `ChatResponse` (`UPSTREAM_ERROR`) | Automated (pytest) | `cd proxy && python -m pytest tests/test_n8n_client.py` |
| n8n timeout (>60s) returns `504` full failed `ChatResponse` (`TIMEOUT`) | Automated (pytest) | `cd proxy && python -m pytest tests/test_n8n_client.py -k test_n8n_timeout` |
| `POST /api/internal/reports`: wrong secret -> `401`, bad filename / >1MB -> `400`, valid + overwrite -> `201`, storage failure -> `502` | Automated (pytest) | `cd proxy && python -m pytest tests/test_ratelimit_and_reports.py -k test_reports` |
| Startup validation fails fast when `MOCK` is not `true` and required env vars (including `REPORTS_BUCKET`) are missing | Automated (pytest) | `cd proxy && python -m pytest tests/test_ratelimit_and_reports.py -k test_startup_validation` |
| Data question renders answer + KPIs + table + chart + SQL + source + period | Manual | Open `frontend/chat.html` via Live Server (`USE_MOCK: true`), click a data suggestion |
| Arabic data question renders RTL automatically | Manual | Send `ما هو إجمالي الإيراد؟` in `frontend/chat.html` |
| Definition question renders `Grounded` badge and citations | Manual | Send `What is the commission policy?` in `frontend/chat.html` |
| `blocked` and `failed` envelopes render clearly with no internal details | Manual | Send `delete` or `fail` in `frontend/chat.html` |
| Follow-up question keeps same `session_id`; `+ New chat` generates a new `session_id` | Manual | Send two questions, inspect `sessionStorage.getItem('nx_session')`, click `+ New chat` |
| Send button disabled while loading; HTML inside response renders as plain text (`textContent`) | Manual | Observe send button during 1.3s mock delay; inspect `frontend/js/render.js` |
| `knowledge.html` and `monitoring.html` render static snapshots with working sidebar nav | Manual | Open `frontend/knowledge.html` and `frontend/monitoring.html` via Live Server |
| Real Supabase login (`signInWithPassword`), User A/B IDOR, and public sign-up disabled | Blocked: waiting for P1 | Waiting for P1: `SUPABASE_URL`, `SUPABASE_ANON_KEY`, JWT method, User A & B accounts, `chat_sessions` PK confirmation |
| Real WF-1 end-to-end data & definition queries + 60s timeout on hosted/local env | Blocked: waiting for P3 | Waiting for P3: `N8N_CHAT_WEBHOOK_URL` and `NEXORA_N8N_WEBHOOK_SECRET` |
| Real WF-7 weekly digest upload to private `REPORTS_BUCKET` | Blocked: waiting for P1 & P4 | Waiting for P1 (`REPORTS_BUCKET` name) and P4 (WF-7 trigger) |
