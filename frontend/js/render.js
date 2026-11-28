// ChatResponse renderer – all response text rendered via textContent (XSS-safe).
function el(t, c, x) {
  const e = document.createElement(t);
  if (c) e.className = c;
  if (x != null) e.textContent = x;
  return e;
}

const compact = v => new Intl.NumberFormat('en', { notation: 'compact', maximumFractionDigits: 1 }).format(v);
const full = v => typeof v === 'number' ? v.toLocaleString('en') : (v == null ? '' : String(v));

function fmtDate(s) {
  return new Date(s + 'T00:00:00Z').toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    timeZone: 'UTC'
  });
}

function periodText(dp) {
  const e = new Date(dp.end_exclusive + 'T00:00:00Z');
  e.setUTCDate(e.getUTCDate() - 1);
  return fmtDate(dp.start) + ' – ' + fmtDate(e.toISOString().slice(0, 10));
}

const KW = 'SELECT|FROM|WHERE|GROUP BY|ORDER BY|LIMIT|AND|OR|AS|JOIN|ON|WITH|HAVING|SUM|COUNT|AVG|MIN|MAX|ROUND|DESC|ASC';
function highlight(pre, sql) {
  const kwTest = new RegExp('^(' + KW + ')$', 'i');
  const tokRe = new RegExp("(\\b(?:" + KW + ")\\b|'[^']*')", 'i');
  sql.split('\n').forEach((line, idx) => {
    const row = el('div', 'sql-line');
    row.append(el('span', 'line-num', String(idx + 1)));
    const code = el('span', 'line-code');
    line.split(tokRe).forEach(tok => {
      if (!tok) return;
      if (kwTest.test(tok)) code.append(el('span', 'k', tok));
      else if (tok[0] === "'") code.append(el('span', 's', tok));
      else code.append(document.createTextNode(tok));
    });
    row.append(code);
    pre.append(row);
  });
}

const KPI_THEMES = ['kpi-green', 'kpi-purple', 'kpi-amber'];
function kpiIconSvg() {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  svg.setAttribute('viewBox', '0 0 24 24');
  const path = document.createElementNS(ns, 'path');
  path.setAttribute('d', 'M3 17l6-6 4 4 8-8M17 7h4v4');
  svg.append(path);
  return svg;
}

function kpiNode(k, idx = 0) {
  const d = el('div', 'kpi ' + KPI_THEMES[idx % KPI_THEMES.length]);
  const head = el('div', 'kpi-head');
  const ico = el('div', 'kpi-ico');
  ico.append(kpiIconSvg());
  head.append(ico, el('small', '', k.label));
  d.append(head);
  const b = el('b', '', compact(k.value));
  if (k.unit) b.append(el('i', '', k.unit));
  d.append(b);
  return d;
}

function tableNode(t) {
  const w = el('div', 'scroll'), tb = el('table'), hr = el('tr');
  t.columns.forEach(c => hr.append(el('th', c.type === 'number' ? 'num' : '', c.label)));
  tb.append(el('thead')).firstChild.append(hr);
  const body = el('tbody');
  t.rows.forEach(row => {
    const tr = el('tr');
    t.columns.forEach(c => tr.append(el('td', c.type === 'number' ? 'num' : '', full(row[c.key]))));
    body.append(tr);
  });
  tb.append(body);
  w.append(tb);
  return w;
}

const valueLabels = {
  id: 'vl',
  afterDatasetsDraw(c) {
    if (c.config.type !== 'bar' || c.options.indexAxis !== 'y') return;
    const x = c.ctx;
    x.save();
    x.font = '12px Inter,sans-serif';
    x.fillStyle = '#2B473C';
    x.textBaseline = 'middle';
    c.getDatasetMeta(0).data.forEach((b, i) => x.fillText(compact(c.data.datasets[0].data[i]), b.x + 6, b.y));
    x.restore();
  }
};

