# NEXORA – P2 Work Plan (Dashboard & Proxy)

Owner: Abdalla (P2). Branch: `feat/abdalla-p2-dashboard-proxy`.
Source of truth: NEXORA contracts v1.4.2 (Appendix F > D > rest) and the P2 Requirements v2.
Scope: static HTML/JS frontend + thin FastAPI proxy. Chat is the only dynamic page.

## Ground rules (apply to every step)
1. Work only in the opened folder, on the feature branch. Never touch `main`. No worktrees, no copies elsewhere.
2. Do not create or edit `contracts/`, `n8n/`, `db/`, `prompts/`, `eval/` (other teammates own them).
3. One step at a time. Finish the step, run its checks, commit, summarize, then STOP and wait for approval.
4. One commit per step, message format `type(scope): summary`.
5. Never invent values (bucket name, JWT method, URLs, secrets). If a value is missing, list it and ask.
6. Contract: ChatRequest/ChatResponse per Appendix A, `contract_version` "1.3", error codes per A.1, `table.rows` are objects, unavailable fields are `null`/`[]`, never removed.
7. Security: no secret, `service_role`, n8n URL or webhook secret in `frontend/`. Browser config = `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `API_BASE_URL` only. `.env` is gitignored; commit `.env.example` with names only. Render every response string with `textContent`.
8. `user_id` comes only from the verified JWT (`sub`). Ignore any identity sent by the browser.

## What I need from teammates (blocking items)
| Needed for step | From | Item |
|---|---|---|
| 4 | P1 | Supabase URL + anon key, two Auth users (A and B), public sign-up disabled |
| 4 | P1 | JWT verification method: JWKS URL or JWT secret |
| 4 | P1 | `chat_sessions` table (session_id PK, owner_id, channel, created_at) + service-role write access |
| 6 | P1 | Exact name of the private reports bucket (goes in `REPORTS_BUCKET`, never hardcoded) |
| 5 | P3 | WF-1 webhook URL + webhook secret; Mock B.1 reachable on it |
| 6 | P4 | WF-7 posts to `POST /api/internal/reports` with the same secret header |
| 7 | P1 | Indexed documents list and a monitoring snapshot (static) |
| all | team | Hosting decision for FastAPI and n8n (localhost vs hosted; tunnel if one is local) |

## Steps

### Step 1 – Review architecture doc
- Print sections 4–8 of `docs/ARCHITECTURE.md` and fix anything that conflicts with the rules above.
- Must confirm: 502/504 return a FULL ChatResponse (status=failed); 400/401/404/429 return `{error:{code,message}}`; reports bucket comes from `REPORTS_BUCKET`; ownership = insert-ignore-conflict then read `owner_id` and compare; no secrets in the frontend env table; open questions are listed, not guessed.
- Done when: I approve the doc. No code yet.

### Step 2 – Proxy skeleton on mock
- Files: `proxy/main.py`, `models.py`, `mock.py`, `requirements.txt`, `.env.example`, `README.md`.
- `models.py`: Pydantic models for ChatRequest, InternalChatRequest, ChatResponse, error shape.
- `mock.py`: with `MOCK=true`, return Appendix B.1 but echo the client's `request_id` and `session_id`.
- `main.py`: `GET /api/health` (status only), `POST /api/analyst/chat` on the mock path, CORS limited to `ALLOWED_ORIGIN` (GET/POST; Authorization + Content-Type).
- Keep dependencies minimal (fastapi, uvicorn, pydantic, httpx; add others only when a step needs them).
- Checks: `pytest` for mock mode (ids echoed, valid shape) and health; run command documented in the README.
- Done when: `uvicorn` starts and the curl example in the README returns the mock.

### Step 3 – Frontend split, still on mock
- Split `frontend/chat.html` into `chat.html`, `css/style.css`, `js/config.js`, `js/api.js`, `js/render.js`. Visual design and behavior stay identical.
- First verify with `USE_MOCK=true` (no proxy), then with `USE_MOCK=false` against the proxy running `MOCK=true`.
- Done when: both modes render all mock states (data, blocked, failed, definition) the same way.

### Step 4 – Login, JWT, ownership  (needs P1 items)
- Frontend: `login.html` (same style), `js/auth.js` using `supabase.auth.signInWithPassword`; no hardcoded password; no sign-up link; inline error on failure; any 401 redirects to `login.html`; signed-in email shown in the sidebar; chat sends `Authorization: Bearer <JWT>`.
- Proxy: `auth.py` verifies signature, `exp`, `aud=authenticated`; `user_id` from `sub`. Support `SUPABASE_JWKS_URL` or `SUPABASE_JWT_SECRET`, whichever is set. Add ownership check on `chat_sessions` (foreign session -> 404 NOT_FOUND, never revealing it exists).
- Checks: pytest for 401 (missing/invalid/expired token), 400 (bad body), 404 (user B using user A's session_id). Manual: log in as A and B.
- Done when: B cannot read or use A's session, and the browser holds no password or secret.

### Step 5 – Real n8n  (needs P3 items)
- `proxy/n8n_client.py`: POST `InternalChatRequest` (user_id from JWT, actor=user_id, channel=web) to `N8N_CHAT_WEBHOOK_URL` with `x-nexora-webhook-secret`, 60 s timeout.
- n8n down / invalid reply / secret rejected -> 502 full ChatResponse (UPSTREAM_ERROR). No reply in 60 s -> 504 full ChatResponse (TIMEOUT). Technical details go to the server log only.
- Validate n8n's reply against the ChatResponse model before passing it through.
- Checks: pytest for 502 (unreachable) and 504 (slow stub); manual run against the real WF-1.
- Done when: a real data question shows answer + KPIs + table + chart + SQL + source + period in the UI.

### Step 6 – Rate limit and reports  (needs P1 bucket name)
- `ratelimit.py`: in-memory, 20 req/min per user -> 429 RATE_LIMITED. Document that the proxy must run as a single process without `--reload` during tests.
- `reports.py` + `POST /api/internal/reports`: no JWT; `hmac.compare_digest` on `x-nexora-webhook-secret` (wrong -> 401); filename must match `^\d{4}-\d{2}-\d{2}_digest\.html$` and html <= 1 MB (else 400 VALIDATION_ERROR); save to the private bucket from `REPORTS_BUCKET` with the service role, overwriting; success 201 `{path}`; storage failure 502 UPSTREAM_ERROR.
- Checks: pytest for 429, reports 401/400/201.
- Done when: a valid report appears in the private bucket and re-sending overwrites it.

### Step 7 – Static pages
- `knowledge.html`: table of indexed documents from a hardcoded array (file, visibility, chunks, status).
- `monitoring.html`: KPI cards, two charts, last-20-issues table from a hardcoded snapshot.
- Mark the data as static in a code comment. Same visual style. No upload UI, no extra endpoints.

### Step 8 – Full verification and delivery
- Create `docs/ACCEPTANCE.md` with pass/fail for each Appendix F15 item, plus: data question, definition question (citations + grounded), blocked, failed, follow-up on the same `session_id`, new chat gives a new `session_id`, send button disabled while loading, HTML inside a response shows as text, n8n stopped -> failed card and the UI keeps working.
- Security sweep: grep `frontend/` for `service_role`, webhook secret, n8n URL, any password; check `.gitignore` and that only `.env.example` is tracked. Anon key must not read any table and public sign-up must be off (ask P1 to confirm).
- Finish the README (run the frontend with Live Server, the proxy with `uvicorn`, env variable table, how to test).
- Done when: every item in ACCEPTANCE.md passes or is explicitly marked blocked with the reason.

## Definition of done (P2)
Data question works end to end; definition question shows citations; blocked/failed render clearly with no internals; follow-up works; login rejects bad credentials; no JWT -> 401; user B on A's session -> 404; reports 401/400/201; n8n down -> failed envelope; no secrets in the browser or on GitHub.
