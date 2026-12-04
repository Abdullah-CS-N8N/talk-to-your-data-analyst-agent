// Offline structural tests for the corrective-retry paths of WF-1 (P-CLASSIFY), WF-4 (P-RAG) and WF-5 (P-INSIGHT),
// the WF-1 memory fallback, and the WF-1 -> WF-2 chat_history mapping.
//
// It runs the REAL Code-node source and the REAL HTTP-node jsonBody expressions taken from the workflow JSON files,
// with a tiny stand-in for n8n's $(), $json, $input and $node. LLM replies are fixed strings: no network, no n8n.
// It does not replace a live run in n8n (see docs/07_Testing_and_Evaluation.md).
//
// Usage: node eval/workflow_retry_tests.mjs ai-automation/workflows
import fs from 'node:fs';
import path from 'node:path';

const dir = process.argv[2] || 'ai-automation/workflows';
const wf = f => JSON.parse(fs.readFileSync(path.join(dir, f), 'utf8'));
const node = (d, name) => {
  const n = d.nodes.find(x => x.name === name);
  if (!n) throw new Error(`node not found: ${name}`);
  return n;
};

// ---- minimal n8n runtime -------------------------------------------------
function ctx(store, input) {
  const acc = name => {
    if (!(name in store)) throw new Error(`$('${name}') has no data`);
    const items = [].concat(store[name]).map(j => ({ json: j }));
    return { first: () => items[0], last: () => items[items.length - 1], all: () => items, item: items[0] };
  };
  const inp = [].concat(input ?? []).map(j => ({ json: j }));
  return {
    $: acc,
    $input: { first: () => inp[0], all: () => inp, item: inp[0] },
    $json: inp[0]?.json ?? {},
    $node: new Proxy({}, { get: (_, k) => ({ json: store[k] && [].concat(store[k])[0] }) }),
    $execution: { id: 'test' },
  };
}
function runCode(src, store, input) {
  const c = ctx(store, input);
  const fn = new Function('$', '$input', '$json', '$node', '$execution', `return (async () => { ${src} })();`);
  return fn(c.$, c.$input, c.$json, c.$node, c.$execution);
}
function evalExpr(expr, store, input) {
  const body = String(expr).replace(/^=\{\{/, '').replace(/\}\}\s*$/, '');
  const c = ctx(store, input);
  return new Function('$', '$input', '$json', '$node', '$execution', `return (${body});`)(
    c.$, c.$input, c.$json, c.$node, c.$execution);
}
const llm = content => ({ choices: [{ message: { content } }], model: 'openai/gpt-oss-120b', usage: { prompt_tokens: 10, completion_tokens: 5 } });
const asBody = v => (typeof v === 'string' ? JSON.parse(v) : v);

let pass = 0, fail = 0;
const results = [];
async function test(id, name, fn) {
  try { await fn(); pass++; results.push(`PASS ${id} ${name}`); }
  catch (e) { fail++; results.push(`FAIL ${id} ${name} :: ${e.message}`); }
}
const assert = (c, m) => { if (!c) throw new Error(m); };

// ---- WF-1 ----------------------------------------------------------------
const w1 = wf('WF-1_Main_Orchestrator.json');
const req = { request_id: '11111111-1111-4111-8111-111111111111', session_id: '22222222-2222-4222-8222-222222222222',
  question: 'ونفس الكلام للإسكندرية؟', locale: 'ar', timezone: 'Africa/Cairo', channel: 'web', actor: 'u', user_id: null, deadline_at: Date.now() + 50000 };
const memRows = [
  { role: 'assistant', content: 'Revenue in Cairo in 2026 was 311,849,000 EGP.', sql_used: "SELECT SUM(sale_price) FROM analytics.v_sales WHERE city = 'Cairo'" },
  { role: 'user', content: 'Total revenue in Cairo in 2026', sql_used: null },
];
const store1 = { 'Validate Secret + InternalChatRequest': req };

