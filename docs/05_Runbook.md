# 05 – Operations Runbook

For the person who keeps NEXORA running. It describes what the system **really** does today; gaps are marked **Gap** with the fix from `DELIVERABLES_CHECKLIST.md`.

## 1. What to watch

### 1.1 Monitoring sources

| Source | What it shows | Who can read it |
| --- | --- | --- |
| `ops.v_daily_health` | Per Cairo day: requests, completed, blocked, failed, p95 duration, escalations | `nexora_ops_read` |
| `ops.v_daily_cost` | Per day and model: requests, tokens in/out, cost USD | `nexora_ops_read` |
| `ops.v_recent_issues` | Last 20 blocked or failed requests with error code and duration | `nexora_ops_read` |
| Web app → Monitoring page | 7-day requests by status, last 20 issues, KPI cards | Signed-in users (via `GET /api/monitoring`) |
| n8n → Executions list | Every workflow run, with the failing node | n8n admin |
| `audit_log` (`workflow_error`, `escalated` rows) | Errors and escalations written by WF-8 | via `nexora_views_owner` views or an admin query |
| Proxy logs (stdout) | Upstream errors, timeouts, storage failures (no secrets) | Server admin |

The Monitoring page applies the same rules as the `ops` views (requests = `chat_request` rows, cost = `usd_cost`, Cairo days) and never shows sample numbers. LLM calls whose model has no price in `ops.model_prices` are listed as “unpriced calls”. For a direct check, use the views:

```sql
-- as nexora_ops_read
SELECT * FROM ops.v_daily_health ORDER BY day DESC LIMIT 7;
SELECT * FROM ops.v_daily_cost   ORDER BY day DESC, model LIMIT 20;
SELECT * FROM ops.v_recent_issues;
```

### 1.2 Alerts and thresholds

| Alert | Rule | Where it runs | What happens today |
| --- | --- | --- | --- |
| `FAILED_RATE_ABOVE_20_PCT_1H` | Failed `chat_request` > 20 % in the last hour | `ops.check_alerts`, called hourly by WF-8 | An `escalated` row named `WF-8 Alert: FAILED_RATE_ABOVE_20_PCT_1H` |
| `DAILY_COST_ABOVE_LIMIT` | Today's `usd_cost` sum > limit | Same; limit hard-coded to **5 USD** in WF-8 `Check Alerts` | Same, `WF-8 Alert: DAILY_COST_ABOVE_LIMIT` |
| Repeated workflow failure | Same workflow had 3 `workflow_error` rows in 10 minutes | `ops.should_escalate(NULL, workflow)` in WF-8 | An `escalated` row |
| Session abuse | Last 3 requests of a session were `UNSAFE_REQUEST`/`SQL_GUARD_REJECTED` | `ops.should_escalate(session, …)` rule 2 | **Gap:** no workflow calls it with a session id |

**Gap (checklist 2.7):** WF-8 sends no notification (Future Notification Integrations). Until a notification node is added, check `escalations` in `ops.v_daily_health` every morning.

**Note:** `DAILY_COST_ABOVE_LIMIT` can only fire when `ops.model_prices` contains the exact model names written by n8n (`openai/gpt-oss-120b`, `gemini-3.5-flash-lite`, `gemini-embedding-001`).

### 1.3 Suggested health targets (pilot)

| Metric | Green | Amber – investigate | Red – act now |
| --- | --- | --- | --- |
| Failed rate (1 h) | < 5 % | 5–20 % | > 20 % (alert) |
| p95 duration | < 20 s | 20–45 s | > 45 s (close to the 50 s workflow budget / 60 s proxy timeout) |
| Daily cost | < 50 % of limit | 50–100 % | > limit (alert) |
| Documents in `processing` | 0 | any for > 5 min | any for > 10 min (swept to `failed`) |

These targets are proposals – confirm after the first live week.

## 2. Retries and timeouts (built in)

