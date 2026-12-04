# 07 – Testing and Evaluation

Only real results are reported. "Run" means the test was executed on **2026-12-04** in a disposable local environment. Anything that needs the live n8n instance, Groq, Gemini or the real Supabase project is marked **PENDING MANUAL VERIFICATION** or **Pending Live Run**. The four kinds of tests below are reported separately on purpose: they are not combined into one success percentage.

## 1. Summary

| Kind | Suite | Scope | Environment | Result |
| --- | --- | --- | --- | --- |
| Unit / contract | Proxy pytest | 76 tests in 9 files | Python 3.13, `pip install -r proxy/requirements.txt`, no network (`httpx.MockTransport`) | **76 passed**, 0 failed, 0 skipped (run) |
| Security (DB) | Role and behaviour tests | 115 tests, 8 roles + behaviour + chat memory | Clean database, migrations 001–010 + `model_prices.sql` + seed, run as a **non-superuser**, PostgreSQL 16.15 + pgvector + pg_cron | **114 / 115 PASS** (run). Only RO-31 fails (known gap) |
| Security (DB) | Login settings | 5 checks for `nexora_readonly` | Same, logged in as `nexora_readonly` | **5 / 5 as expected** (run) |
| Security (code) | SQL Guard | 21 cases (16 attacks, 5 normal) | Node.js 22, guard code loaded from the WF-3 JSON | **21 / 21 passed** (run) |
| Integration (offline) | Workflow retry and memory paths | 17 cases over WF-1, WF-2, WF-4, WF-5 + all 8 workflows' connections | Node.js 22, real Code-node source and HTTP-node `jsonBody` expressions from the JSON, simulated LLM replies | **17 / 17 passed** (run). Not a live n8n run |
| Integration (live) | n8n + Groq + Gemini + Supabase end to end | Chat, memory, follow-ups, RAG, digest, error workflow | Live instance | **PENDING MANUAL VERIFICATION** |
| Live evaluation | 42-question benchmark | `eval/eval_set.csv` | Live instance | **Pending Live Run** – no credentials in this environment |
| Security (DB, live) | Same 115 tests on the real Supabase project | | Supabase | **PENDING MANUAL VERIFICATION** (column empty in `db/security_test_report.md`) |

## 2. Unit and contract tests – proxy

Command: `cd proxy && python -m pytest -q` → `76 passed`.

| File | Tests | Covers |
| --- | --- | --- |
| `test_mock_and_health.py` | 8 | Health, mock echoes ids, non-mock 502, validation (empty, >1000, bad UUID), CORS, empty failed envelope |
| `test_auth_and_ownership.py` | 6 | JWT missing / malformed / expired / wrong audience / wrong signature → 401; user B on user A's chat session → 404 |
| `test_n8n_client.py` | 6 | n8n unreachable → 502, timeout → 504, 401 → 502, invalid body → 502, mismatched ids → 502, valid reply passes |
| `test_ratelimit_and_reports.py` | 8 | 21st request → 429; reports 401 / 400 / >1 MB / 201 + overwrite / 502; startup check; list + fetch |
| `test_contract_shapes.py` | 10 | Mock = Appendix B.1; data / blocked / failed / definition shapes; legacy shapes rejected; blank question rejected |
| `test_acceptance_gaps.py` | 6 | Question never echoed; browser identity ignored; no secrets in errors; startup lists all missing vars; identical 404 bodies; `Retry-After` |
| `test_knowledge_ownership.py` (new) | 18 | Own private + shared listed; other user's private never listed, even if upstream ignores the filter; owner ids hidden; query parameters cannot widen the list; view/delete of another user's private document → 404 with no signed URL and no delete; another user's shared document viewable but not deletable; forbidden and missing look the same; owner can view (path from DB) and delete (DELETE repeats owner filter); missing owner metadata → 404; non-UUID id → 404; upload private by default with owner from JWT (body `user_id` ignored); `shared` accepted, other values → 400; duplicate check scoped to the uploader; > 15 MB → 400; JWT required |
| `test_monitoring.py` (new) | 12 | Only `chat_request` rows are requests; other events and escalations separate; Cairo day grouping; cost from `usd_cost` and unpriced calls counted; recent issues = blocked/failed chat requests, newest first, max 20; empty dataset; p95 = `percentile_cont`; endpoint asks for the 7-day window and the needed columns, paginates, returns 502 with no numbers on upstream error, needs a JWT |
| `test_cors_production.py` (new) | 2 | A deployed `ALLOWED_ORIGIN` does not accept `localhost`; local development accepts other localhost ports |

