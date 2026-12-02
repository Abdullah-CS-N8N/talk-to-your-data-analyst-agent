// Weekly reports page logic (list, preview in sandboxed iframe, download, print).
requireAuth().then(ok => { if (ok) initUserSidebar(); });
NexoraUI.initThemeToggle(document.getElementById('theme-toggle'));

const listEl = document.getElementById('report-list');
const frameEl = document.getElementById('report-frame');
const emptyEl = document.getElementById('report-empty');
const refreshBtn = document.getElementById('refresh-btn');
const downloadBtn = document.getElementById('download-btn');
const printBtn = document.getElementById('print-btn');

let currentFilename = '';
let currentHtml = '';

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

async function selectReport(filename) {
  currentFilename = filename;
  currentHtml = await fetchReportHtml(filename);
  if (!currentHtml) return;
  frameEl.srcdoc = currentHtml;
  frameEl.style.display = 'block';
  emptyEl.style.display = 'none';
  downloadBtn.disabled = false;
  printBtn.disabled = false;
}

async function loadReports() {
  refreshBtn.disabled = true;
  const reports = await fetchReportList();
  refreshBtn.disabled = false;
  listEl.textContent = '';

  if (!reports.length) {
    frameEl.style.display = 'none';
    emptyEl.style.display = 'block';
    downloadBtn.disabled = true;
    printBtn.disabled = true;
    return;
  }

  NexoraUI.makeFilterChips(
    listEl,
    reports.map(r => ({ label: r.date + ' Digest', value: r.filename })),
    reports[0].filename,
    filename => selectReport(filename)
  );
  await selectReport(reports[0].filename);
}

refreshBtn.onclick = loadReports;
downloadBtn.onclick = () => {
  if (!currentHtml) return;
  NexoraUI.downloadBlob(new Blob([currentHtml], { type: 'text/html' }), currentFilename || 'digest.html');
};
printBtn.onclick = () => {
  if (!currentHtml) return;
  const w = window.open('', '_blank', 'noopener,noreferrer');
  if (w) {
    w.document.open();
    w.document.write(currentHtml);
    w.document.close();
    w.focus();
    w.print();
  }
};

loadReports();
