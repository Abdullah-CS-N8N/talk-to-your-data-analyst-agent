# NEXORA — Data Layer (Supabase / PostgreSQL)

Supabase Postgres schema, roles, seed data and security tests for NEXORA, built to contract **v1.4.2** (Appendix D and F included).

```
db/
├── migrations/
│   ├── 001_extensions_schemas.sql   vector, pgcrypto, pg_cron; schemas analytics + ops
│   ├── 002_core_tables.sql          properties, agents, customers (PII), sales
│   ├── 003_app_tables.sql           documents, document_chunks, chat_sessions, audit_log,
│   │                                n8n_chat_histories, ops.model_prices
│   ├── 004_roles.sql                6 login roles + nexora_views_owner (no passwords)
│   ├── 005_views.sql                analytics.v_sales / v_agents / v_properties,
│   │                                ops.v_daily_cost / v_daily_health / v_recent_issues
│   ├── 006_functions.sql            match_document_chunks, replace_document_chunks, sweep,
│   │                                should_escalate, check_alerts, masking + cost trigger, retention
│   ├── 007_grants_rls.sql           least-privilege grants + RLS on every table
│   ├── 008_cron.sql                 daily 30-day retention job
│   ├── 009_fixes_v1_4_2.sql         sweep returns ids; search_path for nexora_knowledge_read
│   └── 010_chat_memory.sql          public.chat_memory for WF-1 (SELECT + INSERT for nexora_memory), retention
├── seed.sql                         420 sales (2025-01 .. 2026-10) + expected eval answers
├── tests/run_all.sql                115 role and behaviour tests (rolled back after the run)
├── tests/login_settings.sql         login-time settings of nexora_readonly
├── data_dictionary.md
└── security_test_report.md
```

