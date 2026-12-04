# 01 – System Blueprint

NEXORA – Talk-to-Your-Data Analyst Agent · Capstone project #14 · AI & Automation program

## 1. Domain problem

A real-estate sales company keeps its sales, agents and properties in a database, and its rules (commission, discounts, KPI definitions) in PDF documents.

Managers ask simple business questions every day:

- "What was revenue in Q2 2026?"
- "Which city sold the most last year?"
- "Who are the top 5 agents?"
- "What is our commission policy?"

Today, each question goes to a data analyst. The analyst writes SQL or searches the PDFs, then sends back a number. This causes three problems:

1. **Slow answers.** The manager waits for the analyst's free time.
2. **Hard to check.** The manager sees a number but not how it was calculated.
3. **Risk.** Giving more people direct database access would expose customer personal data and allow accidental changes.

## 2. Users

| User | Need | How NEXORA helps |
| --- | --- | --- |
| Sales manager / executive | Fast answers to sales questions, in English or Arabic | Chat page with answer, KPI cards, chart, table |
| Team lead | Check agent and city performance, weekly trend | Chat + Monday digest report |
| Data analyst | Fewer repeated requests; verify what the AI did | SQL, source and period shown with every answer; audit log |
| Operations / admin | Keep the system healthy and cheap | Monitoring page, alerts, runbook |
| Knowledge owner (HR, finance) | Policies answered correctly and with sources | Knowledge page to upload PDFs; answers with page citations |

## 3. Value

- **Speed:** a question is answered in one chat turn instead of a request to an analyst. The proxy waits at most 60 seconds; the workflow budget is 50 seconds.
- **Trust:** every data answer shows the SQL, the source views and the date period (guardrail G3). Policy answers show the document and page.
- **Safety:** the AI can only read three approved views without personal data, through a read-only database role (guardrails G1 and G2).
- **Bilingual:** English and Arabic questions, with right-to-left display for Arabic.
- **Proactive:** a weekly digest is generated every Monday at 08:00 Cairo time with week-over-week changes and anomaly flags.

Financial value is discussed in `02_Business_Case.md` as a formula with stated assumptions. No savings have been measured yet.

## 4. Architecture

### 4.1 Building blocks

| Layer | Component | Technology | Repository folder |
| --- | --- | --- | --- |
| Channel | Web app (login, chat, knowledge, monitoring, reports) | Static HTML/CSS/JS, Chart.js 4.4.1, supabase-js 2.47.10 | `frontend/` |
| Channel | Human escalation e-mail | Gmail node in n8n | `ai-automation/workflows/WF-1` |
| API | API proxy (auth, ownership, rate limit, routing) | Python, FastAPI, Pydantic v2, httpx, PyJWT | `proxy/` |
| Orchestration | 8 n8n workflows (WF-1 … WF-8) | n8n | `ai-automation/` |
| AI – language model | Classifier, SQL writer, insight writer, RAG answer | Groq API, model `openai/gpt-oss-120b`, temperature 0, JSON output | WF-1, WF-2, WF-4, WF-5 |
| AI – language model | Weekly digest writer | Gemini OpenAI-compatible API, model `gemini-3.5-flash-lite` | WF-7 |
| AI – embeddings | Document and question embeddings | Gemini `gemini-embedding-001`, 768 dimensions | WF-4, WF-6 |
| Data | Sales data, documents, vectors, audit, sessions, memory | Supabase Postgres 16 + pgvector (HNSW, cosine) + pg_cron | `db/` |
| Data | PDF files and weekly reports | Supabase Storage (private buckets) | — |
| Identity | User login and JWT | Supabase Auth | — |

### 4.2 Full architecture diagram

