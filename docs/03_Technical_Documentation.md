# 03 – Technical Documentation

This document describes every component as it is in the repository. File and node names are exact, so you can search for them.

Contract: *NEXORA Integration Requirements & API Contracts v1.4.2* (`docs/reference/`). Response field `version_contract` is `"1.3"` (the chat response shape did not change in v1.4.x).

---

## 1. Component overview

| Component | Folder | Runs on | Talks to |
| --- | --- | --- | --- |
| Web App | `frontend/` | Any static web server | Supabase Auth (login only), FastAPI proxy |
| API Proxy | `proxy/` | Python 3.11+ (tested on 3.13), uvicorn | Supabase (PostgREST, Storage), n8n webhooks |
| AI Automation | `ai-automation/workflows/` | n8n | Groq, Gemini, Postgres (6 roles), Gmail, proxy |
| Data Layer | `db/` | Supabase Postgres 16 + pgvector + pg_cron | — |
| Quality & Operations | `eval/`, `prompts/`, `tools/`, WF-7, WF-8 | Node.js 22 / Python / n8n | — |

---

## 2. Web App (`frontend/`)

Static HTML, CSS and JavaScript. No build step. Libraries from CDN: Chart.js 4.4.1 (cdnjs) and `@supabase/supabase-js@2.47.10` (jsDelivr). Fonts: Inter, Plus Jakarta Sans, IBM Plex Sans Arabic.

### 2.1 Pages

| Page | Purpose | Data source |
| --- | --- | --- |
| `login.html` | Email + password sign-in with `supabase.auth.signInWithPassword`. No sign-up link, no stored password. Inline error on wrong credentials | Supabase Auth (anon key) |
| `chat.html` | Main page. Suggestion cards, chat history in the session, "+ New chat", light/dark theme | `POST /api/analyst/chat` |
| `knowledge.html` | List documents (search, filter shared/private, sort), upload PDF, view PDF, delete; polls every 4 s while a document is processing | `/api/knowledge/*` |
| `monitoring.html` | 4 KPI cards (requests, success rate, latency of issues, cost in USD), daily cost chart, requests-by-status chart, last 20 issues (filter, search). No sample numbers: if the API fails, the page says so and shows “—” | `GET /api/monitoring` |
| `reports.html` | Accordion of weekly digests; each report loads lazily into a **sandboxed iframe**; download and print | `GET /api/reports`, `GET /api/reports/{filename}` |

### 2.2 How a chat answer is shown (`js/render.js`)

| `ChatResponse` field | Display |
| --- | --- |
| `answer` | Text, direction detected automatically (`dir="auto"`, RTL for Arabic) |
| `key_numbers` | KPI cards (label, value with count-up, unit) |
| `table` | Table; `rows` are objects keyed by `columns[].key` |
| `chart` | Chart.js chart built from `table.rows` with `chart.type`, `x_key`, `y_key`; `Chart | Table` toggle |
| `sql` | Always-visible SQL block with line numbers and Copy |
| `source`, `data_period` | "Source" and "Period" lines; period shown as start → (end_exclusive − 1 day) |
| `grounded`, `citations` | "Grounded" badge and document/page list (definition answers) |
| `warnings` | Small notes under the answer |
| `status = blocked / failed` | Blocked or Failed card; Failed has **Retry** (new `request_id`) |

Extra actions: Copy answer, Copy CSV (cells starting with `= + - @` are neutralised), Download chart PNG, Copy SQL. All model text is inserted with `textContent` (no `innerHTML`).

### 2.3 Session handling (`js/auth.js`, `js/api.js`)

- `session_id` is kept in `sessionStorage` (`nx_session`) and reused for follow-ups; "+ New chat" creates a new one.
- Every request has a new `request_id` (UUID v4).
- Any `401` from the proxy redirects to `login.html`.
- `USE_MOCK: true` in `js/config.js` returns local mock answers (keywords `delete`, `fail`, `xss`, `commission`) without a proxy.

---

## 3. API Proxy (`proxy/`)

