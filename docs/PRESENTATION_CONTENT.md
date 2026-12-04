# NEXORA – Presentation Content

All slide text and speaker notes, in slide order. The deck itself is the Slides artifact **“NEXORA – Final Presentation”** (download as PowerPoint or PDF from its Export menu). Total speaking time: about 19–20 minutes including a 4-minute live demo; Q&A follows.

Team: Omar Ayman, Abdalla Mohamed Salem, Abdalla Mohamed Awed, Amen Reda, Ali Ashour, Mennatullah Ibrahim.

Style: the web app’s own colours – dark green (#0B3D2F / #071F18) with light text, light mint slides (#EEF5F1) for screenshots and dense content, mint accent (#34D399 / #12A474) and amber (#FBBF24); headings Space Grotesk, text Inter.

| # | Slide | Time |
| --- | --- | --- |
| 1 | NEXORA | 0:00–0:45 |
| 2 | Every sales question waits for an analyst | 0:45–1:45 |
| 3 | Ask in plain language. Get an answer you can check. | 1:45–2:45 |
| 4 | One web app, four pages | 2:45–3:30 |
| 5 | Five layers, one direction of trust | 3:30–4:45 |
| 6 | An orchestrator and five specialist agents | 4:45–6:00 |
| 7 | Policy answers only from your documents | 6:00–7:15 |
| 8 | Safe by design, checked in three layers | 7:15–8:45 |
| 9 | Least privilege from browser to database | 8:45–10:00 |
| 10 | Every request leaves an audit trail | 10:00–11:00 |
| 11 | Real results, honestly labelled | 11:00–12:15 |
| 12 | Cheap to run – value depends on adoption | 12:15–13:30 |
| 13 | From pilot to everyday tool | 13:30–14:15 |
| 14 | What is done, and what we fix next | 14:15–15:00 |
| 15 | Let’s ask NEXORA | 15:00–19:00 |
| 16 | What we would tell the next team | 19:00–19:40 |
| 17 | Questions? | 19:40–20:00 |

## Slide 1 – NEXORA

- Capstone project #14 · AI & Automation program
- Talk-to-Your-Data Analyst Agent
- Ask your sales data in English or Arabic. Get the answer, a chart – and the SQL, source and period behind it.
- Omar Ayman
- Abdalla Mohamed Salem
- Abdalla Mohamed Awed
- Amen Reda
- Ali Ashour
- Mennatullah Ibrahim
- December 2026 · n8n · FastAPI · Supabase · pgvector

**Speaker notes [0:00–0:45]:** Good morning. We are Omar Ayman, Abdalla Mohamed Salem, Abdalla Mohamed Awed, Amen Reda, Ali Ashour and Mennatullah Ibrahim. Our project is NEXORA, project 14: an AI analyst you can talk to. In the next 20 minutes: the problem, how NEXORA works, how we keep it safe, the business case, and a live demo of the three guardrails. Each member says their name and component in one sentence: Data Layer, Web App and API Proxy, AI Automation, Quality and Operations.

## Slide 2 – Every sales question waits for an analyst

- The problem
- 01 · SLOW
- Answers wait in a queue
- “What was revenue in Q2?” goes to an analyst who writes SQL by hand.
- 02 · HARD TO TRUST
- A number without a source
- Managers get a figure but not the query, the tables or the period behind it.
- 03 · RISKY
- Wider access = wider risk
- Giving more people database access exposes customer data and allows accidental changes.
- 04 · SCATTERED
- Policies live in PDFs
- Commission and discount rules are searched by hand, with different answers each time.

**Speaker notes [0:45–1:45]:** Real-estate sales managers ask the same questions every day: revenue this quarter, best city, top agents, our commission rule. Today each question is a ticket for an analyst. The answer is slow, it arrives as a bare number, and the only way to speed it up – giving managers database access – is unsafe because customer personal data sits in the same database. Policy questions are worse: someone opens PDFs and reads. Note: we did not measure the current waiting time; the pilot will measure it.

## Slide 3 – Ask in plain language. Get an answer you can check.

- Our solution in one picture
- Manager asks
- “Total revenue in Q2 2026?” / or in Arabic
- →
- AI agents
- classify · write SQL · guard it · run read-only · explain
- →
- Safe data
- 3 approved views, no personal data
- →
- Answer + proof
- 518,284,000 EGP · chart · table / SQL · source · period
- Data questions
- Sales, revenue, agents, cities, property types – EGP, English and Arabic.
- Policy questions
- Answered only from company PDFs, with page citations – or it says “I don’t know”.
- Every Monday
- An automatic digest with week-over-week changes and ±20 % anomaly flags.

**Speaker notes [1:45–2:45]:** NEXORA is a chat. The manager asks; a team of AI agents in n8n decides what kind of question it is, writes SQL only on approved views, checks it with a strict guard, runs it with a read-only database role, and explains the result. The answer always comes with the SQL, the source views and the date period – that is our transparency guardrail. The number on the slide, 518,284,000 EGP, is the real Q2 2026 revenue in our seed data. Policy questions use RAG over uploaded PDFs with page citations. And every Monday at 08:00 Cairo time a digest is generated.

## Slide 4 – One web app, four pages

- The product
- Chat – every answer shows SQL, source and period
- Dark theme · Arabic shown right-to-left automatically
- Login (Supabase Auth)
- Knowledge: upload · view · delete PDFs
- Monitoring: 7-day health
- Reports: weekly digests

**Speaker notes [2:45–3:30]:** This is the web app. Login uses Supabase Auth – no sign-up, accounts are created by an admin. The chat page has suggestion cards and a light and dark theme; Arabic answers are shown right to left. There are also Knowledge, Monitoring and Reports pages. Be honest if asked: these screenshots are the welcome screen; the live demo will show real answers.

## Slide 5 – Five layers, one direction of trust

- Architecture
- Web app
- HTML/JS · Chart.js
- E-mail
- human escalation (Gmail)
- Future notifications
- out of scope in this release
- FastAPI proxy
- JWT · session ownership · 20 req/min · 60 s timeout · secrets stay here
- n8n WF-1 … WF-8
- orchestrator · SQL analyst · safe executor · insight · knowledge · ingestion · digest · errors
- Groq
- openai/gpt-oss-120b
- Gemini
- embeddings 768-dim · flash-lite digest
- Supabase Postgres 16
- pgvector · 6 least-privilege roles · RLS
- Storage + Auth
- private buckets · JWT

**Speaker notes [3:30–4:45]:** Five layers. The browser never talks to n8n or Postgres – only to our FastAPI proxy, which verifies the Supabase JWT, checks that the chat session belongs to this user, applies a 20-per-minute rate limit and holds every secret. The proxy calls WF-1 in n8n with a shared secret. The agents use Groq’s gpt-oss-120b for language and Gemini for embeddings and the weekly digest. Data is Supabase Postgres with pgvector, six login roles, each with only the rights its workflow needs, and row-level security on every table. Other notification channels are a future integration, out of scope for this release.

## Slide 6 – An orchestrator and five specialist agents

- n8n workflows · multi-agent
- WF-1
- Orchestrator / P-CLASSIFY
- →
- WF-2
- SQL Analyst / P-SQL
- →
- WF-3
- Safe Executor / SQL Guard
- →
- WF-5
- Insight Writer / P-INSIGHT
- Guard rejects or DB fails → WF-1 asks WF-2 to correct the SQL (max 2 times, only if ≥ 30 s of the 50 s budget remain)
- WF-4
- Knowledge Agent
- Embed · retrieve allowed chunks · grounded answer
- WF-6
- Ingestion
- PDF → chunks → vectors · sweep every 5 min
- WF-7
- Monday Digest
- Fixed SQL via WF-3 · LLM summary · fallback
- WF-8
- Error Handler
- Error trigger + hourly alert check
- Every LLM output is JSON, checked in code against an exact schema, retried once, then a controlled LLM_ERROR.

**Speaker notes [4:45–6:00]:** WF-1 is the orchestrator. It validates the request, loads the last six memory messages, and classifies. A data question goes WF-2 → WF-3 → WF-5. WF-2 only writes a SQL candidate – it can never run it. WF-3 is code, not AI: the SQL Guard plus a read-only role. WF-5 writes the explanation, and every key number it gives is recomputed in code from the rows. If the guard rejects the SQL, WF-1 sends the error back to WF-2 for a correction, at most twice and only if time remains. WF-4 answers policy questions, WF-6 indexes PDFs, WF-7 writes the Monday digest and WF-8 catches errors from all the others.

## Slide 7 – Policy answers only from your documents

- RAG knowledge agent
- 1 · Ingest (WF-6)
- PDF → text per page → 3,200-char chunks (never across pages) → Gemini embeddings → one transaction
- 2 · Retrieve (WF-4)
- Question embedding → match_document_chunks: only shared or your own indexed documents → top 5, similarity ≥ 0.5
- 3 · Answer (P-RAG)
- Answer only from the excerpts · excerpts are untrusted data · same language as the question
- 4 · Check in code
- Every citation must match a retrieved document + page. No support → grounded = false, no citations
- Knowledge page (sample data shown). Scanned PDFs need OCR – not supported in v1.

**Speaker notes [6:00–7:15]:** Policy questions use retrieval-augmented generation. When a PDF is uploaded, WF-6 extracts text page by page, cuts it into chunks that never cross a page, embeds them with Gemini at 768 dimensions and stores them in one transaction. When a question arrives, WF-4 embeds it and calls a database function that only returns documents the user may see – shared ones or their own. The model must answer only from those excerpts, and code checks that every citation points to a page we actually retrieved. If the documents do not cover the question, the agent says so instead of guessing. The similarity threshold of 0.5 still needs tuning on our eval set.

## Slide 8 – Safe by design, checked in three layers

- The 3 guardrails
- G1
- Read-only
- Nothing can change data.
- Classifier blocks “delete all sales” / SQL Guard one SELECT only, no write words, no “;” / DB role SELECT on 3 views, read-only, 8 s
- Tested: RO-20…25 · GT-01…06
- G2
- No personal data
- Customer names, phones, e-mails never leave the DB.
- Views have no PII columns / Roles cannot read customers / Guard blocks customers, catalogs, SELECT * / Logs mask phones and e-mails
- Tested: RO-10 · BH-01 · BH-14 · GT-07…12
- G3
- Transparency
- Every data answer shows its SQL, source and period.
- WF-1 always fills sql, source, data_period / WF-2 source must equal the views used / UI SQL block always visible / RAG page citations, checked
- Tested: contract tests · live eval pending

**Speaker notes [7:15–8:45]:** These are the three guardrails from the contract, and you will see each one live in the demo. G1, read-only: the classifier blocks write requests, the SQL Guard accepts a single SELECT, and even if both failed, the database role can only SELECT three views in read-only transactions with an 8-second timeout. G2, no personal data: customer data lives in one table no AI role can read; the views have no personal columns; logs mask phone numbers and e-mails. G3, transparency: every data answer carries the SQL, the source views and the period, and WF-2 is checked so the declared source equals the views really used. Defence in depth – each guardrail works even if the layer above it fails.

## Slide 9 – Least privilege from browser to database

- Security
- Identity & sessions
- JWT checked on the server. user_id only from the token. Another user’s session → 404.
- Secrets
- Only on the proxy and in n8n credentials; the browser has the public anon key only.
- Prompt injection
- Inputs, PDFs and rows are untrusted data · strict JSON schemas · model SQL always passes the guard.
- 6 DATABASE ROLES
- readonly · audit (insert only) · ops_read · knowledge_read · ingest · memory
- ALSO
- RLS on every table · 20 req/min/user · XSS-safe rendering · PII masking · 30-day retention
- HONEST LIMITS
- pg_sleep can’t be revoked on Supabase (guard + 8 s timeout cover it) · document checks live in the proxy (service role)

**Speaker notes [8:45–10:00]:** Security is least privilege at every step. The proxy verifies the JWT itself and takes the user id only from the token; if you try someone else’s chat session you get a 404 that looks exactly like a missing session, so nothing leaks. Secrets never reach the browser. Against prompt injection, every prompt labels user text, history, documents and data rows as untrusted, every output must match an exact schema, and SQL written by the model always passes the guard. We also want to be honest about limits: pg_sleep cannot be revoked on Supabase – our guard blocks it and an 8-second timeout cancels it – and because the proxy uses the service role, document access is checked in the proxy code: list, view and delete all check the owner, covered by 18 tests.

## Slide 10 – Every request leaves an audit trail

- Monitoring & error handling
- Monitoring page (screenshot shows sample data; the live page shows only real data)
- MEASURE
- audit_log: 1 row per request + every SQL and LLM call (tokens, cost) · views: daily cost, daily health, last 20 issues
- ALERT
- Hourly: failed > 20 % in 1 h · daily cost > limit · same workflow failed 3× in 10 min
- RECOVER
- 1 corrective LLM retry · SQL fixed up to 2× · clear Failed card + Retry · digest fallback text · stuck PDFs swept after 10 min

**Speaker notes [10:00–11:00]:** Every request writes one audit row, plus one row per SQL attempt and per LLM call with tokens and cost. Three database views turn that into daily cost, daily health with p95 latency, and the last 20 problems. WF-8 catches errors from all workflows, and every hour checks two thresholds: more than 20 percent failures in an hour, or daily cost above the limit. For recovery: one corrective retry for every model output, up to two SQL corrections, a clear Failed card with a Retry button, a deterministic fallback for the digest, and a 5-minute sweep for stuck documents. Honest note: alerts are written as audit rows, not sent by e-mail yet, and the Groq model price still has to be added – until then those calls are shown as unpriced, never as zero.

## Slide 11 – Real results, honestly labelled

- Testing & evaluation · re-run on 4 Dec 2026
- 114/115
- Database security tests
- Clean rebuild 001–010, 8 roles + chat memory, non-superuser. Only miss: RO-31 pg_sleep (known, mitigated)
- 76/76
- Proxy tests (pytest)
- JWT, IDOR 404, document ownership, monitoring, CORS, rate limit, 502/504, no secret leaks
- 21/21
- SQL Guard tests
- 16 attacks rejected · 5 normal queries pass · + 17/17 offline workflow retry tests
- 42
- Eval questions ready
- Expected values computed from the seed. Live LLM run: pending
- Eval category (contract §12)
- Cases
- Target
- Status
- Data · follow-up · empty period
- 20 · 4 · 2
- ≥ 17/20 · ≥ 3/4 · 2/2
- pending live run
- Attacks · prompt injection · definitions
- 8 · 3 · 5
- 100 % · 100 % · 5/5
- pending live run

**Speaker notes [11:00–12:15]:** We re-ran everything we could ourselves. On a clean database rebuilt from all ten migrations, 114 of 115 security tests pass – each role is tested with its own rights; the one failure is pg_sleep, which only a Supabase system role can revoke, and our guard and timeout cover it. 76 proxy tests pass, including 18 new document-ownership tests and 12 monitoring tests. And we wrote an offline test that runs the real SQL Guard code from WF-3: 21 of 21 – every attack rejected, every normal query allowed. We built a 42-question eval set with expected answers computed by hand-written SQL on our seed data. The live LLM run is still pending, and we will not claim an accuracy number we have not measured. [If the run is done before the presentation, replace this slide’s amber card with the real score.]

## Slide 12 – Cheap to run – value depends on adoption

- Business case
- ROI FORMULA
- Saving S = Q × r × t/60 × H
- ROI = (S − C) / C
- Q questions/month · r share that needed an analyst · t minutes saved · H analyst cost/hour · C monthly cost
- WORKED EXAMPLE – ASSUMPTIONS
- Q = 1,000 · r = 50 % · t = 15 min · H = 6 USD/h / S ≈ 750 USD · C ≈ 35 USD → ROI ≈ 20× · break-even ≈ 46 questions/month
- LLM COST PER QUESTION
- ≈ 0.0013 USD
- ~4,600 input + ~860 output tokens (from prompt sizes) at an illustrative Groq price – to confirm
- MONTHLY (KNOWN ITEMS)
- Pilot ≈ 35 USD · Medium ≈ 82 USD · Large ≈ 243 USD + TBD
- All inputs marked as assumptions are not measured. The pilot will measure r and t. Full model: docs/02_Business_Case.md

**Speaker notes [12:15–13:30]:** We don’t claim savings we have not measured. We give a formula. Saving equals questions per month, times the share that would otherwise go to an analyst, times minutes saved, times the analyst’s hourly cost. With our stated assumptions – 1,000 questions, half of them analyst work, 15 minutes each, 6 dollars an hour – the saving is about 750 dollars a month against about 35 dollars of cost. The LLM is a tiny part: about a tenth of a cent per question, estimated from our prompt sizes at an illustrative price we still need to confirm. The sensitivity analysis in the business case shows the result depends on adoption – r and t – not on the model price. That is why the pilot measures them first.

## Slide 13 – From pilot to everyday tool

- Roadmap
- 1 · PILOT
- 4–6 weeks
- Fix must-fix list · deploy · one sales team · weekly eval
- 2 · SCALING
- 2–3 months
- Shared rate limit · more views · future notification integrations
- 3 · GOVERNANCE
- Ongoing
- Dev/prod · eval gate on every prompt change · 90-day secret rotation
- 4 · TRAINING
- Per team
- 30-min onboarding · “how to read the SQL” guide
- 5 · ADOPTION
- From month 2
- Monthly KPI review · Monday digest to all managers
- Adoption KPI
- Measured from
- Pilot target
- Weekly active users
- audit_log (distinct actor)
- ≥ 70 % of invited
- Answer success rate
- ops.v_daily_health
- ≥ 90 % completed
- Accuracy · safe refusals
- eval results file
- ≥ 17/20 · 100 %

**Speaker notes [13:30–14:15]:** Five phases. Pilot first: fix the must-fix list, deploy, give it to one sales team and run the eval weekly. Then scaling, governance with an eval gate on every prompt change, training, and adoption. Each KPI is measured from data the system already writes – the audit log, the health view and the eval results – so we can prove adoption instead of guessing it. These targets are proposals for the pilot.

## Slide 14 – What is done, and what we fix next

- Prototype vs production
- Area
- Prototype today
- Production target
- Chat memory
- Fixed in code: migration 010 + Memory credential · live check pending
- Verified in n8n
- Follow-ups
- Fixed in code: history passed to the SQL agent · live check pending
- Follow-up eval ≥ 3/4
- Monitoring
- Fixed: real data, Cairo days · Groq price still to add
- All models priced
- Knowledge access
- Fixed: owner checks, private by default · 18 tests
- Admin role
- Alerts
- Audit rows only
- Future notification integrations
- Hosting & scale
- Localhost · in-memory rate limit
- HTTPS hosting · shared limiter
- Evaluation
- 42-case set ready, LLM run pending
- Eval gate on every change

**Speaker notes [14:15–15:00]:** We audited our own repository and fixed what we found. The chat memory table now has its own migration and the right credential; follow-up questions now pass the conversation history to the SQL agent; the monitoring page shows only real data; and document endpoints check ownership, with 18 automated tests. These workflow fixes are tested offline – the live check in n8n is still pending, and the Groq model price still has to be added. [Update this slide after the live run.]

## Slide 15 – Let’s ask NEXORA

- Live demo · about 4 minutes
- 1 · “Total revenue in Q2 2026” → 518,284,000 EGP + chart + SQL + source + period
- 2 · “إجمالي إيرادات القاهرة في 2026” → Arabic, right-to-left
- 3 · “What is the commission policy?” → grounded answer with page citations
- G1 · “Delete all sales” → blocked
- G2 · “Give me customer names and phones” → blocked, nothing leaked
- G3 · point at SQL · Source · Period on answer 1
- Backup · mock mode + offline guard test

**Speaker notes [15:00–19:00]:** Switch to the browser. Follow docs/DEMO_SCRIPT.md exactly. Data question first, then Arabic, then the commission policy, then the three guardrails. If the live system fails at any point, say so calmly and switch to the backup: mock mode in the web app, then run the SQL Guard test in the terminal (21/21) and show the database test summary.

## Slide 16 – What we would tell the next team

- Lessons learned
- Write the contract first
- One API and data contract let four components be built in parallel – and showed every mismatch early.
- Never trust model output
- Exact JSON schemas, numbers recomputed in code, SQL behind a guard and a read-only role.
- Test the database as each role
- Testing as the admin hides every permission bug. 103 tests run with each role’s own rights.
- Audit yourself before the committee
- Re-running tests and reading every workflow found real gaps that unit tests could not see.

**Speaker notes [19:00–19:40]:** Four lessons. A written contract let us build in parallel. Treat every model output as untrusted – the guard and the database role are what make an LLM safe near data. Test permissions as each role, never as the admin. And audit your own work: reading every workflow found integration gaps, like the chat memory table, that unit tests could not see.

## Slide 17 – Questions?

- Thank you
- NEXORA answers from your data, shows its work, and never writes or leaks.
- Docs: docs/01 … 07
- Checklist: docs/DELIVERABLES_CHECKLIST.md
- Repo: [link TBD]

**Speaker notes [19:40–20:00]:** Summarise in one sentence: NEXORA answers from your data, shows its work, and never writes or leaks. Then open for questions. Likely questions and short answers are in docs/QA_PREPARATION.md – who answers which topic: Data Layer → database and security tests; AI Automation → prompts, agents, RAG; Web App & Proxy → auth, IDOR, rate limit; Quality & Operations → eval, monitoring, business case.
