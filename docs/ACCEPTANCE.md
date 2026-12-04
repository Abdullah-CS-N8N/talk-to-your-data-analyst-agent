# NEXORA – Web App & Proxy Acceptance Checklist

Verification checklist for the Web App & API Proxy (contract Appendix F15 items plus the chat states).

> **Re-run on 2026-12-04:** `cd proxy && python -m pytest -q` → **76 passed** (Python 3.13). The automated rows below are covered by that run. Rows marked *Pending (live)* need the deployed Supabase project and n8n instance.

## 1. Automated & Manual Verification Matrix

| Item | Status | Result | Verification Method / Command |
| :--- | :--- | :--- | :--- |
| `GET /api/health` returns `{"status": "ok"}` | Automated (pytest) | Pass | `cd proxy && python -m pytest tests/test_mock_and_health.py -k test_health` |
| Mock mode echoes `request_id` and `session_id` with valid `ChatResponse` v1.3 | Automated (pytest) | Pass | `cd proxy && python -m pytest tests/test_mock_and_health.py -k test_mock_chat` |
| Validation errors (empty question, >1000 chars, bad UUID) return `400 VALIDATION_ERROR` without echoing question | Automated (pytest) | Pass | `cd proxy && python -m pytest tests/test_mock_and_health.py -k test_validation` |
| CORS allows only `ALLOWED_ORIGIN` | Automated (pytest) | Pass | `cd proxy && python -m pytest tests/test_mock_and_health.py -k test_cors` |
| Missing, malformed, expired, wrong-audience, or wrong-signature JWT returns `401 UNAUTHORIZED` | Automated (pytest) | Pass | `cd proxy && python -m pytest tests/test_auth_and_ownership.py -k test_jwt` |
| User B accessing User A's `session_id` returns `404 NOT_FOUND` (IDOR protection) without revealing existence; same user twice gets `200` | Automated (pytest) | Pass | `cd proxy && python -m pytest tests/test_auth_and_ownership.py -k test_ownership` |
| Browser-supplied `user_id` or `actor` is ignored; `InternalChatRequest` uses JWT `sub` | Automated (pytest) | Pass | `cd proxy && python -m pytest tests/test_acceptance_gaps.py -k test_browser_identity_ignored` |
| Rate limit: 21st request in 1 minute returns `429 RATE_LIMITED` with `Retry-After`; other users unaffected | Automated (pytest) | Pass | `cd proxy && python -m pytest tests/test_ratelimit_and_reports.py -k test_rate_limit` |
| n8n unreachable / 401 / invalid JSON / mismatched IDs return `502` full failed `ChatResponse` (`UPSTREAM_ERROR`) | Automated (pytest) | Pass | `cd proxy && python -m pytest tests/test_n8n_client.py` |
| n8n timeout (>60s) returns `504` full failed `ChatResponse` (`TIMEOUT`) | Automated (pytest) | Pass | `cd proxy && python -m pytest tests/test_n8n_client.py -k test_n8n_timeout` |
| `POST /api/internal/reports`: wrong secret -> `401`, bad filename / >1MB -> `400`, valid + overwrite -> `201`, storage failure -> `502` | Automated (pytest) | Pass | `cd proxy && python -m pytest tests/test_ratelimit_and_reports.py -k test_reports` |
| Startup validation fails fast when `MOCK` is not `true` and lists ALL missing required variables (including `REPORTS_BUCKET`) | Automated (pytest) | Pass | `cd proxy && python -m pytest tests/test_acceptance_gaps.py -k test_startup_validation_lists_all_missing` |
| Error responses (`401`, `400`, `404`, `429`, `502`, `504`, reports `401`/`400`/`502`) never leak secrets, URLs, tokens, or stack traces | Automated (pytest) | Pass | `cd proxy && python -m pytest tests/test_acceptance_gaps.py -k test_error_responses_never_leak_secrets` |
| No password, secret, `service_role`, or n8n URL in `frontend/` or in the repo; only `proxy/.env.example` tracked | Manual | Pass | `grep -rnE "service_role\|webhook_secret\|n8n\|innerHTML\|password" frontend/` ; `grep -rnE "eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+" --exclude-dir=.git --exclude-dir=.venv --exclude="*.pdf" .` ; `git ls-files \| grep -E "\.env"` |
| Anon key cannot read any table; public sign-up disabled | Database test (local) + Manual (Supabase) | Pass locally / Pending (live) | DB tests API-anon-1..6 and API-authenticated-1..6 pass locally (`db/tests/run_all.sql`). On Supabase: re-run the suite and confirm Auth › Providers › Email › "Allow new users to sign up" is off |
| Wrong credentials are rejected with an inline error; any `401` redirects to `login.html` | Manual | Pending (live) | Needs two Supabase Auth users (A and B). `401` redirect is implemented in `frontend/js/api.js` |
| Data question renders answer + KPIs + table + chart + SQL + source + period | Manual | Pending | Open `frontend/chat.html` via Live Server (`USE_MOCK: true`), click a data suggestion |
| Arabic data question renders RTL automatically | Manual | Pending | Send `ما هو إجمالي الإيراد؟` in `frontend/chat.html` |
| Definition question renders `Grounded` badge and citations | Manual | Pending | Send `What is the commission policy?` in `frontend/chat.html` |
| `blocked` and `failed` envelopes render clearly with no internal details | Manual | Pending | Send `delete` or `fail` in `frontend/chat.html` |
| Truncated result (`truncated=true` + warning) and human-request blocked card render correctly | Manual | Pending (live) | Mock warning renders in `frontend/chat.html`; check again with WF-1 running |
| With the proxy stopped or n8n unreachable, the UI shows a Failed card and stays usable | Manual | Pending | Set `USE_MOCK: false` with proxy stopped, send a question, verify Failed card and composer re-enables |
| Follow-up question keeps same `session_id`; `+ New chat` generates a new `session_id` | Manual | Pending | Send two questions, inspect `sessionStorage.getItem('nx_session')`, click `+ New chat` |
| Send button disabled while loading | Manual | Pending | Observe send button during 1.3s mock delay |
| XSS check: HTML inside `answer`, `warnings`, and `table` renders as literal text (`textContent`) and no alert fires | Manual | Pending | Under `USE_MOCK: true`, send `xss` in `frontend/chat.html`; verify `<img src=x onerror=alert(1)>` appears as literal text in answer, table cell, and warning with no alert |
| `knowledge.html` and `monitoring.html` render static snapshots with working sidebar nav | Manual | Pending | Open `frontend/knowledge.html` and `frontend/monitoring.html` via Live Server |
| `USE_MOCK` is `false` and `API_BASE_URL` points to the real proxy before delivery | Manual (final checklist) | Pending | Inspect `frontend/js/config.js` before final handoff |
| Real WF-1 end-to-end data & definition queries + 60s timeout on hosted/local env | Manual | Pending (live) | Needs `N8N_CHAT_WEBHOOK_URL` and `NEXORA_N8N_WEBHOOK_SECRET` set on the proxy and WF-1 active. Needs migration 010 (`chat_memory`) applied |
| Real WF-7 weekly digest upload to private `REPORTS_BUCKET` | Manual | Pending (live) | Needs `REPORTS_BUCKET` and WF-7 `REPLACE_WITH_PROXY_BASE_URL` set; run WF-7 with its Manual Trigger |