FastAPI application (`main.py`). In real mode (`MOCK` not `true`) it checks at startup that `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `REPORTS_BUCKET`, `N8N_CHAT_WEBHOOK_URL`, `NEXORA_N8N_WEBHOOK_SECRET`, `ALLOWED_ORIGIN` and one of `SUPABASE_JWT_SECRET` / `SUPABASE_JWKS_URL` are set, and lists all missing names.

### 3.1 Endpoints

| Method and path | Auth | Purpose | Success | Errors |
| --- | --- | --- | --- | --- |
| `GET /api/health` | none | Liveness | `200 {"status":"ok"}` | — |
| `POST /api/analyst/chat` | Bearer JWT | Ask a question | `200 ChatResponse` | 400, 401, 404, 429, 502, 504 |
| `POST /api/internal/reports` | `x-nexora-webhook-secret` | WF-7 uploads a digest | `201 {"path"}` | 401, 400, 502 |
| `GET /api/reports` | Bearer JWT | List digests | `200 {"reports":[{filename,date}]}` | 502 |
| `GET /api/reports/{filename}` | Bearer JWT | Digest HTML | `200 text/html` | 400, 404, 502 |
| `GET /api/knowledge/documents` | Bearer JWT | Shared documents + the user's own private documents, with chunk counts and `owned_by_me` (owner ids are not returned) | `200 {"documents":[…]}` | 502 |
| `POST /api/knowledge/upload` | Bearer JWT | Upload PDF (multipart; optional field `visibility` = `private` (default) or `shared`; ≤ 15 MB), owner = JWT `sub`, register, trigger WF-6 | `201 {"document"}` | 400, 409, 502 |
| `GET /api/knowledge/documents/{id}/view` | Bearer JWT | 15-minute signed URL for a shared or own document (path from the DB record) | `200 {"url"}` | 404 (missing or not allowed – same body), 502 |
| `DELETE /api/knowledge/documents/{id}` | Bearer JWT | Delete own document (file + row; the DELETE repeats the owner filter) | `200 {"deleted":true}` | 404 (missing or not owned – same body), 502 |
| `GET /api/monitoring` | Bearer JWT | 7 Cairo days from `audit_log`: requests = `chat_request` rows only, cost = `usd_cost`, escalations separate, unpriced calls counted | `200 {days, dailyCost, completed, blocked, failed, escalations, issues, totals, timezone, currency, source}` | 502 |

### 3.2 Chat request pipeline

`JWT check (auth.py)` → `body validation (models.py)` → `rate limit 20/min/user (ratelimit.py)` → `session ownership (sessions.py)` → `mock or n8n (mock.py / n8n_client.py)`.

- **JWT** (`auth.py`): HS256 with `SUPABASE_JWT_SECRET`, or RS256/ES256 with `SUPABASE_JWKS_URL`. `aud` must be `authenticated`; `exp` and `sub` required. `user_id = sub`.
- **Ownership** (`sessions.py`): `POST /rest/v1/chat_sessions` with `Prefer: resolution=ignore-duplicates`, then `GET … owner_id`. Different owner → `404 NOT_FOUND` "Session not found." (same as a missing session). With `MOCK=true` and no `SUPABASE_URL`, an in-memory store is used.
- **n8n client** (`n8n_client.py`): POST `InternalChatRequest` with `x-nexora-webhook-secret`, timeout `N8N_TIMEOUT_SECONDS` (default 60). The reply is validated against `ChatResponse`, and `request_id`/`session_id` must match.

### 3.3 Error mapping

| Situation | HTTP | Body | `error.code` |
| --- | --- | --- | --- |
| Missing/invalid/expired JWT, wrong audience or signature | 401 | `{"error":{code,message}}` | `UNAUTHORIZED` |
| Invalid body (bad UUID, empty or >1000-char or blank question) | 400 | error body (question never echoed) | `VALIDATION_ERROR` |
| More than 20 requests in 60 s for this user | 429 + `Retry-After` | error body | `RATE_LIMITED` |
| Session owned by another user | 404 | error body | `NOT_FOUND` |
| Ownership store unreachable | 502 | full failed `ChatResponse` | `UPSTREAM_ERROR` |
| n8n unreachable, any 4xx/5xx, invalid JSON, wrong schema, mismatched ids | 502 | full failed `ChatResponse` | `UPSTREAM_ERROR` |
| n8n did not answer in time | 504 | full failed `ChatResponse` | `TIMEOUT` |
| Workflow outcome (blocked, out of scope, guard, DB, LLM error) | 200 | `ChatResponse` with `status` blocked/failed | `UNSAFE_REQUEST`, `OUT_OF_SCOPE`, `SQL_GUARD_REJECTED`, `DATABASE_ERROR`, `LLM_ERROR` |

Technical details (URLs, stack traces, SQL errors) are logged on the server only. Exception: `knowledge.py` upload errors include the upstream response text (see Security review).

### 3.4 API contract

```ts
// Browser → proxy
type ChatRequest = {
  request_id: uuid; session_id: uuid;
  question: string;            // 1..1000 chars, not blank
  locale?: "en" | "ar";        // default "en"
  timezone?: string;           // default "Africa/Cairo"
  channel?: "web" | "slack";   // default "web"; "slack" is accepted by the contract but no channel uses it (out of scope)
};

