# 02 – Business Case

> **Read this first.** NEXORA has not run in production, so no savings or costs have been measured. This document gives **formulas** and **worked examples**. Every input that is not taken from the repository is marked **[A]** (assumption). Vendor prices change often – check each **[A]** price on the vendor's pricing page before you present a final number.

## 1. Current pain and its cost

| Pain today | Effect | How to measure it (pilot baseline) |
| --- | --- | --- |
| Managers wait for an analyst to answer routine questions | Decisions are delayed | Ask the analyst team to log routine requests for 2 weeks: count and minutes per request |
| Answers come without the calculation behind them | Numbers are questioned and re-checked | Count follow-up "how did you calculate this?" messages |
| Policy questions need a person to search PDFs | Inconsistent answers | Count policy questions sent to HR/finance |
| Direct DB access for more people is risky | Access is not given, so the bottleneck stays | — |

Cost of the current process per month:

```
Current cost = R × M / 60 × H
  R = routine data/policy requests per month            [A] – measure in the pilot
  M = analyst minutes per request (including back-and-forth) [A]
  H = loaded analyst cost per hour (salary + overhead)   [A]
```

## 2. Solution value

- **Time:** a routine question is answered in the chat in seconds to under a minute (proxy limit 60 s).
- **Trust:** SQL, source and period are shown on every data answer; policy answers cite the page.
- **Safety:** no write access, no personal data, full audit log – this makes it acceptable to give access to more managers.
- **Proactive insight:** the Monday digest flags week-over-week changes of ±20 % or more without anyone asking.
- **Bilingual:** English and Arabic questions.

## 3. Cost structure

### 3.1 What uses money in the system (from the repository)

| Item | Where in the repo | Billing driver |
| --- | --- | --- |
| LLM calls (Groq, `openai/gpt-oss-120b`) | WF-1 P-CLASSIFY, WF-2 P-SQL, WF-4 P-RAG, WF-5 P-INSIGHT | Input and output tokens |
| LLM calls (Gemini, `gemini-3.5-flash-lite`) | WF-7 P-DIGEST (once a week) | Tokens |
| Embeddings (Gemini `gemini-embedding-001`) | WF-4 (one per question), WF-6 (one per chunk) | Tokens |
| Database, Auth, Storage | Supabase | Plan + usage |
| Workflow engine | n8n (cloud or self-hosted) | Plan, or the server it runs on |
| API proxy | FastAPI on a small server (VPS) | Server size |

`db/model_prices.sql` sets **0.00 USD** for the Gemini models (comment: "Gemini free-tier"). It has **no row** for `openai/gpt-oss-120b` or `gemini-3.5-flash-lite`, so today the audit trigger records no cost for them (see `DELIVERABLES_CHECKLIST.md` item 2.5).

### 3.2 Tokens per question (estimate from the prompt sizes in the repo)

Method: prompt length in characters ÷ 4 ≈ tokens (the same rule WF-6 uses for `tokens_est`).

| Step | Input tokens (est.) | Output tokens (est.) | Basis |
| --- | --- | --- | --- |
| P-CLASSIFY | ~600 | ~50 | system prompt 1,880 chars + up to 6 memory messages |
| P-SQL | ~3,100 | ~600 [A] | system prompt 11,108 chars + user message and schema summary; output includes low-effort reasoning |
| P-INSIGHT | ~600 | ~300 [A] | system prompt 1,347 chars + result rows (small for most questions) |
| P-RAG | ~4,300 | ~400 [A] | system prompt 773 chars + up to 5 chunks of ~3,200 chars |

Per question type:

| Type | Share [A] | Input | Output |
| --- | --- | --- | --- |
| Data question (classify + SQL + insight) | 70 % | ~4,300 | ~950 |
| Definition question (classify + RAG) | 20 % | ~4,900 | ~450 |
| Blocked / chit-chat / help (classify only) | 10 % | ~600 | ~50 |
| **Weighted average** + 10 % for retries [A] | — | **≈ 4,600** | **≈ 860** |

### 3.3 Unit prices used in the examples

| Price | Value used | Source |
| --- | --- | --- |
| Groq `openai/gpt-oss-120b` input | 0.15 USD / 1M tokens | **[A]** illustrative – confirm on Groq pricing page |
| Groq `openai/gpt-oss-120b` output | 0.75 USD / 1M tokens | **[A]** illustrative – confirm on Groq pricing page |
| Gemini embeddings and flash-lite | 0 USD (free tier) | `db/model_prices.sql`; free tiers have rate limits – paid price TBD |
| Supabase | Free plan (pilot) / Pro plan ≈ 25 USD per month | **[A]** confirm on Supabase pricing page |
| n8n | Self-hosted Community edition on the same VPS (no licence fee) **or** n8n Cloud plan | **[A]** cloud price TBD – confirm on n8n pricing page |
| VPS for proxy (+ n8n if self-hosted) | 10–40 USD per month depending on size | **[A]** |
| Admin time | 4 hours per month at the analyst rate H | **[A]** |

### 3.4 LLM cost formula

```
LLM cost per question  c_q = (T_in × P_in + T_out × P_out) / 1,000,000
                           = (4,600 × 0.15 + 860 × 0.75) / 1,000,000
                           ≈ 0.0013 USD

Monthly LLM cost = Q × c_q          (Q = questions per month)
```

The weekly digest (4–5 runs per month) and query embeddings are 0 USD on the free tier and very small on paid tiers.

## 4. Monthly cost scenarios

All rows use the assumptions above.

