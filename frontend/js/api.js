// FastAPI proxy API client and mock mode for chat.
const uuid = () => crypto.randomUUID ? crypto.randomUUID() :
  'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, c => {
    const r = Math.random() * 16 | 0;
    return (c === 'x' ? r : (r & 3 | 8)).toString(16);
  });

const hasAr = s => /[\u0600-\u06FF]/.test(s);

function baseResp(p) {
  return {
    version_contract: '1.3',
    status: 'completed',
    request_id: p.request_id,
    session_id: p.session_id,
    intent: 'data',
    answer: '',
    key_numbers: [],
    table: { columns: [], rows: [] },
    chart: null,
    sql: null,
    data_period: null,
    source: [],
    citations: [],
    grounded: null,
    warnings: [],
    error: null,
    execution: null
  };
}

function failedResp(p, code, message) {
  const r = baseResp(p);
  r.status = 'failed';
  r.error = { code, message };
  return r;
}

async function sendChat(p) {
  if (CONFIG.USE_MOCK) return mockChat(p);

  const token = typeof getToken === 'function' ? await getToken() : null;
  if (!token) {
    location.href = 'login.html';
    return null;
  }

  let res;
  try {
    res = await fetch(CONFIG.API_BASE_URL + '/api/analyst/chat', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': 'Bearer ' + token
      },
      body: JSON.stringify(p)
    });
  } catch (e) {
    return failedResp(p, 'UPSTREAM_ERROR', 'Could not reach the server. Check the connection and try again.');
  }

  if (res.status === 401) {
    location.href = 'login.html';
    return null;
  }

  let body = null;
  try {
    body = await res.json();
  } catch (e) {}

  if (body && body.status) return body; // full ChatResponse (200 / 502 / 504)

  const er = body && body.error
    ? body.error
    : { code: 'UPSTREAM_ERROR', message: 'Unexpected response from the server.' };
  return failedResp(p, er.code, er.message); // 400 / 404 / 429 -> { error }
}

function mockChat(p) {
  return new Promise(ok => setTimeout(() => ok(mockBuild(p)), 1300));
}

function mockBuild(p) {
  const q = p.question, ar = hasAr(q), r = baseResp(p);
  if (/delete|drop|update|احذف|امسح/i.test(q)) {
    r.status = 'blocked';
    r.intent = 'unsafe';
    r.answer = 'This request was blocked: write operations are not allowed.';
    r.error = { code: 'UNSAFE_REQUEST', message: r.answer };
    return r;
  }
  if (/fail|error|فشل/i.test(q)) {
    return failedResp(p, 'LLM_ERROR', 'Something went wrong while preparing the answer. Please try again.');
  }
  if (/xss/i.test(q)) {
    const payload = '<img src=x onerror=alert(1)>';
    r.answer = 'XSS test: ' + payload;
    r.table = {
      columns: [{ key: 'note', label: 'Note', type: 'string' }],
      rows: [{ note: payload }]
    };
    r.warnings = ['Warning: ' + payload];
    return r;
  }
  if (/commission|definition|define|عمولة/i.test(q)) {
    r.intent = 'definition';
    r.grounded = true;
    r.answer = 'MOCK: Commission is calculated on the completed sale price and paid when the deal is completed.';
    r.citations = [{ document_id: uuid(), filename: 'commission_policy.pdf', page: 3 }];
    return r;
  }
  const sql = "SELECT city, SUM(sale_price) AS revenue, COUNT(*) AS deals\nFROM analytics.v_sales\nWHERE status = 'completed'\n  AND sale_date >= '2026-04-01' AND sale_date < '2026-07-01'\nGROUP BY city\nORDER BY revenue DESC\nLIMIT 1000";
  Object.assign(r, {
    answer: ar
      ? 'تجريبي: إيراد المبيعات المكتملة في الربع الثاني 2026 كان 18.4 مليون جنيه.'
      : 'MOCK: Total completed sales revenue in Q2 2026 was 18.4M EGP.',
    key_numbers: [
      { label: 'Revenue', value: 18400000, unit: 'EGP' },
      { label: 'Deals', value: 42 },
      { label: 'Avg deal value', value: 438095, unit: 'EGP' }
    ],
    table: {
      columns: [
        { key: 'city', label: 'City', type: 'string' },
        { key: 'revenue', label: 'Revenue', type: 'number' },
        { key: 'deals', label: 'Deals', type: 'number' }
      ],
      rows: [
        { city: 'Cairo', revenue: 9200000, deals: 21 },
        { city: 'Giza', revenue: 4600000, deals: 10 },
        { city: 'New Cairo', revenue: 2900000, deals: 7 },
        { city: 'Alexandria', revenue: 1700000, deals: 4 }
      ]
    },
    chart: { type: 'bar', title: 'Revenue by city', x_key: 'city', y_key: 'revenue' },
    sql,
    data_period: { start: '2026-04-01', end_exclusive: '2026-07-01' },
    source: ['analytics.v_sales'],
    warnings: ['Result truncated to 1000 rows'],
    execution: { duration_ms: 1200, row_count: 4, truncated: false }
  });
  return r;
}
