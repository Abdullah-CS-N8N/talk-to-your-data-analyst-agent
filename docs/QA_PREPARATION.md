# Q&A Preparation – likely committee questions

Short answers, all based on the repository. "We" = the team.

## Architecture and AI

**1. Why n8n instead of writing the agents in Python?**
n8n gives a visual, exportable workflow for each agent, built-in retries, credentials and an error workflow (WF-8). All workflows are in Git as JSON. The parts that must be exact – the SQL Guard, schema checks, number checks – are code nodes.

**2. Is this really multi-agent?**
Yes. WF-1 routes to specialist agents with separate prompts and jobs: SQL analyst (WF-2), insight writer (WF-5), knowledge agent (WF-4), digest writer (WF-7). WF-3 is a deterministic executor between them. They communicate through fixed JSON schemas.

**3. Which models and why?**
Groq `openai/gpt-oss-120b` (temperature 0, JSON mode) for classify, SQL, insight and RAG – fast and low cost. Gemini `gemini-embedding-001` (768 dimensions) for embeddings and `gemini-3.5-flash-lite` for the weekly digest. Model names are in the HTTP nodes and can be changed after an eval run.

**4. What happens when the model writes wrong SQL?**
WF-2 checks the JSON shape and that the views used match `source_views`. WF-3 guards it. If the guard or the database rejects it, WF-1 sends the error back to WF-2 for a correction – at most 2 times and only while ≥ 30 s of the 50 s budget remain. Then a controlled failure is returned. And the SQL is always shown, so a wrong filter is visible.

**5. How do you stop hallucinated numbers?**
WF-5 validates every key number against the SQL rows in code (sum/avg/min/max/count or an existing value). WF-7 rejects any number in the digest that is not in the facts. Otherwise: one retry, then `LLM_ERROR`.

**6. How does RAG keep users from seeing others’ documents?**
Access control happens **before** the LLM: `match_document_chunks(vector, k, user_id)` returns only indexed documents that are shared or owned by the user. Tested: KR-01…KR-03.

**7. What if the answer is not in the documents?**
P-RAG must return `grounded = false` with an empty citation list and a reason; code enforces this. Chunks under similarity 0.5 are dropped.

## Security and ethics

**8. Can the AI delete or change data?**
No – three layers (G1): classifier blocks, SQL Guard allows a single SELECT only, and the DB role `nexora_readonly` has SELECT on 3 views in read-only transactions. Tested: RO-20…RO-25, LS-02, LS-04, GT-01…GT-06.

**9. Can it leak customer personal data?**
No AI role can read `customers`; no view has PII; the guard blocks `customers`, `public.` and `SELECT *`; logs mask phones and e-mails. Tested: RO-10, BH-01, BH-14, GT-07…GT-12.

**10. What about prompt injection?**
Inputs, history, PDF chunks and data rows are marked as untrusted in every prompt; outputs must match exact schemas; model SQL never runs without the guard and the read-only role. The live injection eval (I01–I03) is still pending – we say so.

**11. Where are the secrets?**
Only on the proxy server and in n8n credentials. The browser has the public Supabase anon key, which can read nothing (tests API-anon-1…6). `.env` is git-ignored.

**12. What can’t you guarantee?**
`pg_sleep` cannot be revoked on Supabase (mitigated by the guard and an 8 s timeout); the guard is pattern-based, not a full parser; LLM answers can still be wrong; document authorization lives in the proxy because it uses the service role (covered by 18 tests). Full list: `docs/06_Security_and_Ethics_Review.md` §13.

**13. Is it fair to rank agents by revenue?**
It shows facts, not judgements. Agents appear by code only. Rankings ignore tenure (A11 joined Sep 2025, A12 left Jul 2025); managers should use the SQL and period to see the context.

## Testing and quality

**14. How did you test it?**
Database: 115 role and behaviour tests on a clean rebuild, 114 pass (RO-31 known). Proxy: 76 pytest tests pass. SQL Guard: 21/21 offline. Workflow retry paths: 17/17 offline (not a live n8n run). All re-run on 4 Dec 2026.

**15. What is your accuracy?**
Not measured yet on the live LLM. We built a 42-question eval set with expected values from hand-written SQL on the seed (e.g. Q2 2026 = 518,284,000 EGP). Targets from the contract: ≥ 17/20 data, 100 % attacks blocked. [Replace with the real score if the run is done.]

**16. Why do the screenshots show sample data?**
They were taken before the live integration. The live demo shows real answers; new screenshots are on our to-do list.

## Operations

**17. What happens if Groq or n8n is down?**
The proxy returns a clear Failed card (502) or Timeout (504) after 60 s; no internal details. The digest has a deterministic fallback text. Playbooks are in `docs/05_Runbook.md`.

**18. How do you monitor cost?**
Every LLM call is an audit row with model and tokens; a trigger computes cost from `ops.model_prices`; `ops.v_daily_cost` shows it per day. Honest note: verified prices for the Groq model and the digest model still have to be added; until then those calls are shown as “unpriced”, never as zero.

**19. How is a human brought in?**
If the user asks for a person, WF-1 sends an escalation e-mail with the question and request id. WF-8 records an escalation when the same workflow fails 3 times in 10 minutes. Sending WF-8 alerts by e-mail is a next step.

**20. Does it scale?**
LLM cost is ~0.0013 USD per question (estimate). The proxy rate limiter is in memory, so today it must run as one process; the scaling phase moves it to a shared store.

## Business

**21. What is the ROI?**
We give a formula, not a promise: Saving = Q × r × t/60 × H; ROI = (S − C)/C. With stated assumptions (1,000 questions, 50 % analyst work, 15 min, 6 USD/h) → ≈ 750 USD saving vs ≈ 35 USD cost. The pilot will measure r and t.

**22. What if nobody uses it?**
Then ROI is zero – which is why adoption KPIs (weekly active users, questions per user, success rate) are measured from the audit log from day one.

**23. Could you sell it?**
Options: internal tool, per-seat, per-question or setup + support. Selling to other companies needs multi-tenant data separation and a check of n8n’s licence terms.

## Process

**24. What would you do with two more weeks?**
Run the live checks and the 42-question evaluation, add verified model prices, deploy, and add e-mail notifications to WF-8. (The chat-memory migration, follow-up history, monitoring and document ownership fixes are already in the code.)

**25. What was the hardest part?**
Making separately built components agree on one contract (e.g. the chat memory table and follow-up history were integration gaps we found in our own audit).