// Proxy → n8n WF-1 (identity only from the JWT)
type InternalChatRequest = ChatRequest & { user_id: string; actor: string };

// n8n → proxy → browser (always the same shape)
type ChatResponse = {
  version_contract: "1.3";
  request_id: uuid; session_id: uuid;
  status: "completed" | "blocked" | "failed";
  intent: "data" | "definition" | "out_of_scope" | "unsafe";
  answer: string;
  key_numbers: { label: string; value: number; unit?: string }[];
  table: { columns: { key: string; label: string; type: "string"|"number"|"date"|"boolean" }[];
           rows: Record<string, unknown>[] };
  chart: { type: "bar"|"line"|"pie"; title: string; x_key: string; y_key: string } | null;
  sql: string | null;
  data_period: { start: date; end_exclusive: date } | null;
  source: string[];
  citations: { document_id: uuid; filename: string; page: number }[];
  grounded: boolean | null;
  warnings: string[];
  error: { code: ErrorCode; message: string } | null;
  execution: { duration_ms: number; row_count: number; truncated: boolean } | null;
};
```

Unavailable fields are `null` or `[]`, never removed.

---

## 4. AI Automation (n8n workflows)

All 8 files are exported with `active: false`, timezone `Africa/Cairo` (except WF-8), `callerPolicy: workflowsFromSameOwner`, and error workflow = WF-8 (WF-1 … WF-7).

### 4.1 WF-1 Main Orchestrator

| Item | Value |
| --- | --- |
| Trigger | Webhook `POST /webhook/nexora-chat`, `responseMode: responseNode` |
| Inputs | `InternalChatRequest` + header `x-nexora-webhook-secret` |
| Output | `ChatResponse` via Respond-to-Webhook nodes; audit rows; memory rows |
| Credentials | NEXORA Groq API; Postgres: Nexora Ingest (load memory), Nexora Memory (save memory), Nexora Audit; NEXORA Escalation Gmail |

Main path (node names):

1. `Chat Webhook` → `Validate Secret + InternalChatRequest` (constant-time compare; UUIDs; question 1–1000; locale; channel; actor; sets `deadline_at = now + 50 s`) → `Request Invalid?`
2. Invalid → `Build HTTP Error` → `Respond HTTP Error` (401 `UNAUTHORIZED` or 400 `VALIDATION_ERROR`).
3. Valid → `Load Chat Memory` (`SELECT role, content, sql_used FROM public.chat_memory … LIMIT 6`, credential Nexora Memory; its success **and** error outputs both go to `P-CLASSIFY Prompt`, so a memory failure continues with an empty history) → `P-CLASSIFY Prompt` → `LLM - P-CLASSIFY` → `Check First Classifier` → `Classifier Retry Needed?` → (`Retry P-CLASSIFY Once`) → `Validate Classifier`.
4. `Human Requested?` yes → `Build Human Escalation` → respond (status `blocked`, intent `out_of_scope`, error `OUT_OF_SCOPE` "Human escalation requested") + `Notify - Escalation Email` + audit.
5. `Out Of Scope Or Unsafe?` (out_of_scope, unsafe, chitchat, help, clarify) → `Build Blocked Response` (chitchat/help/clarify return `completed` with a friendly text; unsafe → `UNSAFE_REQUEST`; out of scope → `OUT_OF_SCOPE`) → respond + audit.
6. `Data Intent?` yes → `WF-2 SQL Analyst` → `SQL Candidate Ready?` → `WF-3 Safe Executor` → `SQL Retry Gate` → `SQL Correction Available?` (retry if not approved or error, attempt < 2, ≥ 30 s left) → back to WF-2 with `previous_error`, else `SQL Approved?` → `WF-5 Insight Writer` → `Assemble ChatResponse` → respond + audit + `Save Chat Memory`. Not approved → `Assemble SQL Failure ChatResponse` (`SQL_GUARD_REJECTED` → blocked; `DATABASE_ERROR`/`LLM_ERROR` → failed).
7. `Data Intent?` no (definition) → `WF-4 Knowledge Agent` → `Build Definition ChatResponse` → respond + audit + memory.
8. `Build Audit Rows` → `Audit chat_request`: one `chat_request` row, plus `escalated`, `sql_guard`/`sql_exec` per WF-3 run, and one `llm_call` per LLM call with model and tokens. Question text masked (e-mail, phone) and cut to 1000 chars.

Error paths: classifier HTTP error or invalid output after retry → `Build Classifier Failure` (`LLM_ERROR`); WF-2 failure → `Build WF2 Failure`; WF-3 failure → `Build WF3 Failure`. All three `Retry … Once` nodes (P-CLASSIFY, P-RAG, P-INSIGHT) read the original prompts from their prompt-building node and add the rejected output as correction feedback.

### 4.2 WF-2 SQL Analyst

| Item | Value |
| --- | --- |
| Trigger | Execute Workflow Trigger (called by WF-1) |
| Inputs | `question`, `timezone`, `schema_summary`, `previous_error`, `retry_attempt`, `deadline_at`, `chat_history` (the classifier's history string, `'None'` if empty) |
| Nodes | `Validate Input + Build Prompt` → `LLM - P-SQL` (Groq, 30 s, `max_completion_tokens 4096`, `reasoning_effort low`) → `Check First P-SQL` → `Retry Needed?` → `Retry P-SQL Once` (adds the validation errors and the previous output) → `Validate P-SQL Schema` |
| Output | `{sql_candidate, period, source_views, usage[], retry_attempt}` or `{error_code: "LLM_ERROR", …}` |
| Checks in code | Exact keys; `source_views` only the 3 approved views, unique; valid ISO dates and `end_exclusive > start`; views referenced in `FROM/JOIN` must equal `source_views` |

### 4.3 WF-3 Safe Executor

| Item | Value |
| --- | --- |
| Trigger | Execute Workflow Trigger (WF-1, WF-7) |
| Input | `sql_candidate`, ids, channel, actor |
| Nodes | `SQL Guard` → `Approved?` → `Execute Readonly SQL` (credential Nexora Readonly) → `Normalize Result`; rejected → `Return Rejection`; DB error → `Normalize Database Error` |
| Output | `{approved, executed_sql, columns[{key,label,type}], rows (≤1000), row_count, truncated, duration_ms, error_code, error_detail, warnings}` |

SQL Guard rules (in order): not empty; ≤ 12,000 chars; no `;`, `"`, backtick, `$`, backslash, `--`, `/* */`; must start with `SELECT` or `WITH`; no `FETCH FIRST/NEXT`, `INTO`, `UNION`, `INTERSECT`, `EXCEPT`, `RECURSIVE`; balanced parentheses; no write/DDL/admin keywords; no `SELECT *` or `x.*`; no `pg_catalog`, `information_schema`, `public.`, `customers`, `documents`, `document_chunks`, `audit_log`, `ops.`; no dangerous or metadata functions; no comma joins; every `FROM/JOIN` target is an approved view or a declared CTE; every function is on the allow-list (`sum, count, avg, min, max, round, date_trunc, extract, current_date, now, interval, case, coalesce, nullif, greatest, least, abs, lower, upper, like, ilike, row_number, rank, lag, lead`); `LIMIT` must be a positive literal; limits above 1001 are lowered to 1001; a `LIMIT 1001` is added if there is no outer limit. Results above 1000 rows are cut to 1000 with the warning "Result truncated to 1000 rows".