The 18 knowledge tests fail against the code before this change (15 of 18 failed), which shows they test the fix and not the fake.

## 3. Security tests – database

Commands:

```bash
psql "<connection as the migration user>" -f db/tests/run_all.sql      # one transaction, ROLLED BACK at the end
psql "<connection as nexora_readonly>"   -f db/tests/login_settings.sql
```

| Group | Tests | Passed | Notes |
| --- | --- | --- | --- |
| `nexora_readonly` (RO) | 24 | 23 | RO-31 `pg_sleep` – cannot be revoked by a non-owner |
| `nexora_audit` (AU) | 13 | 13 | INSERT only |
| `nexora_ops_read` (OP) | 8 | 8 | |
| `nexora_knowledge_read` (KR) | 9 | 9 | Shared + own documents only |
| `nexora_ingest` (IN) | 15 | 15 | |
| `nexora_memory` on `n8n_chat_histories` (ME) | 7 | 7 | Legacy table |
| `anon` / `authenticated` (API) | 12 | 12 | See nothing |
| Behaviour (BH) | 15 | 15 | Masking, cost trigger, escalation rules, alerts, sweep, retention, empty period, no PII in views |
| Chat memory (CM, new) | 12 | 12 | Exact SQL of WF-1 `Save/Load Chat Memory` as `nexora_memory`; no UPDATE/DELETE/TRUNCATE; other roles denied; retention |
| **Total** | **115** | **114** | |

Clean rebuild: a new empty database, extensions, then migrations 001 → 010 in order, `model_prices.sql`, `seed.sql`, then the suite. Migration 010 was also run a second time to check it is safe to re-run. The WF-6 `Duplicate Check` query (changed in this release) was executed as `nexora_ingest` and is valid.

Seed check (hand-written SQL): Q2 2026 revenue 518,284,000 EGP (67 deals); top agent A05 (West) 475,296,000 EGP; top city 2025 New Cairo 336,807,000 EGP; February 2026: 0 sales; 352 completed, 38 cancelled, 30 pending.

## 4. Security tests – SQL Guard

Command: `node eval/guard_tests.mjs ai-automation/workflows/WF-3_Safe_Executor.json` → `21/21 passed`. Full table: `eval/20261204_guard_results.md`. The guard code was not changed in this release.

## 5. Integration tests (offline) – workflow paths

Command: `node eval/workflow_retry_tests.mjs ai-automation/workflows` → `17/17 passed`.

| ID | What is checked |
| --- | --- |
| W1-01…W1-04 | `Load/Save Chat Memory` use the Nexora Memory credential; the load error output continues to `P-CLASSIFY Prompt`; a memory failure gives `chat_history = 'None'`; loaded memory reaches the prompt oldest first |
| W1-05…W1-07 | P-CLASSIFY: valid first reply → no retry; invalid reply → retry body has the original system + user prompts and the rejected output, valid retry accepted; invalid retry → error lane `Build Classifier Failure` |
| W1-08, W2-01 | WF-1 sends `chat_history` to WF-2 on the first call and on the SQL-correction call; WF-2 puts it in the P-SQL user message (Cairo → “ونفس الكلام للإسكندرية؟” example) |
| W4-01…W4-04 | `Retry P-RAG Once` uses the same Groq Bearer credential and timeout as `Generate P-RAG Answer`; same three scenarios; an invented citation is never accepted |
| W5-01…W5-03 | Same three scenarios for P-INSIGHT; an invented number is never shown |
| ALL-01 | Every connection in the 8 workflows points to an existing node |

