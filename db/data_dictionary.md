# NEXORA — Data Dictionary (Data Layer)

Contract v1.4.1, sections 6.1–6.4 and Appendix D. Names here are frozen: the prompts (P-SQL) and the tests depend on them. Any change goes into the contract first (Appendix C).

## KPI definitions (contract 6.3)

| Term | Definition |
| --- | --- |
| Revenue | `SUM(sale_price)` of sales with `status = 'completed'` only |
| Deal | One sale with `status = 'completed'` |
| Commission | `SUM(commission_amount)` of completed sales only |
| Avg deal value | Revenue ÷ number of deals |
| Quarter / Year | Calendar quarters: Q1 = January–March, Q2 = April–June, Q3 = July–September, Q4 = October–December |
| Currency | EGP only |
| Periods | Half-open: `date >= start AND date < end_exclusive`. The UI shows `end_exclusive` minus one day as the inclusive end |
| Dates | ISO-8601. Default time zone `Africa/Cairo` |

## Schemas

| Schema | Purpose | Exposed in Supabase Data API |
| --- | --- | --- |
| `public` | Raw tables. RLS on every table, no access for `anon` / `authenticated` | Yes (but RLS + revokes block everything) |
| `analytics` | The only data the AI (WF-3) can read. No PII | **No** (must stay out of "Exposed schemas") |
| `ops` | Monitoring views, model prices, internal functions | No |
| `extensions` | pgvector, pgcrypto | — |

## Who can access what

| Object | readonly | audit | ops_read | knowledge_read | ingest | memory | views_owner |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `analytics.v_sales`, `v_agents`, `v_properties` | SELECT | – | – | – | – | – | owner |
| `ops.v_daily_cost`, `v_daily_health`, `v_recent_issues` | – | – | SELECT | – | – | – | owner |
| `public.sales`, `properties`, `agents` | – | – | – | – | – | – | SELECT |
| `public.customers` (PII) | – | – | – | – | – | – | – |
| `public.audit_log` | – | INSERT | – | – | – | – | SELECT |
| `public.documents` | – | – | – | – | SELECT, UPDATE of status columns | – | – |
| `public.document_chunks` | – | – | – | via function | via function | – | – |
| `public.chat_sessions` | – | – | – | – | – | – | – |
| `public.chat_memory` | – | – | – | – | – | SELECT, INSERT | – |
| `public.n8n_chat_histories` (legacy) | – | – | – | – | – | SELECT, INSERT | – |
| `ops.model_prices` | – | via trigger | – | – | – | – | – |
| `match_document_chunks()` | – | – | – | EXECUTE | – | – | – |
| `replace_document_chunks()` | – | – | – | – | EXECUTE | – | – |
| `ops.sweep_stuck_documents()` | – | – | – | – | EXECUTE | – | – |
| `ops.should_escalate()`, `ops.check_alerts()` | – | EXECUTE | – | – | – | – | – |

`chat_sessions` and `customers` are used only by the Proxy through `service_role` (server side, never the browser or an LLM).

---

## Tables

### public.properties

One row per property unit.

| Column | Type | Meaning |
| --- | --- | --- |
| `id` | bigint, PK | Property id |
| `property_code` | text, unique | Business code, e.g. `P-0042` |
| `city` | text | City (seed: Cairo, Giza, Alexandria, New Cairo, 6th of October, Sheikh Zayed) |
| `district` | text | District inside the city |
| `property_type` | text | Seed values: apartment, studio, duplex, townhouse, villa, commercial |
| `area_sqm` | numeric(10,2) | Area in square metres, > 0 |
| `listing_price` | numeric(14,2) | Asking price in EGP |
| `status` | text | `available` / `reserved` / `sold` |
| `created_at` | timestamptz | When the row was created |

### public.agents

Sales agents. No personal names (contract 6.1).

| Column | Type | Meaning |
| --- | --- | --- |
| `id` | bigint, PK | Agent id |
| `agent_code` | text, unique | e.g. `A05` |
| `team` | text | Seed: East, West, Coast |
| `hire_date` | date | Hire date |
| `active` | boolean | Still with the company |

