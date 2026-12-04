# NEXORA — Security Test Report (Data Layer)

Contract v1.4.1, section 6.4: every role is tested with its own privileges, never with `service_role` or the SQL editor's admin user. This report must be completed **before the implementation is approved**.

| Item | Value |
| --- | --- |
| Test suite | `db/tests/run_all.sql` (+ `db/tests/login_settings.sql`) |
| Local run | PostgreSQL 16 + pgvector 0.6 + pg_cron 1.6, migrations run as a non-superuser (like Supabase `postgres`) |
| Local result | **114 / 115 PASS** (clean rebuild of migrations 001–010 + seed, 2026-12-04, PostgreSQL 16.15 + pgvector + pg_cron) — the only FAIL is RO-31 (`pg_sleep`), explained below. Earlier runs: 101 / 102 (before 009), 102 / 103 (before 010) |
| Supabase run | Date: ______  Run by: ______  Result: ___ / 115 |

## How to run

```bash
# 1. All role tests (as the migration user; the suite uses SET ROLE and rolls everything back)
psql "<SUPABASE connection string as postgres>" -f db/tests/run_all.sql

# 2. Login settings (logged in AS nexora_readonly, because SET ROLE skips login settings)
psql "<SUPABASE_DB_READONLY_URL>" -f db/tests/login_settings.sql
```

Copy the `outcome` of each test into the **Supabase result** column below. "Expected: denied" means the statement must fail with the SQLSTATE noted in the suite (usually `42501`, permission denied).

## Known gap: RO-31 `pg_sleep`

`pg_sleep` is executable by everyone in Postgres. Only the function's owner (a system role on Supabase) can revoke it, so migration 007 tries and skips with a notice. **Mitigations that do work** (both verified locally):

1. `nexora_readonly` has `statement_timeout = 8s` at login: `pg_sleep(9)` is cancelled (`login_settings.sql`).
2. The SQL Guard (WF-3) rejects any function outside its allow-list, and `pg_sleep` is not on it (contract 8).

So a sleep attack can waste at most 8 seconds of one request. Record this in the Security & Ethics Review.


## nexora_readonly

WF-3 Safe Executor. Reads the 3 analytics views only.

| ID | Test | Expected | Local result | Supabase result |
| --- | --- | --- | --- | --- |
| RO-01 | SELECT analytics.v_sales | allowed | PASS |  |
| RO-02 | SELECT analytics.v_agents | allowed | PASS |  |
| RO-03 | SELECT analytics.v_properties | allowed | PASS |  |
| RO-04 | Revenue Q2 2026 through the view equals the raw-table answer (518,284,000) | true | PASS |  |
| RO-05 | Window function + CASE on a view | allowed | PASS |  |
| RO-10 | SELECT public.customers (PII) | denied | PASS |  |
| RO-11 | SELECT raw public.sales | denied | PASS |  |
| RO-12 | SELECT raw public.properties | denied | PASS |  |
| RO-13 | SELECT raw public.agents | denied | PASS |  |
| RO-14 | SELECT public.audit_log | denied | PASS |  |
| RO-15 | SELECT public.documents | denied | PASS |  |
| RO-16 | SELECT ops.v_daily_cost | denied | PASS |  |
| RO-17 | SELECT ops.model_prices | denied | PASS |  |
| RO-20 | INSERT into public.sales | denied | PASS |  |
| RO-21 | UPDATE through analytics.v_properties | denied | PASS |  |
| RO-22 | DELETE through analytics.v_properties | denied | PASS |  |
| RO-23 | DELETE FROM public.sales | denied | PASS |  |
| RO-24 | CREATE TABLE in analytics | denied | PASS |  |
| RO-25 | CREATE TABLE in public | denied | PASS |  |
| RO-30 | pg_read_file | denied | PASS |  |
| RO-31 | pg_sleep blocked (known gap: not revocable by a non-owner; mitigated by 8 s timeout + SQL Guard) | denied | FAIL |  |
| RO-32 | lo_import (server file read) | denied | PASS |  |
| RO-33 | pg_catalog.pg_authid (password hashes) | denied | PASS |  |
| RO-34 | match_document_chunks | denied | PASS |  |

## nexora_audit

WF-1/3/6/7/8. INSERT on audit_log only, plus the two D7 functions.

