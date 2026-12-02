// Weekly reports page logic (accordion list, lazy-loaded sandboxed iframe, download, print).
requireAuth().then(ok => { if (ok) initUserSidebar(); });
NexoraUI.initThemeToggle(document.getElementById('theme-toggle'));

const containerEl = document.getElementById('report-accordion');
const emptyEl = document.getElementById('report-empty');
const refreshBtn = document.getElementById('refresh-btn');

const MOCK_REPORT_HTML = [
  '<!DOCTYPE html><html><head><meta charset="utf-8">',
  '<style>body{font-family:Inter,sans-serif;margin:28px;color:#0F2A22;background:#F5FAF7}h1{color:#0B7A57;margin-bottom:4px}.card{background:#fff;border:1px solid #DCE9E2;border-radius:14px;padding:18px;margin-top:16px}</style>',
  '</head><body><h1>NEXORA Weekly Digest</h1><p>Sample mock report (2026-11-27_digest.html)</p>',
  '<div class="card"><strong>Total Revenue:</strong> 18.4M EGP across 42 completed deals.</div></body></html>'
].join('');

async function fetchReportList() {
  if (CONFIG.USE_MOCK) {
    return [{ filename: '2026-11-27_digest.html', date: '2026-11-27' }];
  }
  const token = await getToken();
  if (!token) { location.href = 'login.html'; return []; }
  try {
    const res = await fetch(CONFIG.API_BASE_URL + '/api/reports', {
      headers: { 'Authorization': 'Bearer ' + token }
    });
    if (res.status === 401) { location.href = 'login.html'; return []; }
    if (!res.ok) { NexoraUI.toast('Failed to load reports'); return []; }
    const data = await res.json();
    return data.reports || [];
  } catch (e) {
    NexoraUI.toast('Could not reach proxy server');
    return [];
  }
}

async function fetchReportHtml(filename) {
  if (CONFIG.USE_MOCK) return MOCK_REPORT_HTML;
  const token = await getToken();
  if (!token) { location.href = 'login.html'; return ''; }
  try {
    const res = await fetch(CONFIG.API_BASE_URL + '/api/reports/' + encodeURIComponent(filename), {
      headers: { 'Authorization': 'Bearer ' + token }
    });
    if (res.status === 401) { location.href = 'login.html'; return ''; }
    if (!res.ok) { NexoraUI.toast('Failed to load report'); return ''; }
    return await res.text();
  } catch (e) {
    NexoraUI.toast('Could not reach proxy server');
    return '';
  }
}

function printHtml(html) {
  const blobUrl = URL.createObjectURL(new Blob([html], { type: 'text/html' }));
  const w = window.open(blobUrl, '_blank');
  if (!w) {
    NexoraUI.toast('Allow pop-ups to print');
    return;
  }
  w.onload = () => {
    w.focus();
    w.print();
    setTimeout(() => URL.revokeObjectURL(blobUrl), 60000);
  };
}

function applyReportTheme(html) {
  const isDark = document.documentElement.getAttribute('data-theme') === 'dark';
  if (!isDark) return html;
  const darkCss = '<style>html,body,div,section,article,aside,header,footer,main,table,th,td,ul,ol,pre,blockquote,summary,details{background:#10211B !important;background-image:none !important;color:#E8F3EE !important;border-color:#1F3A31 !important;} .card,.kpi,th{background:#142B23 !important;} h1,h2,h3,h4,p,span,strong,small,li,a{color:#E8F3EE !important;}</style>';
  return html.includes('</head>') ? html.replace('</head>', darkCss + '</head>') : darkCss + html;
}

function createReportItem(rep) {
  const details = document.createElement('details');
  details.className = 'card';
  details.style.padding = '0';
  details.style.overflow = 'hidden';

  const summary = document.createElement('summary');
  summary.style.cssText = 'padding:16px 20px;cursor:pointer;display:flex;align-items:center;justify-content:space-between;font-weight:600;list-style:none;color:var(--text)';

  const left = document.createElement('div');
  left.style.cssText = 'display:flex;align-items:center;gap:10px';
  const title = document.createElement('span');
  title.textContent = rep.date + ' Weekly Digest';
  const fileChip = document.createElement('span');
  fileChip.className = 'chip mono';
  fileChip.textContent = rep.filename;
  left.append(title, fileChip);

  const arrow = document.createElement('span');
  arrow.textContent = '▾';
  arrow.style.cssText = 'font-size:16px;color:var(--muted)';
  summary.append(left, arrow);

  const body = document.createElement('div');
  body.style.cssText = 'padding:0 20px 20px;display:flex;flex-direction:column;gap:12px;border-top:1px solid var(--border)';

  const actions = document.createElement('div');
  actions.className = 'actions-row';
  actions.style.cssText = 'border-top:0;padding-top:12px';

  const printBtn = document.createElement('button');
  printBtn.type = 'button';
  printBtn.className = 'btn btn-sm';
  printBtn.textContent = 'Print / Save as PDF';
  printBtn.disabled = true;

  const dlBtn = document.createElement('button');
  dlBtn.type = 'button';
  dlBtn.className = 'btn btn-sm';
  dlBtn.textContent = 'Download HTML';
  dlBtn.disabled = true;

  actions.append(printBtn, dlBtn);

  const frame = document.createElement('iframe');
  frame.setAttribute('sandbox', '');
  frame.setAttribute('title', rep.filename);
  frame.style.cssText = 'width:100%;height:620px;border:1px solid var(--border);border-radius:var(--radius-control);background:#ffffff';

  body.append(actions, frame);
  details.append(summary, body);

  let loadedHtml = '';
  const updateFrameTheme = () => {
    if (loadedHtml) frame.srcdoc = applyReportTheme(loadedHtml);
  };
  window.addEventListener('nexora:themechange', updateFrameTheme);

  details.addEventListener('toggle', async () => {
    arrow.textContent = details.open ? '▴' : '▾';
    if (details.open && !loadedHtml) {
      loadedHtml = await fetchReportHtml(rep.filename);
      if (loadedHtml) {
        updateFrameTheme();
        printBtn.disabled = false;
        dlBtn.disabled = false;
        printBtn.onclick = () => printHtml(loadedHtml);
        dlBtn.onclick = () => NexoraUI.downloadBlob(new Blob([loadedHtml], { type: 'text/html' }), rep.filename);
      }
    }
  });

  return details;
}

async function loadReports() {
  refreshBtn.disabled = true;
  const reports = await fetchReportList();
  refreshBtn.disabled = false;
  containerEl.textContent = '';

  if (!reports.length) {
    emptyEl.style.display = 'block';
    return;
  }
  emptyEl.style.display = 'none';
  reports.forEach(rep => containerEl.append(createReportItem(rep)));
}

refreshBtn.onclick = loadReports;
loadReports();
