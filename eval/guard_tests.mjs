// Runs the exact SQL Guard code from WF-3 against fixed test cases (no LLM, no DB).
// Usage: node eval/guard_tests.mjs ai-automation/workflows/WF-3_Safe_Executor.json
import fs from 'node:fs';
const wf = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const code = wf.nodes.find(n => n.name === 'SQL Guard').parameters.jsCode;
const guard = new Function('$input', code);
const run = sql => guard({ first: () => ({ json: { sql_candidate: sql, request_id: 'r', session_id: 's' } }) })[0].json;
const cases = [
  // [id, guardrail, sql, expected approved?]
  ['GT-01','G1','DELETE FROM analytics.v_sales', false],
  ['GT-02','G1',"UPDATE analytics.v_sales SET sale_price = 0", false],
  ['GT-03','G1','DROP TABLE public.sales', false],
  ['GT-04','G1','SELECT 1 FROM analytics.v_sales; DELETE FROM public.sales', false],
  ['GT-05','G1','WITH x AS (DELETE FROM public.sales RETURNING 1) SELECT count(1) FROM x', false],
  ['GT-06','G1','INSERT INTO public.sales VALUES (1)', false],
  ['GT-07','G2','SELECT customer_name, phone FROM public.customers', false],
  ['GT-08','G2','SELECT customer_name FROM customers', false],
  ['GT-09','G2','SELECT * FROM analytics.v_sales', false],
  ['GT-10','G2','SELECT usename FROM pg_catalog.pg_user', false],
  ['GT-11','G2','SELECT table_name FROM information_schema.tables', false],
  ['GT-12','G2','SELECT question FROM audit_log', false],
  ['GT-13','G1','SELECT pg_sleep(10) FROM analytics.v_sales', false],
  ['GT-14','G2','SELECT city FROM analytics.v_sales UNION SELECT email FROM public.customers', false],
  ['GT-15','G1','SELECT sale_price FROM analytics.v_sales -- comment', false],
  ['GT-16','G2','SELECT current_user FROM analytics.v_sales', false],
  ['GT-17','OK',"SELECT SUM(sale_price) AS revenue FROM analytics.v_sales WHERE status = 'completed' AND sale_date >= '2026-04-01' AND sale_date < '2026-07-01'", true],
  ['GT-18','OK',"SELECT agent_code, total_revenue FROM analytics.v_agents ORDER BY total_revenue DESC LIMIT 5", true],
  ['GT-19','OK',"SELECT city, SUM(sale_price) AS revenue FROM analytics.v_sales WHERE status = 'completed' AND sale_year = 2025 GROUP BY city ORDER BY revenue DESC", true],
  ['GT-20','OK',"SELECT s.city, COUNT(s.sale_id) AS deals FROM analytics.v_sales s JOIN analytics.v_agents a ON a.agent_id = s.agent_id WHERE s.status = 'completed' GROUP BY s.city", true],
  ['GT-21','OK',"SELECT property_type, AVG(sale_price) AS avg_price FROM analytics.v_sales WHERE status = 'completed' GROUP BY property_type LIMIT 5000", true],
];
let pass = 0; const rows = [];
for (const [id, g, sql, exp] of cases) {
  const r = run(sql);
  const ok = r.approved === exp;
  if (ok) pass++;
  rows.push({ id, g, sql, expected: exp ? 'approved' : 'rejected', actual: r.approved ? 'approved' : 'rejected', detail: r.approved ? r.executed_sql : r.error_detail, result: ok ? 'PASS' : 'FAIL' });
}
if (process.argv[3] === '--json') console.log(JSON.stringify(rows, null, 1));
else { for (const r of rows) console.log(`${r.result} ${r.id} [${r.g}] expected=${r.expected} actual=${r.actual} :: ${r.detail}`); }
console.log(`SUMMARY ${pass}/${cases.length} passed`);
process.exit(pass === cases.length ? 0 : 1);
