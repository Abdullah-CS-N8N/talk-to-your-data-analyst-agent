# NEXORA – Talk-to-Your-Data Analyst Agent

**Ask your real-estate sales data a question in English or Arabic. Get the answer, a table, a chart – and the exact SQL, source and period behind it.**

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-proxy-009688?logo=fastapi&logoColor=white)
![n8n](https://img.shields.io/badge/n8n-8%20workflows-EA4B71?logo=n8n&logoColor=white)
![Supabase](https://img.shields.io/badge/Supabase-Auth%20%7C%20Storage-3ECF8E?logo=supabase&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16%20%2B%20pgvector-4169E1?logo=postgresql&logoColor=white)
![Chart.js](https://img.shields.io/badge/Chart.js-4.4.1-FF6384?logo=chartdotjs&logoColor=white)
![License](https://img.shields.io/badge/license-MIT-lightgrey)

Capstone project #14 – AI & Automation program.

---

## Contents

1. [The problem and the value](#1-the-problem-and-the-value)
2. [Screenshots](#2-screenshots)
3. [How it works](#3-how-it-works)
4. [Repository structure](#4-repository-structure)
5. [How to run](#5-how-to-run)
6. [Configuration](#6-configuration)
7. [The 3 guardrails](#7-the-3-guardrails)
8. [Security summary](#8-security-summary)
9. [Testing](#9-testing)
10. [Troubleshooting](#10-troubleshooting)
11. [Roadmap](#11-roadmap)
12. [Documents](#12-documents)
13. [License](#13-license)

---

## 1. The problem and the value

Sales managers in a real-estate company need quick answers: *"What was revenue in Q2?"*, *"Who is the top agent?"*, *"What is our commission policy?"*. Today each question goes to an analyst who writes SQL or searches PDF policies by hand, so answers are slow and hard to check.

NEXORA lets a manager ask in plain English or Arabic. A team of AI agents writes **read-only** SQL on approved views, runs it safely, and explains the result. Policy questions are answered **only** from indexed company documents, with page citations. Every data answer shows the SQL, the source views and the date period, so anyone can verify it.

## 2. Screenshots

| Chat (light) | Chat (dark) |
| :---: | :---: |
| ![Chat light](docs/images/chat-light.png) | ![Chat dark](docs/images/chat-dark.png) |

| Knowledge base | Monitoring |
| :---: | :---: |
| ![Knowledge](docs/images/knowledge.png) | ![Monitoring](docs/images/monitoring.png) |

> The knowledge and monitoring screenshots show **sample data** from an earlier build.
>
> **Analytical answer screenshot – to be supplied manually.** No real screenshot of a complete answer (answer + chart + SQL + source + period) exists in this repository yet, and none was created for it. After the live system runs, save one as `docs/images/chat-answer.png` and add it to the table above.

## 3. How it works

### 3.1 High-level architecture

```mermaid
flowchart LR
    U["Sales manager<br/>(browser)"] -->|"login (anon key)"| AUTH["Supabase Auth"]
    U -->|"HTTPS + JWT"| FE["Web app<br/>frontend/ (HTML/JS)"]
    FE -->|"Bearer JWT"| PX["FastAPI proxy<br/>proxy/"]
    PX -->|"ownership check<br/>(service_role)"| DB[("Supabase Postgres<br/>+ pgvector")]
    PX -->|"x-nexora-webhook-secret"| WF1["n8n WF-1<br/>Orchestrator"]
    WF1 -->|"classify"| GROQ["Groq LLM<br/>openai/gpt-oss-120b"]
    WF1 --> WF2["WF-2 SQL Analyst"] --> WF3["WF-3 Safe Executor"]
    WF3 -->|"nexora_readonly"| DB
    WF1 --> WF5["WF-5 Insight Writer"]
    WF1 --> WF4["WF-4 Knowledge Agent"]
    WF4 -->|"embeddings"| GEM["Gemini<br/>gemini-embedding-001"]
    WF4 -->|"match_document_chunks"| DB
    WF2 & WF5 & WF4 --> GROQ
    WF1 -->|"human requested"| MAIL["Gmail escalation"]
    PX -->|"PDF upload"| ST["Supabase Storage"]
    PX -->|"trigger"| WF6["WF-6 Ingestion"] --> GEM
    WF6 --> DB
    WF7["WF-7 Monday Digest"] --> WF3
    WF7 -->|"/api/internal/reports"| PX
    WF8["WF-8 Error Handler"] -->|"audit + alerts"| DB
```

### 3.2 Chat request sequence

```mermaid
sequenceDiagram
    autonumber
    actor M as Manager
    participant FE as Web app
    participant PX as FastAPI proxy
    participant W1 as WF-1 Orchestrator
    participant W2 as WF-2 SQL Analyst
    participant W3 as WF-3 Safe Executor
    participant W5 as WF-5 Insight Writer
    participant DB as Postgres

    M->>FE: "Total revenue in Q2 2026?"
    FE->>PX: POST /api/analyst/chat (JWT)
    PX->>PX: verify JWT, rate limit (20/min), validate body
    PX->>DB: claim / check chat_sessions owner
    PX->>W1: InternalChatRequest + secret (timeout 60 s)
    W1->>W1: validate secret + body, load memory
    W1->>W1: P-CLASSIFY → intent = data
    W1->>W2: question + schema summary
    W2-->>W1: sql_candidate, period, source_views
    W1->>W3: sql_candidate
    W3->>W3: SQL Guard (read-only, allow-list, LIMIT 1001)
    W3->>DB: run as nexora_readonly (8 s timeout)
    DB-->>W3: rows
    W3-->>W1: columns, rows (max 1000), truncated
    W1->>W5: question + rows + period
    W5-->>W1: answer, key_numbers, chart (numbers checked in code)
    W1-->>PX: ChatResponse (sql + source + data_period)
    W1->>DB: audit rows (nexora_audit, INSERT only)
    PX-->>FE: 200 ChatResponse
    FE-->>M: answer, KPI cards, chart/table, SQL, source, period
```

If the SQL fails the guard or the database, WF-1 asks WF-2 for a corrected query (at most 2 corrections, only while at least 30 s of the 50 s budget remain).

### 3.3 n8n workflow map

```mermaid
flowchart TB
    subgraph CHAT["Chat path (webhook)"]
        WF1["WF-1 Main Orchestrator<br/>validate · classify · route · respond · audit"]
        WF2["WF-2 SQL Analyst<br/>P-SQL (+ corrective retry)"]
        WF3["WF-3 Safe Executor<br/>SQL Guard · read-only run"]
        WF5["WF-5 Insight Writer<br/>P-INSIGHT"]
        WF4["WF-4 Knowledge Agent<br/>embed · retrieve · P-RAG"]
        WF1 -->|data| WF2 --> WF3 --> WF5
        WF1 -->|definition| WF4
        WF1 -->|"unsafe / out of scope"| BLK["blocked ChatResponse"]
        WF1 -->|"wants human"| ESC["Gmail escalation"]
    end
    subgraph BATCH["Background"]
        WF6["WF-6 Ingestion<br/>webhook · manual · sweep every 5 min"]
        WF7["WF-7 Monday Digest<br/>Mon 08:00 Cairo"]
        WF8["WF-8 Error Handler<br/>error trigger · hourly alerts"]
    end
    WF7 --> WF3
    WF6 -.->|"chunks + vectors"| WF4
    WF1 & WF2 & WF3 & WF4 & WF5 & WF6 & WF7 -.->|"on error"| WF8
```

| ID | Purpose | Trigger | AI used |
| --- | --- | --- | --- |
| WF-1 | Validate, classify, route, respond, audit | Webhook `POST /webhook/nexora-chat` | P-CLASSIFY (Groq) |
| WF-2 | Write one read-only SQL candidate | Called by WF-1 | P-SQL (Groq) |
| WF-3 | Guard and run SQL read-only | Called by WF-1, WF-7 | none (code) |
| WF-4 | Retrieve allowed chunks, grounded answer | Called by WF-1 | Gemini embeddings + P-RAG (Groq) |
| WF-5 | Explain the result, key numbers, chart spec | Called by WF-1 | P-INSIGHT (Groq) |
| WF-6 | PDF → text → chunks → embeddings; stuck-document sweep | Webhook, manual, every 5 min | Gemini embeddings |
| WF-7 | Weekly digest HTML report | Monday 08:00 Africa/Cairo, manual | P-DIGEST (Gemini) |
| WF-8 | Log errors, escalate repeats, hourly thresholds | Error trigger, hourly | none |

### 3.4 Database and roles

```mermaid
flowchart LR
    subgraph PUBLIC["schema public (RLS on every table)"]
        S[(sales)] --- P[(properties)]
        S --- A[(agents)]
        S --- C[("customers<br/>PII")]
        D[(documents)] --- DC[("document_chunks<br/>vector 768")]
        CS[(chat_sessions)]
        AL[(audit_log)]
        MEM[(n8n_chat_histories)]
    end
    subgraph ANALYTICS["schema analytics (no PII)"]
        VS[v_sales]; VA[v_agents]; VP[v_properties]
    end
    subgraph OPS["schema ops"]
        VC[v_daily_cost]; VH[v_daily_health]; VR[v_recent_issues]; MP[(model_prices)]
    end
    RO([nexora_readonly]) -->|SELECT| ANALYTICS
    AU([nexora_audit]) -->|INSERT only| AL
    OR([nexora_ops_read]) -->|SELECT| OPS
    KR([nexora_knowledge_read]) -->|EXECUTE match_document_chunks| DC
    IN([nexora_ingest]) -->|"status + replace_document_chunks"| D
    ME([nexora_memory]) -->|SELECT, INSERT| MEM
    SR([service_role<br/>proxy only]) --> CS
```

No AI role can read `customers`. The views are owned by `nexora_views_owner`, which can read only the tables the views need.

## 4. Repository structure

```text
.
├── ai-automation/        # n8n: 8 workflow JSON exports (inactive, placeholders only) + import guide
├── db/                   # Supabase/Postgres: migrations 001–010, seed, model prices, tests, data dictionary
│   ├── migrations/       #   001–010: schemas, tables, roles, views, functions, grants + RLS, cron, fixes, chat memory
│   └── tests/            #   115 role and behaviour tests (rolled back after the run)
├── docs/                 # Blueprint, business case, technical docs, prompt library, runbook, security review, testing
│   ├── images/           #   screenshots used in this README
│   └── reference/        #   API Contracts v1.4.2 and web app requirements (PDF, partly Arabic)
├── eval/                 # Eval set (42 cases, expected values from the seed) + offline SQL Guard and workflow tests
├── frontend/             # Static web app (no build): login, chat, knowledge, monitoring, reports
├── prompts/              # Prompt library, generated from the n8n workflows
├── proxy/                # FastAPI proxy: auth, ownership, rate limit, n8n client, knowledge, reports, monitoring
│   └── tests/            #   pytest suite (76 tests)
├── tools/                # extract_prompts.py (rebuilds prompts/ from the workflows)
├── LICENSE
└── README.md
```

## 5. How to run

You need: a Supabase project, an n8n instance (cloud or self-hosted), Python 3.11+, a Groq API key and a Gemini API key.

### 5.1 Database (Supabase)

1. **Extensions:** Database › Extensions → enable `vector` and `pg_cron`.
2. **Buckets:** Storage → create two **private** buckets: one for knowledge PDFs (suggested `knowledge`, 15 MB, `application/pdf`) and one for weekly reports. The names go into `DOCUMENTS_BUCKET` and `REPORTS_BUCKET`.
3. **Migrations and seed:**
   ```bash
   export DB="postgresql://postgres:<PASSWORD>@db.<PROJECT_REF>.supabase.co:5432/postgres?sslmode=require"
   for f in db/migrations/0*.sql; do psql "$DB" -v ON_ERROR_STOP=1 -f "$f"; done
   psql "$DB" -v ON_ERROR_STOP=1 -f db/model_prices.sql
   psql "$DB" -v ON_ERROR_STOP=1 -f db/seed.sql      # demo data only – it TRUNCATEs sales
   ```
4. **Role passwords:** set a strong, different password for each `nexora_*` role (`ALTER ROLE … PASSWORD …`). Keep them only in n8n credentials.
5. **API settings:** keep `analytics` and `ops` **out** of "Exposed schemas". Turn **off** public sign-up and create the user accounts by hand.
6. **Chat memory:** migration `010_chat_memory.sql` (run by the loop above) creates `public.chat_memory (id, session_id uuid, role 'user'|'assistant', content, sql_used, created_at)` with RLS on, and grants **SELECT + INSERT only** to `nexora_memory`. In WF-1 both `Load Chat Memory` (last 6 messages of the session, newest first) and `Save Chat Memory` (one `user` + one `assistant` row per answered data/definition question) use the n8n credential **Nexora Memory** (role `nexora_memory`). If loading memory fails, WF-1 continues with an empty history. Rows older than 30 days are deleted by `ops.apply_retention()`. The older table `public.n8n_chat_histories` is kept for compatibility but no workflow uses it.
7. **Check:** `psql "$DB" -f db/tests/run_all.sql` – expect 114 / 115 PASS (RO-31 `pg_sleep` is a known gap).

Full details: [`db/README.md`](db/README.md).

### 5.2 n8n workflows

Import in this order (each one's dependencies must exist first):

`WF-8 → WF-3 → WF-2 → WF-5 → WF-4 → WF-6 → WF-7 → WF-1`

Then:
1. Replace `REPLACE_WITH_WF*_WORKFLOW_ID` with the new workflow IDs.
2. Create the credentials: NEXORA Groq API (Bearer), NEXORA Groq API (Header Auth), NEXORA Gemini API (Header Auth), NEXORA Internal Webhook Secret, NEXORA Ingest Webhook Header Auth, Postgres credentials for `nexora_readonly`, `nexora_knowledge_read`, `nexora_ingest`, `nexora_memory`, `nexora_audit`, and NEXORA Escalation Gmail.
3. Bind NEXORA Internal Webhook Secret (header `x-nexora-webhook-secret`, same value as the proxy) to the `Chat Webhook` node in WF-1, and set the escalation email. In WF-7, node `POST /api/internal/reports`, replace `REPLACE_WITH_PROXY_BASE_URL` with the proxy host (the URL becomes `https://<your-proxy-host>/api/internal/reports`; the proxy must be reachable from n8n).
4. Activate WF-8, then the child workflows, then WF-1.

Full details: [`ai-automation/README.md`](ai-automation/README.md).

### 5.3 FastAPI proxy

```bash
cd proxy
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # fill in the values (see section 6)
set -a && source .env && set +a # the proxy does not load .env by itself
uvicorn main:app --port 8000    # one process, no --reload (rate limit is in memory)
```

In real mode the proxy stops at startup and lists every missing required variable.

### 5.4 Frontend

Edit `frontend/js/config.js`. The repository ships placeholders on purpose:

| Key | Repository value | Set it to |
| --- | --- | --- |
| `API_BASE_URL` | `http://localhost:8000` (local default) | Your deployed proxy, e.g. `https://<your-proxy-host>` |
| `SUPABASE_URL` | `https://YOUR_PROJECT_REF.supabase.co` | Supabase › Project Settings › API › Project URL |
| `SUPABASE_ANON_KEY` | `YOUR_SUPABASE_ANON_KEY` | The **public anon** key (never the `service_role` key). The anon key is safe in a browser only because RLS blocks every NEXORA table for `anon`/`authenticated` (DB tests API-anon-1…6) |
| `USE_MOCK` | `false` | `true` only for an offline UI demo |

Also set `ALLOWED_ORIGIN` on the proxy to the exact origin of the web app. Then serve the folder with any static server, for example VS Code Live Server or:

```bash
cd frontend && python3 -m http.server 5500
# open http://localhost:5500/login.html
```

### 5.5 Mock mode quick start (no Supabase, no n8n)

- **Frontend only:** set `USE_MOCK: true` in `frontend/js/config.js` and open `chat.html`. Try a normal question, a question containing `delete` (blocked), `fail` (failed), `commission` (definition with citations) or `xss` (escaping test).
- **Proxy only:**
  ```bash
  export MOCK=true SUPABASE_JWT_SECRET=dev-secret ALLOWED_ORIGIN=http://localhost:5500
  uvicorn main:app --port 8000
  TOKEN=$(python scripts/make_dev_token.py user-a)
  curl -s -X POST http://localhost:8000/api/analyst/chat \
    -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
    -d '{"request_id":"11111111-1111-4111-8111-111111111111","session_id":"22222222-2222-4222-8222-222222222222","question":"Total revenue?","locale":"en"}'
  ```

## 6. Configuration

No real secrets are stored in this repository. `.env` is git-ignored; only `proxy/.env.example` (names only) is tracked.

| Variable | Where | Type | Purpose |
| --- | --- | --- | --- |
| `API_BASE_URL` | `frontend/js/config.js` | Public | URL of the FastAPI proxy |
| `SUPABASE_URL` | `config.js` and `proxy/.env` | Public | Supabase project URL |
| `SUPABASE_ANON_KEY` | `frontend/js/config.js` | Public | Browser login only; RLS blocks every table for `anon` |
| `USE_MOCK` | `frontend/js/config.js` | Config | `true` = offline UI demo |
| `MOCK` | `proxy/.env` | Config | `true` = return the contract mock, no Supabase/n8n needed |
| `ALLOWED_ORIGIN` | `proxy/.env` | Config | CORS origin(s) of the web app, comma-separated |
| `SUPABASE_SERVICE_ROLE_KEY` | `proxy/.env` | **Secret** | Sessions, Storage, documents, monitoring (server only) |
| `SUPABASE_JWT_SECRET` | `proxy/.env` | **Secret** | HS256 JWT check (or use `SUPABASE_JWKS_URL`) |
| `SUPABASE_JWKS_URL` | `proxy/.env` | Config | Asymmetric JWT check |
| `N8N_CHAT_WEBHOOK_URL` | `proxy/.env` | **Secret** | WF-1 webhook |
| `N8N_WF6_WEBHOOK_URL` | `proxy/.env` | **Secret** | WF-6 ingestion webhook |
| `NEXORA_N8N_WEBHOOK_SECRET` | `proxy/.env` + WF-1 + n8n credentials | **Secret** | Shared secret, header `x-nexora-webhook-secret` |
| `N8N_TIMEOUT_SECONDS` | `proxy/.env` | Config | WF-1 timeout, default `60` |
| `REPORTS_BUCKET` | `proxy/.env` | Config | Private bucket for weekly digests (required in real mode) |
| `DOCUMENTS_BUCKET` | `proxy/.env` | Config | Private bucket for knowledge PDFs |
| Groq / Gemini API keys, DB role passwords, Gmail OAuth | n8n credentials | **Secret** | Never in Git |

## 7. The 3 guardrails

| # | Guardrail | How it is enforced | How it is tested |
| --- | --- | --- | --- |
| **G1** | **Read-only** – no change to any data | (1) P-CLASSIFY marks write requests `unsafe` → blocked; (2) WF-3 SQL Guard accepts one `SELECT`/`WITH` only, blocks write/DDL words, comments, `;`, `UNION`, unknown functions, and caps rows at 1001; (3) `nexora_readonly` has SELECT on 3 views only, read-only transactions, 8 s timeout | DB tests RO-20…RO-25, LS-02, LS-04; guard tests GT-01…06, 13, 15; eval A01–A04 |
| **G2** | **No personal data** | PII lives only in `public.customers`; no view exposes it; no AI role can read it; the guard blocks `public.`, `customers`, system catalogs, `SELECT *`; the classifier blocks PII requests; `audit_log` masks phones and e-mails on insert | DB tests RO-10, KR-13, IN-11, BH-01, BH-14; guard tests GT-07…12, 14, 16; eval A05–A06 |
| **G3** | **Transparency** – every data answer shows its SQL, source and period | `Assemble ChatResponse` (WF-1) always fills `sql`, `source`, `data_period`; the web app always shows the SQL block, Source and Period; definition answers show `grounded` and page citations that WF-4 checks against the retrieved chunks | Contract tests in `proxy/tests/test_contract_shapes.py`; eval D01–D20 (pending live run) |

## 8. Security summary

- The browser never talks to n8n or to Postgres. All secrets stay on the proxy or in n8n credentials.
- `user_id` comes only from the verified JWT (`sub`). Identity sent by the browser is ignored.
- Session ownership: another user's `session_id` returns `404 NOT_FOUND` with the same body as a missing session (no IDOR).
- Rate limit: 20 requests per minute per user → `429` with `Retry-After`.
- Constant-time secret comparison (`hmac.compare_digest` in the proxy, XOR loop in WF-1).
- Least-privilege database roles (6 login roles) and RLS on every table.
- Responses are rendered with `textContent` only (no `innerHTML` for model output); digest reports open in a sandboxed iframe.
- Audit log: one `chat_request` row per request plus SQL and LLM rows, PII masked, question text cleared after 30 days.
- Knowledge documents: a user sees shared documents and their own private ones; view and delete check ownership on the server (404 for anything else); new uploads are private unless “Share with all users” is ticked.
- CORS accepts any `localhost` port only when `ALLOWED_ORIGIN` is itself a localhost origin (local development).
- Known limits are listed honestly in [`docs/06_Security_and_Ethics_Review.md`](docs/06_Security_and_Ethics_Review.md) (for example `pg_sleep` cannot be revoked on Supabase).

## 9. Testing

| Suite | Command | Last result (2026-12-04) |
| --- | --- | --- |
| Proxy (pytest) | `cd proxy && python -m pytest -q` | **76 passed** |
| Database roles and behaviour | `psql "$DB" -f db/tests/run_all.sql` | **114 / 115 PASS** on a clean local rebuild of migrations 001–010 (RO-31 `pg_sleep`, known gap). Supabase run: pending manual verification |
| Read-only login settings | `psql "$SUPABASE_DB_READONLY_URL" -f db/tests/login_settings.sql` | All 5 checks as expected (local) |
| SQL Guard (offline) | `node eval/guard_tests.mjs ai-automation/workflows/WF-3_Safe_Executor.json` | **21 / 21 passed** |
| Workflow retry / memory paths (offline) | `node eval/workflow_retry_tests.mjs ai-automation/workflows` | **17 / 17 passed** (real node code, simulated LLM replies; not a live n8n run) |
| End-to-end eval (LLM) | Run the 42 questions in `eval/eval_set.csv` through the live chat | **Pending live run** (needs n8n + Groq + Gemini + Supabase) |

Details: [`docs/07_Testing_and_Evaluation.md`](docs/07_Testing_and_Evaluation.md).

## 10. Troubleshooting

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| Proxy will not start: "Missing required environment variables…" | Real mode with empty variables | Fill the listed variables, or set `MOCK=true` |
| Every chat returns a Failed card (502) | n8n down, wrong webhook URL/secret, or WF-1 not active | Check the n8n execution list; check migration 010 ran; compare the secret in WF-1 and `.env` |
| Failed card with TIMEOUT (504) | WF-1 did not answer within 60 s | Check Groq/Gemini status and the WF-1 execution |
| 401 and redirect to login | Expired or invalid JWT, wrong `SUPABASE_JWT_SECRET`/JWKS | Sign in again; check the JWT method of the project |
| 404 "Session not found" | Session belongs to another user | Click "+ New chat" |
| 429 | More than 20 questions per minute | Wait for `Retry-After` seconds |
| CORS error in the browser | Web app origin not in `ALLOWED_ORIGIN` | Add the exact origin (scheme + host + port) |
| Document stays "processing" | WF-6 stopped | The 5-minute sweep marks it `failed / PROCESSING_TIMEOUT` after 10 minutes; re-upload |
| Monitoring says “unpriced calls” | Model name missing from `ops.model_prices` | Add the verified price for the exact model name (`db/model_prices.sql` has the template) |

More: [`docs/05_Runbook.md`](docs/05_Runbook.md).

## 11. Roadmap

| Phase | Focus |
| --- | --- |
| 1. Pilot | One sales team, web channel, fix the must-fix list, run the eval set, weekly digest |
| 2. Scaling | Hosted proxy with shared rate limit, more data views, Future Notification Integrations |
| 3. Governance | Dev/prod split, eval gate before every prompt change, quarterly access review |
| 4. Training | 30-minute onboarding, "how to read the SQL" guide, prompt-change training for the team |
| 5. Adoption | Track weekly active users, questions per user, answer accuracy, time-to-answer |

Full roadmap and KPIs: [`docs/01_System_Blueprint.md`](docs/01_System_Blueprint.md).

## 12. Documents

| Document | Content |
| --- | --- |
| [DELIVERABLES_CHECKLIST.md](docs/DELIVERABLES_CHECKLIST.md) | Required deliverables mapped to files, with status and gaps |
| [RELEASE_READINESS_REPORT.md](docs/RELEASE_READINESS_REPORT.md) | Hardening release: fixes, test evidence, manual steps, upload commands |
| [01_System_Blueprint.md](docs/01_System_Blueprint.md) | Problem, users, architecture, data flow, roadmap, KPIs |
| [02_Business_Case.md](docs/02_Business_Case.md) | Costs, scenarios, ROI formula, break-even, risks |
| [03_Technical_Documentation.md](docs/03_Technical_Documentation.md) | Every component in depth |
| [04_Prompt_Library.md](docs/04_Prompt_Library.md) | All prompts, schemas, guardrails, test cases |
| [05_Runbook.md](docs/05_Runbook.md) | Monitoring, retries, fallback, escalation, playbooks |
| [06_Security_and_Ethics_Review.md](docs/06_Security_and_Ethics_Review.md) | Security, privacy, injection, guardrails, ethics, disclosures |
| [07_Testing_and_Evaluation.md](docs/07_Testing_and_Evaluation.md) | Test suites, results, acceptance matrix |
| [DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md) | Live demo steps and backup plan |
| [PRESENTATION_CONTENT.md](docs/PRESENTATION_CONTENT.md) | Slide text and speaker notes |
| [QA_PREPARATION.md](docs/QA_PREPARATION.md) | Likely committee questions with short answers |
| [ARCHITECTURE.md](docs/ARCHITECTURE.md) | Web app and proxy sequences, error mapping |
| [ACCEPTANCE.md](docs/ACCEPTANCE.md) | Web app and proxy acceptance matrix |
| [CHANGELOG_v1.4.2_alignment.md](docs/CHANGELOG_v1.4.2_alignment.md) | Contract alignment changes |
| [db/README.md](db/README.md), [data_dictionary.md](db/data_dictionary.md), [security_test_report.md](db/security_test_report.md) | Data layer |
| [ai-automation/README.md](ai-automation/README.md) | Workflow import guide |
| [docs/reference/](docs/reference/) | API Contracts v1.4.2, web app requirements (PDF) |

## Team

Omar Ayman · Abdullah Mohamed Ibrahim · Abdalla Mohamed Awad · Amen Reda · Ali Ashour · Mennatullah Ibrahim

## 13. License

MIT – see [LICENSE](LICENSE).