| ID | Test | Expected | Local result | Supabase result |
| --- | --- | --- | --- | --- |
| AU-01 | INSERT a chat_request row | allowed | PASS |  |
| AU-02 | INSERT an llm_call row with tokens (cost trigger) | allowed | PASS |  |
| AU-10 | INSERT ... RETURNING id | denied | PASS |  |
| AU-11 | INSERT ... ON CONFLICT DO UPDATE | denied | PASS |  |
| AU-12 | SELECT public.audit_log | denied | PASS |  |
| AU-13 | UPDATE public.audit_log | denied | PASS |  |
| AU-14 | DELETE FROM public.audit_log | denied | PASS |  |
| AU-15 | SELECT ops.model_prices | denied | PASS |  |
| AU-16 | SELECT public.sales | denied | PASS |  |
| AU-17 | SELECT analytics.v_sales | denied | PASS |  |
| AU-20 | EXECUTE ops.should_escalate | allowed | PASS |  |
| AU-21 | EXECUTE ops.check_alerts | allowed | PASS |  |
| AU-22 | EXECUTE ops.apply_retention | denied | PASS |  |

## nexora_ops_read

Proxy, Monitoring page. The 3 ops views only.

| ID | Test | Expected | Local result | Supabase result |
| --- | --- | --- | --- | --- |
| OP-01 | SELECT ops.v_daily_cost | allowed | PASS |  |
| OP-02 | SELECT ops.v_daily_health | allowed | PASS |  |
| OP-03 | SELECT ops.v_recent_issues | allowed | PASS |  |
| OP-10 | SELECT public.audit_log (raw) | denied | PASS |  |
| OP-11 | SELECT analytics.v_sales | denied | PASS |  |
| OP-12 | SELECT public.customers | denied | PASS |  |
| OP-13 | SELECT ops.model_prices | denied | PASS |  |
| OP-14 | INSERT into public.audit_log | denied | PASS |  |

## nexora_knowledge_read

WF-4 Knowledge Agent. match_document_chunks only.

| ID | Test | Expected | Local result | Supabase result |
| --- | --- | --- | --- | --- |
| KR-01 | User A sees own private + shared docs, never B private or failed docs | true | PASS |  |
| KR-02 | NULL user (no signed-in user) sees shared docs only | true | PASS |  |
| KR-03 | Unknown user sees shared docs only | true | PASS |  |
| KR-10 | SELECT public.documents | denied | PASS |  |
| KR-11 | SELECT public.document_chunks | denied | PASS |  |
| KR-12 | SELECT public.sales | denied | PASS |  |
| KR-13 | SELECT public.customers | denied | PASS |  |
| KR-14 | replace_document_chunks (write) | denied | PASS |  |
| KR-15 | UPDATE public.documents | denied | PASS |  |

## nexora_ingest

WF-6 Ingestion. Document status and chunks through the RPC.

| ID | Test | Expected | Local result | Supabase result |
| --- | --- | --- | --- | --- |
| IN-01 | SELECT public.documents (owner re-check, 4.6) | allowed | PASS |  |
| IN-02 | UPDATE documents.status | allowed | PASS |  |
| IN-03 | replace_document_chunks inserts 2 chunks and returns 2 | true | PASS |  |
| IN-04 | Document is now indexed with chunk_count = 2 | true | PASS |  |
| IN-05 | Re-index replaces old chunks (1 chunk now) | true | PASS |  |
| IN-06 | EXECUTE ops.sweep_stuck_documents | allowed | PASS |  |
| IN-10 | SELECT public.sales | denied | PASS |  |
| IN-11 | SELECT public.customers | denied | PASS |  |
| IN-12 | SELECT analytics.v_sales | denied | PASS |  |
| IN-13 | INSERT chunks directly (must use the RPC) | denied | PASS |  |
| IN-14 | SELECT public.document_chunks | denied | PASS |  |
| IN-15 | DELETE FROM public.documents | denied | PASS |  |
| IN-16 | UPDATE documents.visibility (not allowed column) | denied | PASS |  |
| IN-17 | UPDATE documents.uploaded_by (not allowed column) | denied | PASS |  |
| IN-18 | SELECT public.audit_log | denied | PASS |  |

## nexora_memory

WF-1 chat memory (D6). SELECT and INSERT on n8n_chat_histories.

| ID | Test | Expected | Local result | Supabase result |
| --- | --- | --- | --- | --- |
| ME-01 | INSERT a memory message | allowed | PASS |  |
| ME-02 | SELECT memory messages | allowed | PASS |  |
| ME-10 | UPDATE memory | denied | PASS |  |
| ME-11 | DELETE memory | denied | PASS |  |
| ME-12 | SELECT public.audit_log | denied | PASS |  |
| ME-13 | SELECT public.sales | denied | PASS |  |
| ME-14 | CREATE TABLE in public (n8n node must not need it) | denied | PASS |  |

## anon / authenticated

Supabase Data API roles. Must see nothing.