| Where | Behaviour |
| --- | --- |
| Proxy → WF-1 | One call, timeout `N8N_TIMEOUT_SECONDS` (default 60 s). No automatic retry. Timeout → 504 `TIMEOUT`; other failure → 502 `UPSTREAM_ERROR`. The web app shows a Failed card with **Retry** (new `request_id`). |
| WF-1 deadline | `deadline_at = start + 50 s` |
| LLM output invalid (all prompts) | One more call. P-SQL and P-DIGEST include the rejection reason; P-CLASSIFY, P-RAG, P-INSIGHT resend the same prompt. Still invalid → `LLM_ERROR`. |
| LLM HTTP error / timeout | Each LLM node has a 30 s timeout (P-DIGEST 10 s). Error output → controlled failure (`LLM_ERROR`); no automatic HTTP retry on chat prompts. |
| SQL guard rejection or DB error | WF-1 `SQL Retry Gate`: up to **2** corrections through WF-2, only if ≥ 30 s remain before the deadline. Then the best failure is returned (`SQL_GUARD_REJECTED` → blocked, `DATABASE_ERROR`/`LLM_ERROR` → failed). |
| DB statement | `nexora_readonly` statement timeout 8 s |
| WF-6 embeddings | `Embed Batch` retries 2× with 2 s wait |
| WF-7 report upload | `POST /api/internal/reports` retries 2× with 2 s wait |

**Gap:** contract §4.7 budgets are tighter than the node timeouts (classify 6 s, SQL 12 s, insight 10 s vs 30 s). The three `Retry … Once` nodes resend the original prompt plus the rejected output (fixed 2026-12-04; offline-tested, live check pending).

## 3. Fallback behaviour

| Failure | What the user sees |
| --- | --- |
| Proxy cannot reach n8n | Failed card "The data analyst service is currently unavailable. Please try again later." |
| Classifier fails | Failed card "The request could not be classified right now." (Arabic version for Arabic locale) |
| SQL cannot be produced or run safely | Blocked/Failed card with a safe message, no SQL error text |
| Insight writer fails | Status `failed`, but the **table and SQL are still returned** ("The analysis could not be generated reliably.") |
| Knowledge agent fails | Failed card "The knowledge answer could not be generated right now." |
| No supporting document | `grounded=false`, no citations, "I could not find sufficient reliable information…" |
| Digest LLM fails twice | Digest still published with a deterministic summary built from the SQL numbers (`summary_source = fallback`) |
| Some digest metrics fail | Listed as "could not be computed" |
| Mock mode | `USE_MOCK: true` (web app) or `MOCK=true` (proxy) to demo the UI without any backend |

## 4. Human escalation

```mermaid
flowchart LR
    Q["User question"] --> C{"P-CLASSIFY<br/>wants_human?"}
    C -- yes --> E["Build Human Escalation<br/>status blocked · OUT_OF_SCOPE"]
    E --> U["User sees: request escalated<br/>to a human team member"]
    E --> G["Gmail: NEXORA Escalation e-mail<br/>question · user id · request id · session · time"]
    E --> A["audit_log: chat_request + escalated"]
    W["Any WF-1…WF-7 error"] --> W8["WF-8 Error Handler"]
    W8 --> L["audit_log: workflow_error"]
    W8 --> S{"should_escalate<br/>3 failures in 10 min?"}
    S -- yes --> X["audit_log: escalated"]
    H["Hourly"] --> CA{"check_alerts"} -- fired --> X
```

### 4.1 Procedure for the person on duty

1. **E-mail received** ("[NEXORA Escalation] Urgent Human Support Needed"): reply to the user within one working day (pilot target). Find context with the request id (`audit_log.request_id`).
2. **`escalated` row from WF-8:** open n8n → Executions, filter the workflow named in `workflow_name`, open the latest failed run, read the failing node. Follow the matching playbook in §5.
3. **Threshold alert row:** follow playbook 5.4 (cost) or 5.1–5.3 (failure rate).
4. Write a short note (date, cause, fix) in the team's incident log (location TBD).