await test('W1-01', 'Load Chat Memory uses the Nexora Memory credential (same as Save)', () => {
  assert(node(w1, 'Load Chat Memory').credentials.postgres.name === 'Nexora Memory', 'Load credential');
  assert(node(w1, 'Save Chat Memory').credentials.postgres.name === 'Nexora Memory', 'Save credential');
});
await test('W1-02', 'Load Chat Memory error output continues to P-CLASSIFY Prompt', () => {
  const out = w1.connections['Load Chat Memory'].main;
  assert(out[0]?.[0]?.node === 'P-CLASSIFY Prompt' && out[1]?.[0]?.node === 'P-CLASSIFY Prompt', JSON.stringify(out));
});
await test('W1-03', 'Memory failure -> classifier still runs with empty history ("None")', async () => {
  const r = (await runCode(node(w1, 'P-CLASSIFY Prompt').parameters.jsCode, store1, [{ error: 'relation "public.chat_memory" does not exist' }]))[0].json;
  assert(r.chat_history === 'None' && r.system_prompt && r.user_prompt.includes(req.question), 'fallback item');
});
const prompt1 = (await runCode(node(w1, 'P-CLASSIFY Prompt').parameters.jsCode, store1, memRows))[0].json;
store1['P-CLASSIFY Prompt'] = prompt1;
await test('W1-04', 'Loaded memory reaches the classifier prompt (oldest first)', () => {
  assert(prompt1.chat_history.startsWith('user: Total revenue in Cairo'), prompt1.chat_history);
});
const good1 = llm('{"intent":"data","wants_human":false,"clarification_question":null}');
const bad1 = llm('Sure! The intent is data.');
await test('W1-05', 'Scenario 1: valid first reply -> no retry, Validate Classifier accepts', async () => {
  const chk = (await runCode(node(w1, 'Check First Classifier').parameters.jsCode, store1, [good1]))[0].json;
  assert(chk.classifier_valid === true, 'should be valid -> true branch (no retry)');
  const v = (await runCode(node(w1, 'Validate Classifier').parameters.jsCode, store1, [chk]))[0].json;
  assert(v.intent === 'data', 'intent');
});
await test('W1-06', 'Scenario 2: invalid first reply -> retry gets the ORIGINAL prompts + previous output; valid retry accepted', async () => {
  const chk = (await runCode(node(w1, 'Check First Classifier').parameters.jsCode, store1, [bad1]))[0].json;
  assert(chk.classifier_valid === false, 'should go to retry');
  assert(chk.system_prompt === undefined, 'precondition: check item has no prompt fields');
  const body = asBody(evalExpr(node(w1, 'Retry P-CLASSIFY Once').parameters.jsonBody, store1, [chk]));
  assert(body.messages[0].content === prompt1.system_prompt, 'system prompt');
  assert(body.messages[1].content === prompt1.user_prompt, 'user prompt');
  assert(body.messages[2].content.includes('Sure! The intent is data.'), 'previous output');
  assert(body.model === 'openai/gpt-oss-120b' && body.response_format.type === 'json_object' && body.temperature === 0, 'model/format');
  const v = (await runCode(node(w1, 'Validate Classifier').parameters.jsCode, store1, [good1]))[0].json;
  assert(v.intent === 'data', 'retry accepted');
});
await test('W1-07', 'Scenario 3: invalid retry -> Validate Classifier throws (error output -> Build Classifier Failure)', async () => {
  let threw = false;
  try { await runCode(node(w1, 'Validate Classifier').parameters.jsCode, store1, [bad1]); } catch { threw = true; }
  assert(threw, 'must not accept malformed output');
  assert(w1.connections['Validate Classifier'].main[1][0].node === 'Build Classifier Failure', 'error lane');
  assert(w1.connections['Retry P-CLASSIFY Once'].main[1][0].node === 'Build Classifier Failure', 'HTTP error lane');
});
await test('W1-08', 'WF-2 call forwards chat_history (first call and SQL-correction call)', async () => {
  const vals = node(w1, 'WF-2 SQL Analyst').parameters.workflowInputs.value;
  const validated = { ...prompt1, intent: 'data', wants_human: false };
  const first = evalExpr(vals.chat_history, { 'Validate Classifier': validated }, [validated]);
  assert(first === prompt1.chat_history && first.includes('Cairo'), 'first call');
  const gate = { chat_history: prompt1.chat_history, should_retry: true };
  assert(evalExpr(vals.chat_history, { 'Validate Classifier': validated }, [gate]) === prompt1.chat_history, 'retry call');
  for (const k of ['question', 'timezone', 'schema_summary', 'previous_error', 'retry_attempt', 'deadline_at'])
    assert(k in vals, `kept input ${k}`);
});