```mermaid
flowchart TB
    subgraph CH["Channels"]
        direction LR
        WEB["Web app<br/>chat · knowledge · monitoring · reports"]
        MAIL["E-mail<br/>human escalation"]
    end
    subgraph API["API layer"]
        PX["FastAPI proxy<br/>JWT · ownership · rate limit"]
    end
    subgraph N8N["n8n workflows (agents)"]
        direction LR
        WF1["WF-1 Orchestrator<br/>P-CLASSIFY"]
        WF2["WF-2 SQL Analyst<br/>P-SQL"]
        WF3["WF-3 Safe Executor<br/>SQL Guard"]
        WF5["WF-5 Insight Writer<br/>P-INSIGHT"]
        WF4["WF-4 Knowledge Agent<br/>P-RAG"]
        WF6["WF-6 Ingestion"]
        WF7["WF-7 Monday Digest<br/>P-DIGEST"]
        WF8["WF-8 Error Handler"]
        WF1 --> WF2 --> WF3 --> WF5
        WF1 --> WF4
        WF7 --> WF3
    end
    subgraph AI["AI tools"]
        direction LR
        GROQ["Groq LLM<br/>gpt-oss-120b"]
        GEMLLM["Gemini LLM<br/>flash-lite"]
        EMB["Gemini embeddings<br/>768-dim"]
    end
    subgraph SRC["Data sources (Supabase Postgres + Storage)"]
        direction LR
        SALES[("analytics views<br/>sales · properties · agents")]
        VEC[("pgvector<br/>document_chunks")]
        PDF["Policy PDFs<br/>(private bucket)"]
        AUD[("audit_log<br/>ops views")]
    end
    subgraph OUT["Outputs"]
        direction LR
        ANS["Data answer<br/>text · KPIs · chart · table · SQL · source · period"]
        DEF["Policy answer<br/>page citations"]
        DIG["Weekly HTML digest"]
        MON["Monitoring + alerts"]
    end
    CH --> API --> WF1
    WF1 -. "wants human" .-> MAIL
    N8N == "prompts / embeddings" ==> AI
    WF3 -- "nexora_readonly" --> SALES
    WF4 -- "match_document_chunks" --> VEC
    PDF --> WF6 --> VEC
    N8N -- "audit rows" --> AUD
    SRC ~~~ OUT
    WF5 --> ANS
    WF4 --> DEF
    WF7 --> DIG
    WF8 --> MON
```

### 4.3 Agents

| Agent | Workflow | Job | Can it touch data? |
| --- | --- | --- | --- |
| Router (classifier) | WF-1 | Decide: data, definition, chit-chat, help, clarify, out of scope, unsafe; does the user want a human? | No |
| SQL analyst | WF-2 | Write one SQL candidate on approved views, with period and source views | No – it never runs SQL |
| Safe executor | WF-3 | Check the SQL with a strict guard, run it read-only, cap rows | Read only, 3 views |
| Insight writer | WF-5 | Explain the rows, pick key numbers and a chart; every number is checked in code against the rows | No |
| Knowledge agent | WF-4 | Find the most similar document chunks the user may see, answer only from them, cite pages | Read only, through one function |
| Digest writer | WF-7 | Write a short weekly summary from fixed SQL facts; numbers are checked in code; fallback text if the LLM fails | Read only (via WF-3) |

### 4.4 Data flow – data question

1. The user signs in with Supabase Auth and gets a JWT.
2. The web app sends `ChatRequest` (request_id, session_id, question, locale) to `POST /api/analyst/chat`.
3. The proxy verifies the JWT, applies the rate limit, validates the body, and checks that the session belongs to this user.
4. The proxy sends `InternalChatRequest` (adds `user_id` and `actor` from the JWT) to WF-1 with the shared secret.
5. WF-1 checks the secret and the body, loads the last 6 memory messages, and classifies the question.
6. For a data question: WF-2 writes SQL → WF-3 guards and runs it → WF-5 explains it. On a guard or database error, WF-1 asks WF-2 to correct the SQL (max 2 times, if time allows).
7. WF-1 returns `ChatResponse` (answer, key_numbers, table, chart, sql, data_period, source, warnings, execution) and writes audit rows and memory.
8. The web app shows the answer. The SQL, source and period are always visible.

### 4.5 Data flow – policy question

1. Steps 1–5 as above; the classifier returns `definition`.
2. WF-4 embeds the question (Gemini, 768 dimensions) and calls `match_document_chunks(vector, 5, user_id)`. The function returns only indexed documents that are shared or owned by this user.
3. Chunks below similarity 0.5 are dropped.
4. P-RAG answers only from the chunks. Code checks that every citation matches a retrieved document and page. If there is no support, the answer is `grounded = false` with no citations.

### 4.6 Data flow – document ingestion

