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
    timeZone: 'UTC',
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

const KPI_THEMES = ['kpi-green', 'kpi-purple', 'kpi-amber', 'kpi-teal'];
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
  const w = el('div', 'scroll');
  const tb = el('table', 'table');
  const hr = el('tr');
  t.columns.forEach(c => hr.append(el('th', c.type === 'number' ? 'num' : '', c.label)));
  const thead = el('thead');
  thead.append(hr);
  tb.append(thead);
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

function tableToCsv(t) {
  const esc = v => {
    let s = v == null ? '' : String(v);
    if (/^[=+\-@]/.test(s)) s = "'" + s;
    return '"' + s.replace(/"/g, '""') + '"';
  };
  const header = t.columns.map(c => esc(c.label)).join(',');
  const rows = t.rows.map(r => t.columns.map(c => esc(r[c.key])).join(','));
  return [header, ...rows].join('\n');
}

const valueLabels = {
  id: 'vl',
  afterDatasetsDraw(c) {
    if (c.config.type !== 'bar' || c.options.indexAxis !== 'y') return;
    const x = c.ctx;
    x.save();
    x.font = '12px Inter,sans-serif';
    x.fillStyle = '#556D63';
    x.textBaseline = 'middle';
    c.getDatasetMeta(0).data.forEach((b, i) => x.fillText(compact(c.data.datasets[0].data[i]), b.x + 6, b.y));
    x.restore();
  },
};

function drawChart(canvas, r) {
  if (!window.Chart) return;
  const { type, x_key, y_key } = r.chart;
  const rows = r.table.rows;
  const labels = rows.map(x => String(x[x_key]));
  const values = rows.map(x => Number(x[y_key]));

  if (window.NexoraCharts) {
    if (type === 'pie') return window.NexoraCharts.createDoughnutChart(canvas, labels, values, full);
    if (type === 'bar') return window.NexoraCharts.createHorizontalBarChart(canvas, labels, values, [valueLabels], compact, full);
    return window.NexoraCharts.createLineChart(canvas, labels, values, y_key);
  }
}

function renderResponse(r, onRetry) {
  const row = el('div', 'row');
  row.append(el('div', 'av', 'N'));
  const card = el('div', 'card');
  if (r.status === 'completed' && r.intent === 'data') {
    const rHead = el('div', 'report-head');
    const rLeft = el('div', 'report-title-wrap');
    rLeft.append(
      el('div', 'report-title', 'NEXORA — Business Intelligence Report'),
      el('div', 'report-sub', 'Generated from verified SQL results')
    );
    rHead.append(rLeft, el('span', 'report-status', 'Completed'));
    card.append(rHead);
  }
  row.append(card);

  if (r.status !== 'completed') {
    card.classList.add(r.status);
    const strip = el('div', 'card-strip ' + r.status);
    strip.append(el('span', '', r.status === 'blocked' ? 'Blocked Request' : 'Request Failed'));
    if (r.status === 'failed' && typeof onRetry === 'function') {
      const retryBtn = el('button', 'btn btn-sm', 'Retry');
      retryBtn.type = 'button';
      retryBtn.onclick = onRetry;
      strip.append(retryBtn);
    }
    card.append(strip);
    const p = el('p', '', r.answer || (r.error && r.error.message) || 'Something went wrong. Please try again.');
    p.dir = 'auto';
    card.append(p);
    return row;
  }

function formatAnswerMarkdown(text) {
  if (!text) return '';
  let safe = String(text)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;');
  safe = safe.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
  safe = safe.replace(/^\s*-\s+(.+)$/gm, '<div class="ans-bullet">&bull; $1</div>');
  safe = safe.replace(/\n{2,}/g, '<br><br>').replace(/\n/g, '<br>');
  return safe;
}

  const a = el('p', 'answer');
  a.innerHTML = formatAnswerMarkdown(r.answer);
  a.dir = 'auto';
  card.append(a);

  if (r.key_numbers && r.key_numbers.length) {
    const k = el('div', 'kpis');
    r.key_numbers.forEach((x, idx) => k.append(kpiNode(x, idx)));
    card.append(k);
  }

  let chartCanvas = null;
  if (r.table && r.table.rows && r.table.rows.length) {
    const hasChart = Boolean(r.chart);
    let activeTab = hasChart ? 'chart' : 'table';

    if (hasChart) {
      const seg = el('div', 'seg');
      const btnChart = el('button', 'on', 'Chart');
      const btnTable = el('button', '', 'Table');
      btnChart.type = 'button';
      btnTable.type = 'button';
      seg.append(btnChart, btnTable);
      card.append(seg);

      const chartWrap = el('div', 'chartbox');
      chartWrap.style.height = Math.max(200, 56 + r.table.rows.length * 38) + 'px';
      chartCanvas = el('canvas');
      chartWrap.append(chartCanvas);
      const tableWrap = tableNode(r.table);
      tableWrap.style.display = 'none';

      btnChart.onclick = () => {
        activeTab = 'chart';
        btnChart.classList.add('on');
        btnTable.classList.remove('on');
        chartWrap.style.display = 'block';
        tableWrap.style.display = 'none';
      };
      btnTable.onclick = () => {
        activeTab = 'table';
        btnTable.classList.add('on');
        btnChart.classList.remove('on');
        tableWrap.style.display = 'block';
        chartWrap.style.display = 'none';
      };

      card.append(chartWrap, tableWrap);
      drawChart(chartCanvas, r);
    } else {
      card.append(tableNode(r.table));
    }
  }

  if (r.intent === 'definition') {
    if (r.grounded) card.append(el('span', 'pill-solid', 'Grounded'));
    if (r.citations && r.citations.length) {
      const meta = el('div', 'meta-row');
      r.citations.forEach((x, i) => {
        if (i > 0) meta.append(el('span', 'meta-sep'));
        meta.append(el('span', 'meta-item', x.filename + ' · p.' + x.page));
      });
      card.append(meta);
    }
  }

  if (r.intent === 'data' && ((r.source && r.source.length) || r.data_period || r.sql)) {
    const meta = el('div', 'meta-row');
    if (r.source && r.source.length) {
      const src = Array.isArray(r.source) ? r.source.join(', ') : r.source;
      meta.append(el('span', 'meta-item', 'Source: ' + src));
    }
    if (r.data_period) {
      if (meta.children.length) meta.append(el('span', 'meta-sep'));
      meta.append(el('span', 'meta-item', 'Period: ' + periodText(r.data_period)));
    }
    if (r.sql) {
      if (meta.children.length) meta.append(el('span', 'meta-sep'));
      meta.append(el('span', 'pill-solid', 'Verified read-only'));
    }
    card.append(meta);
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
      if (window.NexoraUI) window.NexoraUI.copyText(r.sql, 'Copied SQL');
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

  const actions = el('div', 'actions-row');
  const cpAns = el('button', 'btn btn-sm', 'Copy answer');
  cpAns.type = 'button';
  cpAns.onclick = () => window.NexoraUI && window.NexoraUI.copyText(r.answer || '', 'Copied answer');
  actions.append(cpAns);

  if (r.table && r.table.rows && r.table.rows.length) {
    const cpCsv = el('button', 'btn btn-sm', 'Copy CSV');
    cpCsv.type = 'button';
    cpCsv.onclick = () => window.NexoraUI && window.NexoraUI.copyText(tableToCsv(r.table), 'Copied CSV');
    actions.append(cpCsv);
  }
  if (chartCanvas) {
    const dlPng = el('button', 'btn btn-sm', 'Download PNG');
    dlPng.type = 'button';
    dlPng.onclick = () => window.NexoraUI && window.NexoraUI.downloadBlob(chartCanvas.toDataURL('image/png'), 'nexora-chart.png');
    actions.append(dlPng);
  }
  if (r.sql) {
    const cpSql = el('button', 'btn btn-sm', 'Copy SQL');
    cpSql.type = 'button';
    cpSql.onclick = () => window.NexoraUI && window.NexoraUI.copyText(r.sql, 'Copied SQL');
    actions.append(cpSql);
  }
  card.append(actions);

  const printBtn = el('button', 'btn-print', 'Export PDF');
  printBtn.type = 'button';
  printBtn.onclick = () => {
    document.querySelectorAll('.print-only-card').forEach(n => n.classList.remove('print-only-card'));
    card.classList.add('print-only-card');
    document.body.classList.add('printing-single-card');
    window.print();
    setTimeout(() => {
      card.classList.remove('print-only-card');
      document.body.classList.remove('printing-single-card');
    }, 300);
  };
  card.append(printBtn);

  if (r.status === 'completed') {
    const dqText = r.intent === 'definition'
      ? (r.grounded ? 'Data Quality: Grounded' : 'Data Quality: Unverified')
      : (r.execution && r.execution.truncated ? 'Data Quality: Truncated (1000 rows)' : 'Data Quality: Verified SQL');
    card.append(el('span', 'dq-badge', dqText));
  }

  if (r.status === 'completed' && typeof onRetry === 'function') {
    const followups = r.intent === 'definition'
      ? ['Summarize key policy rules', 'Are there any exceptions?']
      : ['Break this down by city', 'Compare with previous quarter'];
    const fqWrap = el('div', 'followup-wrap');
    followups.forEach(fq => {
      const chip = el('button', 'followup-chip', fq);
      chip.type = 'button';
      chip.onclick = () => {
        const inp = document.getElementById('q');
        if (inp) { inp.value = fq; inp.dispatchEvent(new Event('input')); }
        const btn = document.getElementById('send');
        if (btn) btn.click();
      };
      fqWrap.append(chip);
    });
    card.append(fqWrap);
  }

  return row;
}