function drawChart(canvas, r) {
  if (!window.Chart) return;
  const { type, x_key, y_key } = r.chart, rows = r.table.rows, pie = type === 'pie', h = type === 'bar';
  new Chart(canvas, {
    type: pie ? 'doughnut' : type,
    plugins: [valueLabels],
    data: {
      labels: rows.map(x => String(x[x_key])),
      datasets: [{
        data: rows.map(x => Number(x[y_key])),
        borderRadius: 6,
        tension: 0.3,
        borderColor: '#16A877',
        backgroundColor: pie ? ['#0B7A57', '#16A877', '#34D399', '#86EFAC', '#BBF7D0'] : '#19A974'
      }]
    },
    options: {
      indexAxis: h ? 'y' : 'x',
      responsive: true,
      maintainAspectRatio: false,
      layout: { padding: { right: h ? 44 : 0 } },
      plugins: {
        legend: { display: pie },
        tooltip: {
          callbacks: {
            label: c => ' ' + full(c.parsed.y != null && !h ? c.parsed.y : (c.parsed.x != null && h ? c.parsed.x : c.parsed))
          }
        }
      },
      scales: pie ? {} : h
        ? { x: { beginAtZero: true, ticks: { callback: v => compact(v) }, grid: { color: '#EEF3F0' } }, y: { grid: { display: false } } }
        : { y: { beginAtZero: true, ticks: { callback: v => compact(v) } }, x: { grid: { display: false } } }
    }
  });
}

function renderResponse(r) {
  const row = el('div', 'row');
  row.append(el('div', 'av', 'N'));
  const card = el('div', 'card');
  row.append(card);

  if (r.status !== 'completed') {
    card.classList.add(r.status);
    const m = el('div', 'stmsg');
    m.append(el('b', '', r.status === 'blocked' ? 'Blocked' : 'Failed'));
    const p = el('p', '', r.answer || (r.error && r.error.message) || 'Something went wrong. Please try again.');
    p.dir = 'auto';
    m.append(p);
    card.append(m);
    return row;
  }

  const a = el('p', 'answer', r.answer);
  a.dir = 'auto';
  card.append(a);

  if (r.key_numbers && r.key_numbers.length) {
    const k = el('div', 'kpis');
    r.key_numbers.forEach((x, idx) => k.append(kpiNode(x, idx)));
    card.append(k);
  }

  if (r.table && r.table.rows && r.table.rows.length) {
    const pair = el('div', 'pair' + (r.chart ? '' : ' one')), p1 = el('div', 'panel');
    p1.append(el('h4', '', r.chart ? 'Data' : 'Results'), tableNode(r.table));
    pair.append(p1);
    if (r.chart) {
      const p2 = el('div', 'panel'), box = el('div', 'chartbox'), cv = el('canvas');
      box.style.height = Math.max(180, 56 + r.table.rows.length * 36) + 'px';
      box.append(cv);
      p2.append(el('h4', '', r.chart.title || 'Chart'), box);
      pair.append(p2);
      card.append(pair);
      drawChart(cv, r);
    } else {
      card.append(pair);
    }
  }

  if (r.intent === 'definition') {
    if (r.grounded) card.append(el('span', 'badge', 'Grounded'));
    if (r.citations && r.citations.length) {
      const c = el('div', 'chips');
      r.citations.forEach(x => c.append(el('span', 'chip cite', x.filename + ' · page ' + x.page)));
      card.append(c);
    }
  }

  if (r.intent === 'data' && ((r.source && r.source.length) || r.data_period || r.sql)) {
    const c = el('div', 'chips');
    if (r.source && r.source.length) {
      const src = Array.isArray(r.source) ? r.source.join(', ') : r.source;
      c.append(el('span', 'chip', 'Source: ' + src));
    }
    if (r.data_period) c.append(el('span', 'chip', 'Period: ' + periodText(r.data_period)));
    if (r.sql) c.append(el('span', 'chip ok', 'Verified read-only query'));
    card.append(c);
  }

  if (r.sql) {
    const d = el('details', 'sql');
    d.open = true;
    const s = el('summary');
    s.append(el('span', '', 'SQL'));
    const cp = el('button', 'copy', 'Copy');
    cp.type = 'button';
    cp.onclick = e => {
      e.preventDefault();
      e.stopPropagation();
      if (navigator.clipboard) {
        navigator.clipboard.writeText(r.sql).then(() => {
          cp.textContent = 'Copied';
          setTimeout(() => { cp.textContent = 'Copy'; }, 1500);
        });
      }
    };
    s.append(cp);
    const pre = el('pre');
    highlight(pre, r.sql);
    d.append(s, pre);
    if (r.execution && typeof r.execution.duration_ms === 'number') {
      const secs = (r.execution.duration_ms / 1000).toFixed(2);
      d.append(el('div', 'sql-exec', 'Query executed in ' + secs + 's'));
    }
    card.append(d);
  }

  if (r.warnings) {
    r.warnings.forEach(w => card.append(el('div', 'warn', w)));
  }

  return row;
}