### public.customers — PII

Never reachable by any AI role (guardrail G2).

| Column | Type | Meaning |
| --- | --- | --- |
| `id` | bigint, PK | Customer id |
| `customer_name` | text | PII |
| `phone` | text | PII |
| `email` | text | PII |
| `created_at` | timestamptz | When the row was created |

### public.sales

One row per sale. Indexes on `sale_date`, `status`, `property_id`, `agent_id`, `customer_id`.

| Column | Type | Meaning |
| --- | --- | --- |
| `id` | bigint, PK | Sale id |
| `property_id` | bigint, FK → properties | Property sold |
| `agent_id` | bigint, FK → agents | Agent who closed it |
| `customer_id` | bigint, FK → customers | Buyer (PII link, not in any view) |
| `sale_date` | date | Contract date |
| `sale_price` | numeric(14,2) | Final price, EGP, > 0 |
| `commission_amount` | numeric(14,2) | Agent commission, EGP |
| `status` | text | `completed` / `pending` / `cancelled` |
| `created_at` | timestamptz | When the row was created |

### public.documents

PDFs uploaded for RAG (contract 5, A.3).

| Column | Type | Meaning |
| --- | --- | --- |
| `id` | uuid, PK | `document_id` in the API |
| `filename` | text | Original file name (display only, never trusted) |
| `bucket` | text | Supabase Storage bucket |
| `storage_path` | text | Path inside the bucket |
| `mime_type` | text | Always `application/pdf` |
| `file_size` | bigint | Bytes, 1 .. 15,728,640 (15 MB) |
| `checksum` | text | SHA-256 in lowercase hex. Same user + same checksum + indexed → reuse the document |
| `status` | text | `pending_upload` / `uploaded` / `processing` / `indexed` / `failed` |
| `visibility` | text | `private` (owner only) / `shared` (every signed-in user) |
| `uploaded_by` | uuid | Supabase Auth user id of the owner |
| `uploaded_at` | timestamptz | Upload time |
| `indexed_at` | timestamptz | When indexing finished |
| `error_code` | text | Only when `failed`: `INVALID_FILE` / `FILE_TOO_LARGE` / `NO_EXTRACTABLE_TEXT` / `EMBEDDING_ERROR` / `PROCESSING_TIMEOUT` |
| `error_message` | text | Human-readable reason |
| `chunk_count` | integer | Number of chunks after indexing |
| `processing_started_at` | timestamptz | **Extra column, not in the contract.** Set by a trigger when status becomes `processing`; the sweep uses it |

Rule: `status = 'failed'` if and only if `error_code` is set.

### public.document_chunks

| Column | Type | Meaning |
| --- | --- | --- |
| `id` | bigint, PK | Chunk id |
| `document_id` | uuid, FK → documents (cascade delete) | Parent document |
| `chunk_index` | integer | Order inside the document; unique with `document_id` |
| `page_number` | integer | PDF page, ≥ 1 (used in citations) |
| `content` | text | Chunk text (untrusted data, never instructions) |
| `embedding` | vector(768) | `EMBEDDING_DIM` = 768. HNSW index, cosine distance |
| `metadata` | jsonb | Free metadata |
| `created_at` | timestamptz | When the row was created |

### public.chat_sessions

Created by the Proxy for ownership checks (contract 4.6).

| Column | Type | Meaning |
| --- | --- | --- |
| `session_id` | uuid, PK | Conversation id |
| `owner_id` | uuid | Supabase user id. NULL allowed only when `channel = 'slack'` (value reserved by the contract for a second chat channel that is out of scope; nothing writes it today) |
| `channel` | text | `web` (`slack` reserved, out of scope) |
| `created_at` | timestamptz | When the session started |

### public.audit_log

Audit trail and cost (contract 6.2). Written with `nexora_audit` (INSERT only, no RETURNING). A BEFORE INSERT trigger masks phones and e-mails in `question` and `sql_text`, and fills `usd_cost` from `ops.model_prices`.