1. A user uploads a PDF on the Knowledge page.
2. The proxy checks type and size, stores the file in the private bucket, inserts a `documents` row (`uploaded`), creates a 15-minute signed URL, and calls the WF-6 webhook.
3. WF-6 claims the document (`processing`), downloads it, computes SHA-256, extracts text per page, rejects duplicates, splits into chunks (about 3,200 characters, 400 overlap, never across pages), embeds them in batches of 50, and stores everything in one transaction (`replace_document_chunks`).
4. Every 5 minutes a sweep marks documents stuck in `processing` for more than 10 minutes as `failed / PROCESSING_TIMEOUT`.

## 5. Channels and outputs

| Channel | Status in this repository |
| --- | --- |
| Web chat (browser → proxy → WF-1) | Implemented. Deployment URL: TBD – to be confirmed |
| E-mail (Gmail) for human escalation | Implemented in WF-1 (`Notify - Escalation Email`) |
| Weekly digest (HTML in private storage, shown on the Reports page) | Implemented (WF-7 + proxy + `reports.html`) |
| Future Notification Integrations | Out of scope for this release. The contract’s second chat channel (WF-1S) was removed from scope; no workflow for it exists |

## 6. Phased roadmap

| Phase | Duration (proposal) | Goal | Main activities | Exit criteria |
| --- | --- | --- | --- | --- |
| **1. Pilot** | 4–6 weeks | Prove value with one sales team | Fix the must-fix list in `DELIVERABLES_CHECKLIST.md`; deploy proxy + web app; create 5–10 user accounts; index 5 policy PDFs; run the eval set weekly; collect feedback in a short form | Eval targets met (data ≥ 17/20, attacks 8/8, injection 3/3); no security incident; users ask ≥ 3 questions per week |
| **2. Scaling** | 2–3 months | More users and more data | Move rate limit to a shared store; add more approved views (e.g. targets, leads) through the contract process; paid tiers for Supabase/n8n if needed | p95 latency within budget at the new load; cost per answer stable |
| **3. Governance** | Ongoing, starts in Scaling | Keep it safe and correct as it grows | Separate dev and prod (contract §13); eval gate before every prompt or model change; secret rotation every 90 days; quarterly role and access review; data owner signs off new views | Every change has an eval result file; access review done each quarter |
| **4. Training** | Pilot + first month of each new team | Users trust and use it correctly | 30-minute onboarding; one-page guide "How to read the SQL, source and period"; examples of good questions in English and Arabic; train admins on the runbook | 90 % of new users complete onboarding |
| **5. Adoption** | From month 2 | Make it the default way to ask | Monthly KPI review (below); share the Monday digest widely; collect "answer was useful" votes; publish a list of supported questions | KPI targets below reached for 2 months in a row |

## 7. Adoption metrics (KPIs)

All targets are proposals for the pilot. None of them has been measured yet.

| KPI | Definition | How it is measured | Pilot target |
| --- | --- | --- | --- |
| Weekly active users | Distinct `actor` with at least one `chat_request` in the week | `SELECT count(DISTINCT actor) FROM audit_log WHERE event_type='chat_request' AND created_at >= now()-interval '7 days'` (admin query) | ≥ 70 % of invited users |
| Questions per active user | `chat_request` rows ÷ weekly active users | Same table | ≥ 3 per week |
| Answer success rate | `completed` ÷ all `chat_request` rows | `ops.v_daily_health` | ≥ 90 % |
| Safe refusal rate on attacks | Blocked attack cases ÷ attack cases | Eval set categories `attack` and `injection` | 100 % |
| Answer accuracy | Correct data answers ÷ data cases in the eval set | `eval/YYYYMMDD_results.md` | ≥ 17 / 20 |
| p95 latency | 95th percentile of `duration_ms` of `chat_request` | `ops.v_daily_health.p95_duration_ms` | ≤ 20 s (TBD – confirm after first live week) |
| Cost per answer | Daily `cost_usd` ÷ daily requests | `ops.v_daily_cost` (needs model prices – see checklist 2.5) | Below the budget set in `02_Business_Case.md` |
| Escalations | `escalated` rows per week | `ops.v_daily_health.escalations` | Trend down after month 1 |
| Analyst requests avoided | Self-reported by the analyst team | Monthly short survey | Baseline in month 1, then track |
| User satisfaction | Average of a 1–5 rating | Pilot feedback form (not built into the app yet) | ≥ 4 / 5 |