### 4.4 WF-4 Knowledge Agent

| Item | Value |
| --- | --- |
| Trigger | Execute Workflow Trigger (WF-1) |
| Inputs | `question`, `top_k` (1–5, default 5), `user_id` (UUID or null) |
| Nodes | `Validate WF-4 Input` → `Create Query Embedding` (Gemini `gemini-embedding-001`, `RETRIEVAL_QUERY`, 768, 15 s) → `Prepare Vector Search` (checks length 768) → `Retrieve Authorized Chunks` (`match_document_chunks`, credential Nexora Knowledge Read) → `Build Grounded Context` (similarity ≥ 0.5) → `Prepare P-RAG Prompt` → `Generate P-RAG Answer` (Groq) → `Check First P-RAG JSON` → `Retry Needed?` → `Retry P-RAG Once` → `Validate P-RAG Output` |
| Output | `{answer, grounded, citations[], abstain_reason, usage[]}` |
| Error path | Any failure → `Build WF4 Error Response` (`LLM_ERROR`) |
| Citation check | Each citation must match a retrieved `document_id` + `page` + `filename`; grounded answers need ≥ 1 citation and `abstain_reason = null` |

### 4.5 WF-5 Insight Writer

| Item | Value |
| --- | --- |
| Inputs | `question`, `columns`, `rows`, `period` |
| Nodes | `Build P-INSIGHT Prompt` → `LLM - P-INSIGHT` (Groq, 30 s) → `Check First P-INSIGHT` → `Retry Needed?` → `Retry P-INSIGHT Once` → `Validate P-INSIGHT` |
| Output | `{answer, key_numbers[], chart, caveats[], usage[]}`; WF-1 maps `caveats` to `warnings` |
| Number check | Each `key_numbers.label` must resolve to one numeric column (optionally with Sum/Avg/Min/Max/Count) or "Row count", and the value must equal the value computed in code from the rows |