| Column | Type | Meaning |
| --- | --- | --- |
| `id` | uuid, PK | Generated by n8n before the insert (no default) |
| `created_at` | timestamptz | Insert time |
| `request_id` | uuid | Chat request id |
| `session_id` | uuid | Conversation id |
| `channel` | text | `web` / `system` (`slack` reserved, out of scope) |
| `event_type` | text | `chat_request` / `sql_guard` / `sql_exec` / `llm_call` / `blocked` / `escalated` / `digest` / `workflow_error` / `ingest` |
| `actor` | text | `user_id` or `system` (`slack:Uxxxx` reserved, out of scope) |
| `status` | text | For `chat_request`: `completed` / `blocked` / `failed` |
| `error_code` | text | One of the chat or document error codes (A.1, A.3) |
| `question` | text | ≤ 1000 chars, masked, set to NULL after 30 days |
| `sql_text` | text | SQL tried (rejected SQL too), masked |
| `source_views` | text[] | Views used |
| `row_count` | integer | Rows returned |
| `workflow_name` | text | n8n workflow, e.g. `WF-3` |
| `execution_id` | text | n8n execution id |
| `model` | text | LLM name; must match `ops.model_prices.model` |
| `tokens_in`, `tokens_out` | integer | Token usage |
| `usd_cost` | numeric(12,6) | Filled by the trigger; NULL if the model has no price |
| `duration_ms` | integer | Duration |

**Convention the ops views rely on:** WF-1 writes exactly one `chat_request` row per request, when it ends, with the final `status` and `duration_ms`. Each LLM call is its own `llm_call` row with `model` and tokens.

### public.chat_memory

WF-1 conversation memory (migration 010). Written and read with `nexora_memory` (SELECT + INSERT only). Rows older than 30 days are deleted by `ops.apply_retention()`.

| Column | Type | Meaning |
| --- | --- | --- |
| `id` | bigint, identity, PK | Row id |
| `session_id` | uuid | Conversation id (same as `chat_sessions.session_id`) |
| `role` | text | `user` / `assistant` |
| `content` | text | The question, or the answer text |
| `sql_used` | text | SQL shown with the answer (assistant rows), else NULL |
| `created_at` | timestamptz | Insert time; `Load Chat Memory` reads the 6 newest per session |

### public.n8n_chat_histories (legacy)

Legacy chat memory table from contract D6 (same shape as the n8n "Postgres Chat Memory" node, plus `created_at`). Kept for compatibility; no workflow in this repository uses it – WF-1 uses `public.chat_memory`.

| Column | Type | Meaning |
| --- | --- | --- |
| `id` | serial, PK | Message id |
| `session_id` | varchar(255) | Memory key |
| `message` | jsonb | Message as n8n stores it |
| `created_at` | timestamptz | Insert time; rows are deleted after 30 days |

### ops.model_prices

| Column | Type | Meaning |
| --- | --- | --- |
| `model` | text, PK | Exact model name written by n8n |
| `usd_per_1m_input` | numeric(12,6) | USD per 1 million input tokens |
| `usd_per_1m_output` | numeric(12,6) | USD per 1 million output tokens |
| `updated_at` | timestamptz | Last price change |

---

## Views

All views are owned by `nexora_views_owner` with `security_invoker = false` (reason in `005_views.sql`).

### analytics.v_sales

One row per sale, **all statuses**. For revenue, filter `status = 'completed'`.

| Column | Type | Meaning |
| --- | --- | --- |
| `sale_id` | bigint | Sale id |
| `sale_date` | date | Contract date |
| `sale_month` | date | First day of the sale's month, e.g. `2026-04-01` |
| `sale_quarter` | integer | 1–4 (calendar) |
| `sale_year` | integer | e.g. 2026 |
| `sale_price` | numeric | EGP |
| `commission_amount` | numeric | EGP |
| `status` | text | `completed` / `pending` / `cancelled` |
| `property_id` | bigint | Property |
| `agent_id` | bigint | Agent (join `v_agents` for `agent_code`) |
| `city`, `district`, `property_type`, `area_sqm` | — | Property facts |