All migrations are safe to run again. They were tested end to end on PostgreSQL 16 + pgvector + pg_cron, run as a **non-superuser** (like Supabase's `postgres`): **114 / 115 tests pass** (clean rebuild of migrations 001–010 on 2026-12-04). The one failure is RO-31 (`pg_sleep`), a known gap explained in `security_test_report.md`.

## 1. Before you run anything (Supabase dashboard)

1. **Extensions** — Database › Extensions: enable `vector` and `pg_cron` (pgcrypto is on by default).
2. **Storage bucket** — Storage › New bucket: **private**, file size limit **15 MB**, allowed MIME type `application/pdf`. Suggested name: `knowledge` (not fixed in the contract; it must match `DOCUMENTS_BUCKET` in `proxy/.env`).

## 2. Run order (on a new project)

Run each file in the SQL editor, or with psql as the `postgres` user:

```bash
export DB="postgresql://postgres:<PASSWORD>@db.<PROJECT_REF>.supabase.co:5432/postgres?sslmode=require"
for f in db/migrations/0*.sql; do psql "$DB" -v ON_ERROR_STOP=1 -f "$f"; done
psql "$DB" -v ON_ERROR_STOP=1 -f db/seed.sql        # dev / demo only — it TRUNCATEs the sales data
```

## 3. After the migrations (manual steps)

1. **Do not expose `analytics` or `ops`** — Project Settings › API › Exposed schemas: keep the defaults (`public`, `graphql_public`). Never add `analytics` or `ops`.
2. **Set the role passwords** (strong, different for each role; store them only in n8n credentials / Vercel env):
   ```sql
   ALTER ROLE nexora_readonly       PASSWORD '<CHANGE_ME>';
   ALTER ROLE nexora_audit          PASSWORD '<CHANGE_ME>';
   ALTER ROLE nexora_ops_read       PASSWORD '<CHANGE_ME>';
   ALTER ROLE nexora_knowledge_read PASSWORD '<CHANGE_ME>';
   ALTER ROLE nexora_ingest         PASSWORD '<CHANGE_ME>';
   ALTER ROLE nexora_memory         PASSWORD '<CHANGE_ME>';
   ```
3. **Build the connection strings** (always `sslmode=require`, contract 6.4). Through the pooler the user name is `<role>.<PROJECT_REF>`:

   | Env variable (contract 14 + D6) | Role | Used by |
   | --- | --- | --- |
   | `SUPABASE_DB_READONLY_URL` | `nexora_readonly` | WF-3 |
   | `SUPABASE_AUDIT_URL` | `nexora_audit` | WF-1, WF-3, WF-6, WF-7, WF-8 |
   | `SUPABASE_OPS_READ_URL` | `nexora_ops_read` | Proxy (`/api/ops/summary`) |
   | `SUPABASE_KNOWLEDGE_READ_URL` | `nexora_knowledge_read` | WF-4 |
   | `SUPABASE_INGEST_URL` | `nexora_ingest` | WF-6 + the sweep |
   | `SUPABASE_MEMORY_URL` | `nexora_memory` | WF-1 chat memory |

4. **Model prices** — replace the three `CHANGE_ME_*` rows in `ops.model_prices` with the real model names (exactly as n8n writes them in `audit_log.model`) and their USD price per 1M tokens.
5. **Sweep** — WF-6 has a Schedule (every 5 minutes) that runs `SELECT document_id AS id FROM ops.sweep_stuck_documents();` with the `nexora_ingest` credential (needs migration 009).
6. **Optional FK to Supabase Auth** (keeps documents tidy when a user is deleted):
   ```sql
   ALTER TABLE public.documents
     ADD CONSTRAINT documents_uploaded_by_fk FOREIGN KEY (uploaded_by) REFERENCES auth.users(id) ON DELETE CASCADE;
   ```
7. **Run the tests** and fill the Supabase column of `security_test_report.md`:
   ```bash
   psql "$DB" -f db/tests/run_all.sql
   psql "$SUPABASE_DB_READONLY_URL" -f db/tests/login_settings.sql
   ```

## 4. Changing EMBEDDING_DIM

The dimension lives in ONE place: `document_chunks.embedding vector(768)` in `003_app_tables.sql`. The functions accept any size. To change it (table must be empty, or re-index everything):

```sql
DROP INDEX IF EXISTS public.document_chunks_embedding_hnsw_idx;
TRUNCATE public.document_chunks;
ALTER TABLE public.document_chunks ALTER COLUMN embedding TYPE extensions.vector(<N>);
CREATE INDEX document_chunks_embedding_hnsw_idx ON public.document_chunks
  USING hnsw (embedding extensions.vector_cosine_ops);
```

pgvector indexes stop at 2000 dimensions. If the model outputs more, ask it for a smaller output size (contract 5.5). Then update `003_app_tables.sql` so new projects match.

## 5. Integration notes for the workflows and the proxy

| # | Component | What |
| --- | --- | --- |
| 1 | AI Automation (WF-1) | Write **one** `chat_request` row per request when it ends, with the final `status` and `duration_ms`. The Monitoring views and `should_escalate` count these rows. Each LLM call is its own `llm_call` row with `model`, `tokens_in`, `tokens_out` (leave `usd_cost` empty: the trigger fills it). |
| 2 | AI Automation (all n8n audit writes) | `nexora_audit` cannot SELECT, so **no `RETURNING`**. The n8n Postgres "Insert" operation may add one: use "Execute Query" with a plain `INSERT` and an id generated in n8n. Test on day 1 (contract 6.2). |
| 3 | AI Automation (WF-1 memory) | `nexora_memory` cannot CREATE tables. The table already exists; check on day 1 that the n8n Postgres Chat Memory node does not fail trying to create it. |
| 4 | Out of scope (removed): second chat channel | `audit_log.session_id` and `chat_sessions.session_id` are `uuid`. Turn team + user + thread_ts into a uuid (e.g. uuid v5) for Slack. |
| 5 | AI Automation (P-SQL prompt) | Column meanings: `sale_month` = first day of the month (date), `sale_quarter` = 1–4, `sale_year` = integer. Revenue always needs `status = 'completed'` on `v_sales`. `v_agents` totals are already completed-only. |
| 6 | Quality & Operations (eval) | Expected answers come from queries E1–E7 at the end of `seed.sql`. The seed is deterministic, so the numbers do not change between runs. |
| 7 | All components | `pg_sleep` cannot be revoked on Supabase (not the owner). The 8 s timeout and the SQL Guard cover it. Mention it in the Security & Ethics Review. |
| 8 | AI Automation (WF-1 memory) | **Open issue:** the exported WF-1 reads and writes `public.chat_memory (session_id, role, content, sql_used, created_at)`, which these migrations do not create (they create `public.n8n_chat_histories`). Add a migration for `chat_memory` with SELECT/INSERT for `nexora_memory`, or change WF-1 to use `n8n_chat_histories`. See `docs/DELIVERABLES_CHECKLIST.md` item 2.9. |