### 4.6 WF-6 Ingestion

| Item | Value |
| --- | --- |
| Triggers | Webhook `POST /webhook/nexora-ingest` (header auth), Manual Trigger, Schedule every 5 minutes (sweep) |
| Input | `{document_id, signed_url, filename, checksum?, user_id?}` |
| Nodes | `Parse Webhook Payload` → `Edit IngestRequest` → `Validate IngestRequest` → `Claim Document` (`uploaded` → `processing`) → `Download PDF` (30 s) → `Check File + Checksum` (SHA-256) → `Extract Text` (per page) → `Duplicate Check` → `Chunk Text` (3,200 chars, 400 overlap, ≤ 100 pages, ≤ 2000 chunks, batches of 50) → `Embed Batch` (Gemini batch, retry 2× after 2 s) → `Merge Embeddings` (768 check) → `Save Checksum` → `Replace Chunks` → `Audit Event - Indexed` → `Audit Ingest` |
| Failure path | `Mark Failed` (status `failed` + error code) → `Audit Event - Failed` → `Audit Ingest` |
| Error codes | `INVALID_FILE`, `NO_EXTRACTABLE_TEXT`, `EMBEDDING_ERROR`, `PROCESSING_TIMEOUT` (sweep) |
| Sweep | `SELECT document_id AS id FROM ops.sweep_stuck_documents()` → one `ingest` audit row per swept document |

### 4.7 WF-7 Monday Digest

| Item | Value |
| --- | --- |
| Triggers | Schedule cron `0 8 * * 1` (Africa/Cairo), Manual Trigger |
| Nodes | `Compute Week + Queries` (last full Mon–Sun week + previous week; 5 fixed queries) → `WF-3 Safe Executor` (each) → `Collect Metrics` (week-over-week %, anomaly if ≥ ±20 %) → `Build Digest Prompt` → `LLM - P-DIGEST` (Gemini, 10 s) → `Validate Digest (1st)` → `Digest Valid?` → `Retry P-DIGEST Once` → `Validate Digest (2nd)` → `Digest Fallback` (deterministic text) → `Finalize Digest` → `Build HTML` → `POST /api/internal/reports` (retry 2×) → `Audit Event - Digest` → `Audit Digest` |
| Output | `YYYY-MM-DD_digest.html` in `REPORTS_BUCKET` |
| Number check | Every number above 10 in the summary must appear in the facts; no K/M/B abbreviations |

### 4.8 WF-8 Error Handler