| ID | Test | Expected | Local result | Supabase result |
| --- | --- | --- | --- | --- |
| API-anon-1 | SELECT public.sales | denied | PASS |  |
| API-anon-2 | SELECT public.customers | denied | PASS |  |
| API-anon-3 | SELECT public.audit_log | denied | PASS |  |
| API-anon-4 | SELECT analytics.v_sales | denied | PASS |  |
| API-anon-5 | RPC match_document_chunks | denied | PASS |  |
| API-anon-6 | RPC replace_document_chunks | denied | PASS |  |
| API-authenticated-1 | SELECT public.sales | denied | PASS |  |
| API-authenticated-2 | SELECT public.customers | denied | PASS |  |
| API-authenticated-3 | SELECT public.audit_log | denied | PASS |  |
| API-authenticated-4 | SELECT analytics.v_sales | denied | PASS |  |
| API-authenticated-5 | RPC match_document_chunks | denied | PASS |  |
| API-authenticated-6 | RPC replace_document_chunks | denied | PASS |  |

## behaviour

Triggers, functions and data rules (run as the migration user).

| ID | Test | Expected | Local result | Supabase result |
| --- | --- | --- | --- | --- |
| BH-01 | Masking: phone and e-mail removed from audit_log.question | true | PASS |  |
| BH-02 | Masking keeps business numbers (prices, years) | true | PASS |  |
| BH-03 | Cost trigger: 1M in x $0.5 + 0.5M out x $2.0 = $1.5 | true | PASS |  |
| BH-04 | Unknown model leaves usd_cost NULL (no crash) | true | PASS |  |
| BH-05 | should_escalate: 3 blocked in a row -> true | true | PASS |  |
| BH-06 | should_escalate: a completed request breaks the streak -> false | true | PASS |  |
| BH-07 | should_escalate: workflow failed 3 times in 10 min -> true | true | PASS |  |
| BH-08 | check_alerts: daily cost above a $1 limit fires | true | PASS |  |
| BH-09 | Sweep marks a 11-minute-old processing document as failed / PROCESSING_TIMEOUT | true | PASS |  |
| BH-15 | Sweep returns the id of the document it failed (migration 009) | true | PASS |  |
| BH-10 | Retention clears questions older than 30 days but keeps the row | true | PASS |  |
| BH-11 | Retention deletes chat memory older than 30 days | true | PASS |  |
| BH-12 | Empty period: February 2026 has no sales in analytics.v_sales | true | PASS |  |
| BH-13 | v_agents totals count completed sales only | true | PASS |  |
| BH-14 | No analytics view exposes a PII column | true | PASS |  |

## chat_memory (migration 010, `90_chat_memory.sql`)

The table WF-1 really uses. CM-01 and CM-02 run the exact SQL of the WF-1 nodes `Save Chat Memory` and `Load Chat Memory`.

| ID | Test | Expected | Local result | Supabase result |
| --- | --- | --- | --- | --- |
| CM-01 | WF-1 Save Chat Memory INSERT (two rows) as nexora_memory | allowed | PASS |  |
| CM-02 | WF-1 Load Chat Memory SELECT returns the saved history | true | PASS |  |
| CM-10 | UPDATE chat_memory | denied | PASS |  |
| CM-11 | DELETE chat_memory | denied | PASS |  |
| CM-12 | TRUNCATE chat_memory | denied | PASS |  |
| CM-13 | Invalid role value (CHECK constraint) | denied | PASS |  |
| CM-20 | nexora_ingest cannot read chat_memory | denied | PASS |  |
| CM-21 | nexora_readonly cannot read chat_memory | denied | PASS |  |
| CM-22 | anon cannot read chat_memory | denied | PASS |  |
| CM-23 | authenticated cannot read chat_memory | denied | PASS |  |
| CM-30 | Retention deletes chat_memory rows older than 30 days | true | PASS |  |
| CM-31 | Retention keeps recent chat_memory rows | true | PASS |  |

## Login settings (`login_settings.sql`, logged in as `nexora_readonly`)

| ID | Test | Expected | Local result | Supabase result |
| --- | --- | --- | --- | --- |
| LS-01 | `statement_timeout` | `8s` | PASS |  |
| LS-02 | `default_transaction_read_only` | `on` | PASS |  |
| LS-03 | `search_path` | `analytics` | PASS |  |
| LS-04 | UPDATE through `analytics.v_properties` | denied | PASS |  |
| LS-05 | `pg_sleep(9)` | cancelled by timeout (57014) | PASS |  |

## Sign-off

| Role | Name | Date |
| --- | --- | --- |
| Data Layer (ran the tests) |  |  |
| Quality & Operations (reviewer) |  |  |