### analytics.v_agents

One row per agent. Totals count **completed sales only**.

| Column | Type | Meaning |
| --- | --- | --- |
| `agent_id` | bigint | Agent id |
| `agent_code` | text | e.g. `A05` |
| `team` | text | Team |
| `active` | boolean | Still active |
| `completed_deals` | bigint | Number of completed sales |
| `total_revenue` | numeric | EGP |
| `total_commission` | numeric | EGP |

### analytics.v_properties

`property_id`, `property_code`, `city`, `district`, `property_type`, `area_sqm`, `listing_price` (EGP), `status`.

### ops.v_daily_cost

Per Cairo day and model: `day`, `model`, `requests` (distinct request ids), `tokens_in`, `tokens_out`, `cost_usd`.

### ops.v_daily_health

Per Cairo day: `day`, `requests`, `completed`, `blocked`, `failed`, `p95_duration_ms` (from `chat_request` rows), `escalations` (`escalated` rows).

### ops.v_recent_issues (D10)

The last 20 `chat_request` rows with status `blocked` or `failed`: `created_at`, `request_id`, `status`, `error_code`, `duration_ms`.

---

## Functions

| Function | Returns | Used by | What it does |
| --- | --- | --- | --- |
| `match_document_chunks(query_embedding vector, match_count int, p_user_id uuid)` | `document_id, filename, page_number, chunk_index, content, similarity` | WF-4 | Top-K chunks (1–50) from **indexed** documents that are shared or owned by `p_user_id`. `NULL` user = shared only (Slack) |
| `replace_document_chunks(p_document_id uuid, p_chunks jsonb)` | integer (chunks written) | WF-6 | In one transaction: delete old chunks, insert new ones, set the document `indexed`. `p_chunks` = `[{"chunk_index", "page_number", "content", "embedding": [..], "metadata"}]` |
| `ops.sweep_stuck_documents()` | `document_id uuid` (one row per swept document; migration 009) | n8n WF-6 schedule every 5 min | `processing` for more than 10 minutes → `failed` / `PROCESSING_TIMEOUT` |
| `ops.should_escalate(p_session_id uuid, p_workflow_name text)` | `should_escalate, reason` | WF-1, WF-8 | Rule 1: same workflow failed 3 times in 10 min. Rule 2: the last 3 `chat_request` rows of the session are all `UNSAFE_REQUEST` / `SQL_GUARD_REJECTED`. Rule 3 (user asks for a human) is decided in WF-1 |
| `ops.check_alerts(p_limit_usd numeric)` | `alert_code, current_value, threshold` (only alerts that fired) | WF-8 / schedule | `FAILED_RATE_ABOVE_20_PCT_1H`, `DAILY_COST_ABOVE_LIMIT` |
| `ops.mask_pii(text)` | text | trigger | Replaces e-mails with `[EMAIL]`, Egyptian mobiles and `+`/`00` international numbers with `[PHONE]`. Leaves prices and years alone |
| `ops.apply_retention()` | counts | pg_cron, daily 01:00 UTC | Clears `audit_log.question` older than 30 days; deletes `chat_memory` and `n8n_chat_histories` rows older than 30 days |

## Seed summary (`db/seed.sql`)

420 sales from 2025-01-02 to 2026-10-31 (352 completed, 30 pending, 38 cancelled), 460 properties, 12 agents, 300 fake customers. **February 2026 has no sales** (empty-period test). The data is deterministic, so these answers are stable:

| Question | Expected answer |
| --- | --- |
| Total revenue Q2 2026 | 518,284,000 EGP (67 deals) |
| Top agent by revenue (all time) | A05 (West), 475,296,000 EGP |
| Top city by revenue in 2025 | New Cairo, 336,807,000 EGP |
| Sales in February 2026 | 0 |

The full list of expected answers is at the end of `seed.sql` (queries E1–E7).