| Item | Value |
| --- | --- |
| Triggers | Error Trigger (from WF-1 … WF-7), Schedule every hour |
| Error path | `Build Error Event` (masks tokens, URLs with passwords, JWTs, keys, e-mails, phones; message ≤ 200 chars) → `Insert workflow_error` → `Check Escalation` (`ops.should_escalate(NULL, workflow_name)`) → `Escalate?` → `Build Escalation Event` → `Insert escalated` |
| Hourly path | `Check Alerts` (`ops.check_alerts(5)`) → `Build Threshold Alerts` → `Insert Threshold Alert` (an `escalated` row named `WF-8 Alert: <code>`) |
| Notifications | None – rows are written to `audit_log` only |

---

## 5. Database (`db/`)

### 5.1 Schemas and tables

| Schema | Objects |
| --- | --- |
| `public` | `properties`, `agents`, `customers` (PII), `sales`, `documents`, `document_chunks` (`vector(768)`, HNSW cosine), `chat_sessions`, `audit_log`, `chat_memory` (WF-1 memory, migration 010), `n8n_chat_histories` (legacy) |
| `analytics` | `v_sales`, `v_agents`, `v_properties` (no PII; `security_invoker = false`, `security_barrier = true`, owner `nexora_views_owner`) |
| `ops` | `model_prices`, `v_daily_cost`, `v_daily_health`, `v_recent_issues`, functions |

Business rules (`db/data_dictionary.md`): revenue = `SUM(sale_price)` of `completed` sales; currency EGP; calendar quarters; half-open periods `[start, end_exclusive)`; timezone Africa/Cairo.

Seed (`db/seed.sql`, deterministic): 420 sales 2025-01-02 … 2026-10-31 (352 completed, 30 pending, 38 cancelled), 460 properties, 12 agents in 3 teams, 300 fake customers; **February 2026 has no sales** (empty-period test).

### 5.2 Roles and Row Level Security

| Role | Used by | Can do |
| --- | --- | --- |
| `nexora_readonly` | WF-3 | SELECT on the 3 analytics views; login settings: `statement_timeout 8s`, read-only transactions, `search_path analytics`, idle-in-transaction 30 s |
| `nexora_audit` | WF-1, WF-6, WF-7, WF-8 | INSERT on `audit_log` only (no SELECT → no `RETURNING`); EXECUTE `should_escalate`, `check_alerts` |
| `nexora_ops_read` | Admin queries / direct DB tools | SELECT on the 3 ops views (read-only, 10 s). The proxy cannot use it: `ops` is not exposed through PostgREST, so `monitoring.py` applies the view rules to `audit_log` |
| `nexora_knowledge_read` | WF-4 | EXECUTE `match_document_chunks` only |
| `nexora_ingest` | WF-6 | SELECT `documents`; UPDATE of status columns; EXECUTE `replace_document_chunks`, `sweep_stuck_documents` |
| `nexora_memory` | WF-1 (`Load/Save Chat Memory`) | SELECT, INSERT on `chat_memory` (migration 010) and on the legacy `n8n_chat_histories` |
| `nexora_views_owner` (NOLOGIN) | owns views | SELECT on `sales`, `properties`, `agents`, `audit_log` |
| `service_role` (Supabase) | Proxy only | Bypasses RLS: sessions, documents, storage, monitoring |

RLS is enabled on every public table and on `ops.model_prices`. `anon` and `authenticated` lose all grants (tests API-anon-1…6, API-authenticated-1…6).

### 5.3 Functions and jobs

| Function | Purpose |
| --- | --- |
| `match_document_chunks(vector, int, uuid)` | Top-K (1–50) chunks of indexed documents that are shared or owned by the user; NULL user = shared only |
| `replace_document_chunks(uuid, jsonb)` | Locks the document, replaces all chunks, marks it `indexed`, returns the count – one transaction |
| `ops.sweep_stuck_documents()` | `processing` > 10 min → `failed / PROCESSING_TIMEOUT`; returns ids |
| `ops.should_escalate(session, workflow)` | Rule 1: same workflow failed 3× in 10 min. Rule 2: last 3 requests of a session were `UNSAFE_REQUEST`/`SQL_GUARD_REJECTED` |
| `ops.check_alerts(limit_usd)` | `FAILED_RATE_ABOVE_20_PCT_1H`, `DAILY_COST_ABOVE_LIMIT` |
| `ops.mask_pii(text)` + `audit_log` BEFORE INSERT trigger | Masks e-mails and phone numbers; fills `usd_cost` from `ops.model_prices` |
| `ops.apply_retention()` (pg_cron `nexora-retention`, daily 01:00 UTC) | Clears `audit_log.question` after 30 days; deletes chat memory after 30 days |

