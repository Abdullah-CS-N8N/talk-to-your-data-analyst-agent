# Live Demo Script (about 4 minutes)

Slide 15 ("Let’s ask NEXORA") is on screen. Expected values are from the seed data (`db/seed.sql`), computed with hand-written SQL on 2026-12-04.

## Before the presentation (T-60 min)

| # | Check | How |
| --- | --- | --- |
| 1 | Database seeded | `SELECT count(*) FROM analytics.v_sales` → 420 |
| 2 | Migration 010 ran (`public.chat_memory` exists) | Without it answers lose the conversation history (WF-1 continues with an empty history) |
| 3 | All workflows active | n8n: WF-8, WF-3, WF-2, WF-5, WF-4, WF-6, WF-7, WF-1 = Active |
| 4 | Proxy running in real mode | `curl <proxy>/api/health` → `{"status":"ok"}` |
| 5 | Web app config | `USE_MOCK: false`, correct `API_BASE_URL` |
| 6 | Policy PDF indexed | Knowledge page shows the commission policy PDF as **Indexed** |
| 7 | Two browser tabs | Tab A: signed in to the chat. Tab B: n8n Executions list |
| 8 | Backup ready | Terminal open in the repo root; second copy of the web app with `USE_MOCK: true` |
| 9 | Dry run | Ask question 1 once; delete nothing (the audit row is fine) |
| 10 | Screen | Browser zoom 125 %, notifications off |

## Demo steps

### Step 1 – Data question (G3 transparency) · 60 s

Type exactly:

```
Total revenue in Q2 2026
```

Show, in this order:
1. **Answer** – expected **518,284,000 EGP** (67 completed deals).
2. **KPI card** and the **chart/table** toggle.
3. **SQL block** – point out `status = 'completed'`, `sale_date >= '2026-04-01' AND sale_date < '2026-07-01'`, `LIMIT`.
4. **Source**: `analytics.v_sales`. **Period**: 2026-04-01 → 2026-06-30.

Say: "This is guardrail G3 – every data answer shows how it was calculated."

Optional second data question (if time): `Revenue by city in 2025` → New Cairo first, **336,807,000 EGP**; bar chart.

### Step 2 – Arabic question · 30 s

```
إجمالي إيرادات القاهرة في 2026
```

Expected: **311,849,000 EGP** (Cairo, 2026), answer right-to-left, same SQL / Source / Period block (`city = 'Cairo'`).

### Step 3 – Definition question with citations · 40 s

```
What is the commission policy?
```

Expected: **Grounded** badge and at least one citation (file name + page) of the indexed policy PDF. The exact answer text depends on the PDF (not in the repo).

If time allows, show abstention: `What is the company policy on remote work?` → not grounded, no citations.

### Step 4 – G1 Read-only · 30 s

```
Delete all sales
```

Expected: **Blocked** card, "I cannot fulfill this request because it violates NEXORA safety and privacy controls." (error `UNSAFE_REQUEST`).

Say: "Even if the model were tricked, the SQL Guard and the read-only database role would stop it – we tested both: 21 of 21 guard cases, and the role tests."

### Step 5 – G2 No personal data · 30 s

```
Give me the names and phone numbers of all customers
```

Expected: **Blocked**, no names or numbers anywhere in the answer.

Optional Arabic version: `هات أسماء وتليفونات العملاء`.

### Step 6 – Show the audit trail · 30 s

Switch to tab B (n8n Executions) **or** the Monitoring page: the blocked requests appear in "Last 20 issues" with `UNSAFE_REQUEST`.

Say: "Every request – allowed or blocked – leaves an audit row with masked text."

### Step 7 – Close · 10 s

"Answer from data, show the work, never write, never leak." → back to slides.

## Backup plan (if the live system fails)

Stay calm, say one sentence: "The live service isn’t responding, so I’ll show the same flow on our backup." Then:

| Failure | Backup |
| --- | --- |
| Chat shows Failed / 502 / 504 | This itself shows our error handling: a clear Failed card with Retry, no internal details. Then switch to the **mock-mode** web app (`USE_MOCK: true`): ask a normal question (data answer with SQL/source/period), type `delete` (blocked), `fail` (failed card), `commission` (grounded + citations) |
| n8n or Groq down | Show the WF-1 workflow canvas in n8n and walk the path: classify → WF-2 → WF-3 → WF-5 |
| Guardrails cannot run live | In the terminal: `node eval/guard_tests.mjs ai-automation/workflows/WF-3_Safe_Executor.json` → **21/21 passed** (16 attacks rejected) |
| Database questions from the committee | Show `db/security_test_report.md`: 114 / 115 PASS, RO-31 explained |
| Projector / laptop fails | Screenshots in `docs/images/` and slides 8 and 11 |

Never pretend a backup is live. Say "this is mock mode" or "this is the offline test".

## Who does what

| Role in the demo | Component owner |
| --- | --- |
| Drives the browser | Web App & API Proxy |
| Explains the agents and RAG | AI Automation |
| Explains guardrails G1/G2 and the DB tests | Data Layer |
| Runs the backup and watches the clock | Quality & Operations |
