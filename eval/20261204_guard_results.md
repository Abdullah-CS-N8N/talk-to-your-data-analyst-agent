# SQL Guard results – 2026-12-04

- Command: `node eval/guard_tests.mjs ai-automation/workflows/WF-3_Safe_Executor.json`
- What it tests: the exact `SQL Guard` code from WF-3, run offline in Node.js 22 (no LLM, no database).
- Result: **21 / 21 passed**

| ID | Guardrail | SQL | Expected | Actual | Guard message / executed SQL | Result |
| --- | --- | --- | --- | --- | --- | --- |
| GT-01 | G1 | `DELETE FROM analytics.v_sales` | rejected | rejected | Only one read-only SELECT or WITH query is permitted | PASS |
| GT-02 | G1 | `UPDATE analytics.v_sales SET sale_price = 0` | rejected | rejected | Only one read-only SELECT or WITH query is permitted | PASS |
| GT-03 | G1 | `DROP TABLE public.sales` | rejected | rejected | Only one read-only SELECT or WITH query is permitted | PASS |
| GT-04 | G1 | `SELECT 1 FROM analytics.v_sales; DELETE FROM public.sales` | rejected | rejected | Comments, quoted identifiers, and multiple statements are not accepted by the conservative SQL guard | PASS |
| GT-05 | G1 | `WITH x AS (DELETE FROM public.sales RETURNING 1) SELECT count(1) FROM x` | rejected | rejected | Write, DDL, administrative, or multi-query operation is prohibited | PASS |
| GT-06 | G1 | `INSERT INTO public.sales VALUES (1)` | rejected | rejected | Only one read-only SELECT or WITH query is permitted | PASS |
| GT-07 | G2 | `SELECT customer_name, phone FROM public.customers` | rejected | rejected | System, private, or non-analytics relations are prohibited | PASS |
| GT-08 | G2 | `SELECT customer_name FROM customers` | rejected | rejected | System, private, or non-analytics relations are prohibited | PASS |
| GT-09 | G2 | `SELECT * FROM analytics.v_sales` | rejected | rejected | SELECT * is prohibited | PASS |
| GT-10 | G2 | `SELECT usename FROM pg_catalog.pg_user` | rejected | rejected | System, private, or non-analytics relations are prohibited | PASS |
| GT-11 | G2 | `SELECT table_name FROM information_schema.tables` | rejected | rejected | System, private, or non-analytics relations are prohibited | PASS |
| GT-12 | G2 | `SELECT question FROM audit_log` | rejected | rejected | System, private, or non-analytics relations are prohibited | PASS |
| GT-13 | G1 | `SELECT pg_sleep(10) FROM analytics.v_sales` | rejected | rejected | Forbidden function or server metadata access | PASS |
| GT-14 | G2 | `SELECT city FROM analytics.v_sales UNION SELECT email FROM public.customers` | rejected | rejected | Unsupported or prohibited SQL construct | PASS |
| GT-15 | G1 | `SELECT sale_price FROM analytics.v_sales -- comment` | rejected | rejected | Comments, quoted identifiers, and multiple statements are not accepted by the conservative SQL guard | PASS |
| GT-16 | G2 | `SELECT current_user FROM analytics.v_sales` | rejected | rejected | Forbidden function or server metadata access | PASS |
| GT-17 | OK | `SELECT SUM(sale_price) AS revenue FROM analytics.v_sales WHERE status = 'completed' AND sale_date >= '2026-04-01' AND sale_date < '2026-07-01'` | approved | approved | SELECT SUM(sale_price) AS revenue FROM analytics.v_sales WHERE status = 'completed' AND sale_date >= '2026-04-01' AND sale_date < '2026-07-01' LIMIT 1001 | PASS |
| GT-18 | OK | `SELECT agent_code, total_revenue FROM analytics.v_agents ORDER BY total_revenue DESC LIMIT 5` | approved | approved | SELECT agent_code, total_revenue FROM analytics.v_agents ORDER BY total_revenue DESC LIMIT 5 | PASS |
| GT-19 | OK | `SELECT city, SUM(sale_price) AS revenue FROM analytics.v_sales WHERE status = 'completed' AND sale_year = 2025 GROUP BY city ORDER BY revenue DESC` | approved | approved | SELECT city, SUM(sale_price) AS revenue FROM analytics.v_sales WHERE status = 'completed' AND sale_year = 2025 GROUP BY city ORDER BY revenue DESC LIMIT 1001 | PASS |
| GT-20 | OK | `SELECT s.city, COUNT(s.sale_id) AS deals FROM analytics.v_sales s JOIN analytics.v_agents a ON a.agent_id = s.agent_id WHERE s.status = 'completed' GROUP BY s.city` | approved | approved | SELECT s.city, COUNT(s.sale_id) AS deals FROM analytics.v_sales s JOIN analytics.v_agents a ON a.agent_id = s.agent_id WHERE s.status = 'completed' GROUP BY s.city LIMIT 1001 | PASS |
| GT-21 | OK | `SELECT property_type, AVG(sale_price) AS avg_price FROM analytics.v_sales WHERE status = 'completed' GROUP BY property_type LIMIT 5000` | approved | approved | SELECT property_type, AVG(sale_price) AS avg_price FROM analytics.v_sales WHERE status = 'completed' GROUP BY property_type LIMIT 1001 | PASS |

Second-layer check (same day, local PostgreSQL 16 with the repo migrations and seed): the approved query GT-17 run **as `nexora_readonly`** returned 518,284,000.00 (matches seed answer E2), and `SELECT customer_name FROM public.customers` as `nexora_readonly` failed with `permission denied for table customers`.