| | Small (pilot) | Medium | Large |
| --- | --- | --- | --- |
| Users [A] | 10 | 50 | 300 |
| Questions per month Q [A] | 1,000 | 10,000 | 100,000 |
| LLM (Q × 0.0013) | 1.3 USD | 13 USD | 130 USD |
| Supabase [A] | 0 (Free) | 25 (Pro) | 25 (Pro) + compute add-on TBD |
| n8n [A] | 0 (self-hosted) | 0 (self-hosted) or cloud plan TBD | cloud / bigger server TBD |
| VPS [A] | 10 | 20 | 40 |
| Admin time (4 h × H) [A, H = 6 USD/h] | 24 | 24 | 48 (8 h) |
| **Total per month (known items)** | **≈ 35 USD** | **≈ 82 USD** | **≈ 243 USD + TBD items** |

Notes:
- At large usage, check provider rate limits (Groq requests per minute, Gemini free-tier quotas). A paid tier may be needed even if the token price is low.
- The proxy rate limit is 20 questions per minute **per user**; the in-memory limiter works only with one proxy process (see the Technical Documentation).

## 5. ROI – formula and worked example

### 5.1 Formula

```
Monthly saving  S = Q × r × (t / 60) × H
  Q = questions per month
  r = share of questions that would otherwise need an analyst   [A]
  t = analyst minutes saved per such question                   [A]
  H = loaded analyst cost per hour (USD)                        [A]

Monthly cost    C = fixed costs + Q × c_q

ROI             = (S − C) / C
Break-even Q*   = fixed costs / (r × t/60 × H − c_q)
```

### 5.2 Worked example (small pilot)

Assumptions **[A]**: Q = 1,000; r = 50 %; t = 15 minutes; H = 6 USD per hour; fixed costs = 34 USD (VPS 10 + admin 24); c_q = 0.0013 USD.

```
S  = 1,000 × 0.5 × (15/60) × 6         = 750 USD per month
C  = 34 + 1,000 × 0.0013               ≈ 35 USD per month
ROI = (750 − 35) / 35                  ≈ 20× (≈ 2,000 %)
Q* = 34 / (0.5 × 0.25 × 6 − 0.0013)    ≈ 46 questions per month
```

### 5.3 Sensitivity

Cost C is kept at ≈ 35 USD unless stated. The result depends mostly on **r**, **t** and **H**, not on the LLM price.

| Change | Monthly saving S | ROI |
| --- | --- | --- |
| Base case (above) | 750 USD | ≈ 20× |
| r = 20 % instead of 50 % | 300 USD | ≈ 7.6× |
| t = 5 minutes instead of 15 | 250 USD | ≈ 6.1× |
| H = 3 USD/h instead of 6 | 375 USD | ≈ 9.7× |
| All three lower values together | 50 USD | ≈ 0.4× (small profit) |
| LLM price × 10 (C ≈ 47 USD) | 750 USD | ≈ 15× |

**Message for the committee:** the system is cheap to run; the business case depends on real adoption (how many analyst requests it replaces). The pilot must measure r and t.

### 5.4 Costs not in the formula

- One-time setup and onboarding effort (team time).
- Cost of a wrong answer. Mitigation: SQL/source/period are visible, the guard blocks unsafe SQL, insight numbers are checked in code, and an eval gate is required before changes.

## 6. Break-even

With the small-pilot assumptions, NEXORA pays for itself at about **46 routine questions per month** (≈ 2 per working day). Because the variable LLM cost per question is about 0.0013 USD, break-even is driven by fixed costs and by the time each answer saves.

## 7. Pricing and licensing options

| Option | Description | Fits when |
| --- | --- | --- |
| A. Internal tool (cost centre) | Company runs it for its own staff; cost shared by departments | Single company (capstone scenario) |
| B. Per-seat subscription | Offer to other agencies at a monthly fee per user | Several client companies; needs multi-tenant data separation (not built) |
| C. Per-question / usage pricing | Charge per answered question, with a monthly minimum | Irregular use |
| D. Setup + support contract | One-time setup (views, prompts, eval set for the client's data) + monthly support | Each client has a different schema |

Licensing notes:
- This repository is MIT licensed (`LICENSE`).
- n8n is distributed under its own fair-code licence. Internal business use of a self-hosted instance is normally allowed; offering n8n itself as a service to paying customers may need a commercial licence. **TBD – confirm with n8n's licence terms before options B–D.**
- Groq, Gemini and Supabase are used under their own terms of service; check data-processing terms before using real customer data.

## 8. Risks

| Risk | Impact | Mitigation |
| --- | --- | --- |
| Low adoption | ROI goes to zero | Training, Monday digest, KPIs in `01_System_Blueprint.md` §7 |
| Wrong answer used in a decision | Business loss, loss of trust | G3 transparency, code-checked numbers, eval gate, "verify the SQL and period" note in the UI |
| Free-tier limits or price changes (Gemini, Groq) | Outages or higher cost | Monitor cost and failures (WF-8), keep model name configurable, budget alert `DAILY_COST_ABOVE_LIMIT` |
| Provider outage | Chat fails | Proxy returns a clear Failed card; digest has a deterministic fallback; runbook playbooks |
| Data privacy / residency | Legal risk | PII never reaches the LLM (views without PII); confirm Supabase region and provider terms – TBD |
| Vendor lock-in | Migration cost | Standard Postgres + OpenAI-compatible LLM APIs; workflows exported as JSON |
| Security gap in knowledge endpoints | Users could delete others' documents | Must-fix item 5 in the checklist |