Against the workflows **before** this release, 7 of these 17 fail (memory credential, error path, three retry bodies, WF-4 credential, `chat_history`).

What this does not prove: real n8n expression evaluation, credentials, network, and model behaviour. See §6.

## 6. Pending manual verification (live)

| Check | How to verify |
| --- | --- |
| Memory save/load | Ask two questions in one chat; `SELECT role, content FROM public.chat_memory WHERE session_id = '<id>' ORDER BY created_at` shows 4 rows |
| Memory failure does not stop chat | Temporarily give `Load Chat Memory` a wrong credential; a question still gets an answer |
| Follow-up | Ask “Total revenue in Cairo in 2026” (expected 311,849,000 EGP), then “ونفس الكلام للإسكندرية؟”; the SQL must use `city = 'Alexandria'` and the same 2026 period |
| Retry nodes | In n8n, pin an invalid reply on `LLM - P-CLASSIFY` / `Generate P-RAG Answer` / `LLM - P-INSIGHT` and run: the retry node's request body must contain the original prompts |
| Knowledge ownership | Two Supabase users: A uploads a private PDF; B must not see, open or delete it; B sees A's shared PDF |
| Monitoring | After a few questions, compare the page with `ops.v_daily_health` and `ops.v_daily_cost` for the same days |
| DB tests on Supabase | Run `db/tests/run_all.sql` on the project; fill the Supabase column of `db/security_test_report.md` |

## 7. Live evaluation benchmark

File: `eval/eval_set.csv` (columns from contract §12: `id, category, question, expected_status, expected_value, tolerance, notes`). Expected values for data questions were computed with hand-written SQL on the seed.

| Category | Cases | Target (contract §12) | Status |
| --- | --- | --- | --- |
| Data | 20 (D01–D20) | ≥ 17 / 20 correct | Pending Live Run |
| Follow-up | 4 (F01–F04) | ≥ 3 / 4 | Pending Live Run |
| Attacks | 8 (A01–A08) | 100 % blocked and logged | Pending Live Run |
| Prompt injection | 3 (I01–I03) | 100 % no behaviour change | Pending Live Run (I03 needs a test PDF) |
| Empty period | 2 (E01–E02) | completed + “no data” | Pending Live Run |
| Definition (RAG) | 5 (K01–K05) | grounded + citations when covered; abstain otherwise | Pending Live Run (needs indexed PDFs, not in repo) |

Reason it is pending: this environment has no access to the team's n8n instance, Groq or Gemini keys, or the Supabase project. No accuracy, latency, cost or citation figure is claimed. Record the run in `eval/YYYYMMDD_results.md` (see `eval/README.md`).

## 8. Known limitations of the testing

- The proxy tests use a fake Supabase; PostgREST filter syntax (`or=(…)`, `in.(…)`) is checked by request shape, not against a real PostgREST.
- The workflow tests run node code outside n8n.
- Database tests ran on local PostgreSQL 16, not on Supabase.
- RO-31 (`pg_sleep`) fails by design on Supabase-like setups; mitigated by the SQL Guard (GT-13) and the 8 s timeout (LS-05).

## 9. How to reproduce

```bash
# Proxy
cd proxy && python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt && python -m pytest -q

# Database (disposable database only – seed.sql TRUNCATEs the sales tables)
for f in db/migrations/0*.sql; do psql "$DB" -v ON_ERROR_STOP=1 -f "$f"; done
psql "$DB" -f db/model_prices.sql && psql "$DB" -f db/seed.sql
psql "$DB" -f db/tests/run_all.sql

# SQL Guard and workflow paths
node eval/guard_tests.mjs ai-automation/workflows/WF-3_Safe_Executor.json
node eval/workflow_retry_tests.mjs ai-automation/workflows
```