// ---- WF-2 receives the history -------------------------------------------
const w2 = wf('WF-2_SQL_Analyst.json');
await test('W2-01', 'WF-2 puts the forwarded history into the P-SQL user message', async () => {
  const input = { question: req.question, timezone: 'Africa/Cairo', schema_summary: 'analytics.v_sales(...)', chat_history: prompt1.chat_history, retry_attempt: 0 };
  const r = (await runCode(node(w2, 'Validate Input + Build Prompt').parameters.jsCode, { 'WF-2 Trigger': input }, [input]))[0].json;
  assert(r.user_prompt.includes('Total revenue in Cairo in 2026'), 'history in prompt');
});

// ---- WF-4 ----------------------------------------------------------------
const w4 = wf('WF-4_Knowledge_Agent.json');
const docId = '33333333-3333-4333-8333-333333333333';
const ctx4 = { question: 'What is the commission policy?', user_id: null, top_k: 5, has_context: true, min_similarity: 0.5,
  chunks: [{ document_id: docId, filename: 'commission_policy.pdf', page_number: 2, chunk_index: 0, content: 'Agents earn 2.5% commission.', similarity: 0.8 }],
  context: `[SOURCE 1] document_id=${docId}; filename=commission_policy.pdf; page=2; similarity=0.8\nAgents earn 2.5% commission.` };
const prep4 = (await runCode(node(w4, 'Prepare P-RAG Prompt').parameters.jsCode, {}, [ctx4]))[0].json;
const store4 = { 'Prepare P-RAG Prompt': prep4 };
const good4 = llm(JSON.stringify({ answer: 'Agents earn 2.5% commission.', grounded: true, citations: [{ document_id: docId, filename: 'commission_policy.pdf', page: 2 }], abstain_reason: null }));
const bad4 = llm(JSON.stringify({ answer: 'Agents earn 2.5%.', grounded: true, citations: [{ document_id: docId, filename: 'other.pdf', page: 9 }], abstain_reason: null }));
await test('W4-01', 'Retry P-RAG Once uses the same Groq Bearer credential as Generate P-RAG Answer', () => {
  const g = node(w4, 'Generate P-RAG Answer'), r = node(w4, 'Retry P-RAG Once');
  assert(r.parameters.authentication === g.parameters.authentication && r.parameters.genericAuthType === g.parameters.genericAuthType, 'auth type');
  assert(!('nodeCredentialType' in r.parameters), 'no predefined header auth');
  assert(JSON.stringify(r.credentials) === JSON.stringify(g.credentials), 'same credential reference');
  assert(r.parameters.options.timeout === g.parameters.options.timeout, 'timeout kept');
});
await test('W4-02', 'Scenario 1: valid grounded reply -> no retry, accepted with citation', async () => {
  const chk = (await runCode(node(w4, 'Check First P-RAG JSON').parameters.jsCode, store4, [good4]))[0].json;
  assert(chk.json_parse_valid === true, 'valid');
  const v = (await runCode(node(w4, 'Validate P-RAG Output').parameters.jsCode, store4, [chk]))[0].json;
  assert(v.grounded === true && v.citations.length === 1, 'accepted');
});
await test('W4-03', 'Scenario 2: invented citation -> retry gets the ORIGINAL prompts + previous output; valid retry accepted', async () => {
  const chk = (await runCode(node(w4, 'Check First P-RAG JSON').parameters.jsCode, store4, [bad4]))[0].json;
  assert(chk.json_parse_valid === false, 'goes to retry');
  const body = asBody(evalExpr(node(w4, 'Retry P-RAG Once').parameters.jsonBody, store4, [chk]));
  assert(body.messages[0].content === prep4.system_prompt && body.messages[1].content === prep4.user_prompt, 'original prompts');
  assert(body.messages[2].content.includes('other.pdf'), 'previous output');
  assert(body.model === 'openai/gpt-oss-120b' && body.response_format.type === 'json_object' && body.max_completion_tokens === 1024, 'model/format');
  const v = (await runCode(node(w4, 'Validate P-RAG Output').parameters.jsCode, store4, [good4]))[0].json;
  assert(v.grounded === true, 'retry accepted');
});
await test('W4-04', 'Scenario 3: invalid retry -> controlled failure, no invented citation', async () => {
  const v = (await runCode(node(w4, 'Validate P-RAG Output').parameters.jsCode, store4, [bad4]))[0].json;
  assert(v.status === 'failed' && v.error.code === 'LLM_ERROR' && v.citations.length === 0 && v.grounded === false, JSON.stringify(v));
});