## 5. Incident playbooks

### 5.1 n8n is down or WF-1 does not answer

- **Symptoms:** every chat shows a Failed card; proxy logs `n8n connection error` or `n8n returned HTTP 5xx`; 504 after 60 s.
- **Check:** open the n8n URL; check WF-1 is **active**; check the last WF-1 execution.
- **Fix:** restart n8n; re-activate WF-8, child workflows, then WF-1; confirm the secret in WF-1 equals `NEXORA_N8N_WEBHOOK_SECRET`.
- **Chat memory:** a failure in `Load Chat Memory` no longer stops WF-1 (it continues with an empty history). If answers never use the previous question, check that migration 010 ran and that `Load/Save Chat Memory` use the **Nexora Memory** credential: `SELECT count(*) FROM public.chat_memory` should grow by 2 per answered question.
- **Verify:** ask "Total revenue in Q2 2026" → 518,284,000 EGP on the seed data.
- **Workaround for a demo:** switch the web app to `USE_MOCK: true`.

### 5.2 LLM provider is down or rate-limited (Groq / Gemini)

- **Symptoms:** `LLM_ERROR` answers; n8n shows HTTP 401/429/5xx on `LLM - …` nodes; insight failures while tables still appear.
- **Check:** provider status page; API key valid in the n8n credential; rate-limit headers in the failed node output.
- **Fix:** wait or switch to a paid tier / new key; reduce load. To change the model, edit the model name in the HTTP nodes **and** add it to `ops.model_prices`, then run the eval set before going back to users.
- **Users still get:** tables and SQL when only WF-5 fails; the digest fallback text on Mondays.

### 5.3 Database is down or slow

- **Symptoms:** `DATABASE_ERROR`; 502 "Unable to verify session ownership"; WF-3 errors; monitoring page fails.
- **Check:** Supabase status and project health; connection limits; slow queries (`statement_timeout` 8 s on `nexora_readonly`).
- **Fix:** restore the project; check role passwords were not changed; check pooler connection strings (`sslmode=require`).
- **Verify:** `psql "$SUPABASE_DB_READONLY_URL" -c "SELECT count(*) FROM analytics.v_sales"` → 420 on the seed.

### 5.4 Cost spike

- **Symptoms:** `WF-8 Alert: DAILY_COST_ABOVE_LIMIT`; `ops.v_daily_cost` jumps.
- **Check:**
  ```sql
  SELECT model, sum(tokens_in), sum(tokens_out), sum(cost_usd)
  FROM ops.v_daily_cost WHERE day = (now() AT TIME ZONE 'Africa/Cairo')::date GROUP BY model;
  ```
  Then look for one actor with many requests (admin query on `audit_log` grouped by `actor`).
- **Causes:** a loop or script calling the API; very long documents in RAG; retries on every request after a prompt change.
- **Fix:** disable the user in Supabase Auth; lower the proxy rate limit (code change: `SlidingWindowRateLimiter(max_requests=…)`); revert the last prompt change; temporarily deactivate WF-1.

### 5.5 Stuck or failed documents

- **Symptoms:** Knowledge page shows "processing" for a long time; documents in `failed`.
- **Automatic:** WF-6 `Schedule - Sweep (every 5 min)` runs `ops.sweep_stuck_documents()`: any document in `processing` for more than 10 minutes becomes `failed / PROCESSING_TIMEOUT`, and an `ingest` audit row is written. Worst case: about 15 minutes.
- **Check:**
  ```sql
  SELECT id, filename, status, error_code, error_message, processing_started_at
  FROM public.documents WHERE status IN ('processing','failed') ORDER BY uploaded_at DESC;
  ```