All `SECURITY DEFINER` functions use `search_path = ''` and fully qualified names; EXECUTE is revoked from PUBLIC and granted per role.

### 5.4 Monitoring views

| View | Columns |
| --- | --- |
| `ops.v_daily_cost` | `day` (Cairo), `model`, `requests`, `tokens_in`, `tokens_out`, `cost_usd` |
| `ops.v_daily_health` | `day`, `requests`, `completed`, `blocked`, `failed`, `p95_duration_ms`, `escalations` |
| `ops.v_recent_issues` | last 20 blocked/failed `chat_request`: `created_at`, `request_id`, `status`, `error_code`, `duration_ms` |

---

## 6. Deployment

| Part | Recommended | Notes |
| --- | --- | --- |
| Database | Supabase project (any region – TBD) | Run migrations 001–010, `model_prices.sql`, seed (demo only); set role passwords; disable sign-up |
| n8n | n8n Cloud or self-hosted (Docker) | Import order WF-8 → WF-3 → WF-2 → WF-5 → WF-4 → WF-6 → WF-7 → WF-1; set credentials and placeholders |
| Proxy | Small VPS or container, `uvicorn main:app` behind HTTPS | **One process** (in-memory rate limit); must be reachable by WF-7 |
| Web app | Any static host | Set `API_BASE_URL`, `SUPABASE_URL`, `SUPABASE_ANON_KEY`; set `ALLOWED_ORIGIN` on the proxy |

Deployed URLs: TBD – to be confirmed.

---

## 7. Prompt library and evaluation

- Prompts: `prompts/*.md`, generated from the workflows with `python tools/extract_prompts.py`; documented in `docs/04_Prompt_Library.md`.
- Eval set: `eval/eval_set.csv` (42 cases); offline guard test: `eval/guard_tests.mjs`; results in `docs/07_Testing_and_Evaluation.md`.

---

## 8. Prototype state vs hardened / production

| Area | Prototype (this repository) | Hardened / production target |
| --- | --- | --- |
| Hosting | Proxy on localhost by default; deploy URL TBD | HTTPS proxy and web app on managed hosting; health checks |
| Rate limiting | In-memory, one process | Shared store (e.g. Redis) for many processes |
| Secrets | WF-1 secret in a Code node constant (placeholder in Git) | n8n credential/variable; rotation every 90 days |
| CORS | `ALLOWED_ORIGIN`; any `localhost` port only when `ALLOWED_ORIGIN` is a localhost origin | Exact production origins only |
| Chat memory | Migration 010 + Nexora Memory credential + error fallback (DB-tested; live n8n check pending) | Verified in the live instance |
| Follow-ups | `chat_history` passed to WF-2 (offline-tested; live check pending) | Follow-up eval ≥ 3/4 |
| Monitoring page | Real data only, view rules applied to `audit_log`; Groq / flash-lite prices not set (shown as unpriced) | Verified prices for every model |
| Alerts | Audit rows only | Future Notification Integrations (e.g. e-mail from WF-8) |
| Escalation rule 2 | In DB, not called | WF-1 calls `should_escalate(session_id, …)` |
| Knowledge access | Owner/shared checks on list, view and delete; private by default; “Share with all users” option | Admin role for shared-document management |
| Timeouts | LLM nodes 30 s | Contract budget: classify 6 s, SQL 12 s, insight 10 s |
| RAG threshold | Fixed 0.5 ("TODO tune") | Tuned on the eval set |
| Environments | One | Dev and prod (contract §13) |
| Evaluation | Eval set ready, LLM run pending | Eval gate on every prompt/model change; results stored per run |
| Channels | Web + e-mail escalation | Future Notification Integrations |
| OCR | Not supported | Optional OCR step for scanned PDFs |