// ---- WF-5 ----------------------------------------------------------------
const w5 = wf('WF-5_Insight_Writer.json');
const trig5 = { question: 'Revenue in Q2 2026', columns: [{ key: 'revenue', label: 'revenue', type: 'number' }], rows: [{ revenue: 518284000 }],
  period: { start: '2026-04-01', end_exclusive: '2026-07-01' } };
const prep5 = (await runCode(node(w5, 'Build P-INSIGHT Prompt').parameters.jsCode, { 'WF-5 Trigger': trig5 }, [trig5]))[0].json;
const store5 = { 'WF-5 Trigger': trig5, 'Build P-INSIGHT Prompt': prep5 };
const good5 = llm(JSON.stringify({ answer: 'Revenue in Q2 2026 was 518,284,000 EGP.', key_numbers: [{ label: 'revenue', value: 518284000, unit: 'EGP' }], chart: null, caveats: [] }));
const bad5 = llm(JSON.stringify({ answer: 'Revenue was about 600 million EGP.', key_numbers: [{ label: 'revenue', value: 600000000, unit: 'EGP' }], chart: null, caveats: [] }));
await test('W5-01', 'Scenario 1: correct numbers -> no retry, accepted', async () => {
  const chk = (await runCode(node(w5, 'Check First P-INSIGHT').parameters.jsCode, store5, [good5]))[0].json;
  assert(chk.insight_valid === true, JSON.stringify(chk.insight_errors));
  const v = (await runCode(node(w5, 'Validate P-INSIGHT').parameters.jsCode, store5, [chk]))[0].json;
  assert(v.status !== 'failed' && v.key_numbers[0].value === 518284000, JSON.stringify(v));
});
await test('W5-02', 'Scenario 2: invented number -> retry gets the ORIGINAL prompts + errors + previous output; valid retry accepted', async () => {
  const chk = (await runCode(node(w5, 'Check First P-INSIGHT').parameters.jsCode, store5, [bad5]))[0].json;
  assert(chk.insight_valid === false, 'goes to retry');
  const body = asBody(evalExpr(node(w5, 'Retry P-INSIGHT Once').parameters.jsonBody, store5, [chk]));
  assert(body.messages[0].content === prep5.system_prompt && body.messages[1].content === prep5.user_prompt, 'original prompts');
  assert(body.messages[2].content.includes('key_numbers') && body.messages[2].content.includes('600000000'), 'errors + previous output');
  assert(body.model === 'openai/gpt-oss-120b' && body.response_format.type === 'json_object', 'model/format');
  const v = (await runCode(node(w5, 'Validate P-INSIGHT').parameters.jsCode, store5, [good5]))[0].json;
  assert(v.status !== 'failed', 'retry accepted');
});
await test('W5-03', 'Scenario 3: invented number on retry -> LLM_ERROR, number not shown', async () => {
  const v = (await runCode(node(w5, 'Validate P-INSIGHT').parameters.jsCode, store5, [bad5]))[0].json;
  assert(v.status === 'failed' && v.error.code === 'LLM_ERROR' && v.key_numbers.length === 0, JSON.stringify(v));
});

// ---- structure: every connection points to an existing node ----------------
await test('ALL-01', 'All 8 workflows: every connection targets an existing node', () => {
  for (const f of fs.readdirSync(dir).filter(x => x.endsWith('.json'))) {
    const d = wf(f); const names = new Set(d.nodes.map(n => n.name));
    for (const [src, c] of Object.entries(d.connections)) {
      assert(names.has(src), `${f}: unknown source ${src}`);
      for (const outs of Object.values(c)) for (const o of outs) for (const t of (o || [])) assert(names.has(t.node), `${f}: ${src} -> unknown ${t.node}`);
    }
  }
});

results.forEach(r => console.log(r));
console.log(`SUMMARY ${pass}/${pass + fail} passed`);
process.exit(fail ? 1 : 0);