- **By error code:** `INVALID_FILE` → not a valid PDF, duplicate, download failed or > 100 pages; `NO_EXTRACTABLE_TEXT` → scanned PDF (OCR not supported); `EMBEDDING_ERROR` → Gemini failed or wrong dimension; `PROCESSING_TIMEOUT` → workflow stopped.
- **Fix:** correct the file, delete the failed document on the Knowledge page, upload again. To re-run one document by hand: set it back to `uploaded` (as an admin) and run WF-6 with its Manual Trigger and the document payload.

### 5.6 Users cannot log in / 401 everywhere

- **Check:** Supabase Auth user exists and is confirmed; proxy JWT setting matches the project (`SUPABASE_JWT_SECRET` for HS256 or `SUPABASE_JWKS_URL` for asymmetric keys); clock on the proxy server is correct (`exp`).

### 5.7 Weekly digest missing on Monday

- **Check:** WF-7 execution at 08:00 Cairo; `POST /api/internal/reports` result (401 = wrong secret credential, 400 = filename/size, 502 = storage); `REPORTS_BUCKET` exists.
- **Fix:** run WF-7 with the Manual Trigger after fixing. Re-sending overwrites the same file.

## 6. Routine checks

### Daily (5 minutes)

- [ ] `ops.v_daily_health` for yesterday: failed rate, p95, escalations.
- [ ] Escalation e-mails answered.
- [ ] n8n Executions: any red runs in WF-1 … WF-8.
- [ ] No documents stuck in `processing`.

### Weekly (20 minutes)

- [ ] Monday digest present on the Reports page.
- [ ] `ops.v_daily_cost` for the week vs budget.
- [ ] Review `ops.v_recent_issues` – group by `error_code`, look for patterns.
- [ ] Spot-check 5 real answers: SQL matches the question, period correct.
- [ ] After any prompt/model change: run `eval/eval_set.csv`, save `eval/YYYYMMDD_results.md`.

### Monthly / quarterly

- [ ] Re-run `db/tests/run_all.sql` and `eval/guard_tests.mjs`.
- [ ] Review Supabase Auth users (remove leavers).
- [ ] Rotate secrets every 90 days (§7) – contract §11.2.
- [ ] Check provider prices and update `ops.model_prices`.
- [ ] Confirm retention ran: `SELECT count(*) FROM audit_log WHERE question IS NOT NULL AND created_at < now() - interval '30 days'` → 0.

## 7. Secret rotation procedure

| Secret | Where to change | Steps |
| --- | --- | --- |
| `NEXORA_N8N_WEBHOOK_SECRET` | Proxy env, WF-1 Code node constant, n8n credential "NEXORA Internal Webhook Secret", WF-6 header auth credential | Generate a new random value → update n8n first → update the proxy env → restart the proxy → test chat, upload and a manual digest |
| Supabase service role key | Proxy env | Rotate in Supabase → update env → restart |
| DB role passwords | n8n Postgres credentials | `ALTER ROLE … PASSWORD` → update the matching credential → test the workflow |
| Groq / Gemini keys | n8n credentials | Create new key → update credential → revoke old key |
| Gmail OAuth | n8n credential | Re-authorise |

Rotate immediately after any suspected leak, then check `audit_log` for unusual activity.

## 8. Stuck-document sweep – reference

| Item | Value |
| --- | --- |
| Function | `ops.sweep_stuck_documents()` (migration 009) |
| Rule | `status = 'processing'` and `coalesce(processing_started_at, uploaded_at) < now() - 10 minutes` |
| Result | `status = 'failed'`, `error_code = 'PROCESSING_TIMEOUT'`, message "Processing took longer than 10 minutes."; returns the ids |
| Caller | WF-6 schedule every 5 minutes, credential Nexora Ingest |
| Audit | One `ingest` row per swept document (`status failed`, `PROCESSING_TIMEOUT`) |
| Tested | DB tests BH-09 and BH-15 (PASS) |
