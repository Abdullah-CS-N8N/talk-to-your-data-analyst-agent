// Knowledge page logic: list documents from proxy, upload PDF, and poll while processing.
requireAuth().then(ok => { if (ok) initUserSidebar(); });
NexoraUI.initThemeToggle(document.getElementById('theme-toggle'));

const STATIC_DOCUMENTS = [
  { filename: 'commission_policy_2026.pdf', visibility: 'shared', chunks_count: 24, status: 'indexed' },
  { filename: 'sales_kpi_definitions.pdf', visibility: 'shared', chunks_count: 18, status: 'indexed' },
  { filename: 'regional_territories_guide.pdf', visibility: 'shared', chunks_count: 15, status: 'indexed' },
  { filename: 'discount_approval_matrix.pdf', visibility: 'private', chunks_count: 11, status: 'indexed' },
  { filename: 'onboarding_playbook_v2.pdf', visibility: 'shared', chunks_count: 32, status: 'indexed' }
];

let documentsList = [];
let visFilter = 'all';
let searchText = '';
let sortBy = 'name';
let expandedDoc = null;
let pollTimer = null;

const kpiGrid = document.getElementById('kpi-grid');
const uploadInput = document.getElementById('pdf-upload');
const uploadBtn = document.getElementById('upload-btn');
const uploadStatus = document.getElementById('upload-status');

function renderKpis() {
  kpiGrid.textContent = '';
  const totalDocs = documentsList.length;
  const totalChunks = documentsList.reduce((a, d) => a + (d.chunks_count ?? d.chunk_count ?? d.chunks ?? 0), 0);
  const indexedCount = documentsList.filter(d => d.status === 'indexed').length;

  [
    { label: 'Documents', value: String(totalDocs), theme: 'kpi-green' },
    { label: 'Total Chunks', value: String(totalChunks), theme: 'kpi-purple' },
    { label: 'Indexed', value: String(indexedCount), theme: 'kpi-teal' }
  ].forEach(item => {
    const d = document.createElement('div');
    d.className = 'kpi ' + item.theme;
    const s = document.createElement('small');
    s.textContent = item.label;
    const b = document.createElement('b');
    b.textContent = item.value;
    d.append(s, b);
    kpiGrid.append(d);
  });
}

function renderDocs() {
  const grid = document.getElementById('doc-grid');
  grid.textContent = '';
  const maxChunks = Math.max(...documentsList.map(d => d.chunks_count ?? d.chunk_count ?? d.chunks ?? 0), 1);

  const list = documentsList
    .filter(d => visFilter === 'all' || (d.visibility || 'shared') === visFilter)
    .filter(d => !searchText || d.filename.toLowerCase().includes(searchText.toLowerCase()))
    .sort((a, b) => sortBy === 'chunks'
      ? (b.chunks_count ?? b.chunk_count ?? b.chunks ?? 0) - (a.chunks_count ?? a.chunk_count ?? a.chunks ?? 0)
      : a.filename.localeCompare(b.filename));

  if (!list.length) {
    const empty = document.createElement('div');
    empty.className = 'empty-state';
    empty.textContent = 'No documents match your filter.';
    grid.append(empty);
    return;
  }

  list.forEach(doc => {
    const chunksVal = doc.chunks_count ?? doc.chunk_count ?? doc.chunks ?? 0;
    const visVal = doc.visibility || 'shared';
    const card = document.createElement('div');
    card.className = 'card card-lift doc-card';

    const head = document.createElement('div');
    head.className = 'doc-head';
    const ico = document.createElement('div');
    ico.className = 'doc-ico';
    ico.textContent = 'PDF';
    const name = document.createElement('div');
    name.className = 'doc-name';
    name.textContent = doc.filename;
    name.setAttribute('title', doc.filename);
    head.append(ico, name);

    const meta = document.createElement('div');
    meta.className = 'meta-row';
    const vis = document.createElement('span');
    vis.className = 'status-dot ' + (visVal === 'shared' ? 'status-ok' : 'status-warn');
    vis.textContent = visVal;
    const sep = document.createElement('span');
    sep.className = 'meta-sep';
    const chunks = document.createElement('span');
    chunks.textContent = chunksVal + ' chunks';
    meta.append(vis, sep, chunks);

    const prog = document.createElement('div');
    prog.className = 'prog-track';
    const fill = document.createElement('div');
    fill.className = 'prog-fill';
    fill.style.width = Math.round((chunksVal / maxChunks) * 100) + '%';
    prog.append(fill);

    let statusEl;
    if (doc.status === 'indexed') {
      statusEl = document.createElement('span');
      statusEl.className = 'pill-solid';
      statusEl.textContent = 'Indexed';
    } else if (doc.status === 'failed') {
      statusEl = document.createElement('span');
      statusEl.className = 'status-dot status-err';
      statusEl.textContent = 'Failed';
    } else {
      statusEl = document.createElement('span');
      statusEl.className = 'status-dot status-warn';
      statusEl.textContent = 'Processing...';
    }

    card.append(head, meta, prog, statusEl);

    if (expandedDoc === doc.filename) {
      const det = document.createElement('div');
      det.className = 'doc-details';
      ['File: ' + doc.filename, 'Visibility: ' + visVal, 'Chunks: ' + chunksVal, 'Status: ' + doc.status]
        .forEach(line => {
          const s = document.createElement('span');
          s.textContent = line;
          det.append(s);
        });
      if (doc.id && !CONFIG.USE_MOCK) {
        const actionsRow = document.createElement('div');
        actionsRow.style.display = 'flex';
        actionsRow.style.gap = '8px';
        actionsRow.style.marginTop = '6px';
        actionsRow.style.alignItems = 'center';

        const openBtn = document.createElement('button');
        openBtn.type = 'button';
        openBtn.className = 'btn btn-sm';
        openBtn.textContent = 'Open PDF';
        openBtn.onclick = async e => {
          e.stopPropagation();
          const token = await getToken();
          if (!token) { location.href = 'login.html'; return; }
          try {
            const res = await fetch(CONFIG.API_BASE_URL + '/api/knowledge/documents/' + encodeURIComponent(doc.id) + '/view', {
              headers: { 'Authorization': 'Bearer ' + token }
            });
            const body = await res.json().catch(() => ({}));
            if (res.ok && body.url) window.open(body.url, '_blank', 'noopener,noreferrer');
            else NexoraUI.toast((body.error && body.error.message) || 'Could not open PDF');
          } catch {
            NexoraUI.toast('Could not reach proxy server');
          }
        };

        const delBtn = document.createElement('button');
        delBtn.type = 'button';
        delBtn.className = 'btn btn-sm btn-secondary';
        delBtn.style.color = '#f87171';
        delBtn.style.borderColor = 'rgba(248, 113, 113, 0.35)';
        delBtn.textContent = 'Delete';
        delBtn.onclick = async e => {
          e.stopPropagation();
          if (!window.confirm('Delete "' + (doc.filename || 'this document') + '" permanently?')) return;
          const token = await getToken();
          if (!token) { location.href = 'login.html'; return; }
          delBtn.disabled = true;
          delBtn.textContent = 'Deleting...';
          try {
            const res = await fetch(CONFIG.API_BASE_URL + '/api/knowledge/documents/' + encodeURIComponent(doc.id), {
              method: 'DELETE',
              headers: { 'Authorization': 'Bearer ' + token }
            });
            const body = await res.json().catch(() => ({}));
            if (res.ok) {
              NexoraUI.toast('Document deleted');
              if (expandedDoc === doc.filename) expandedDoc = null;
              await fetchDocuments();
            } else {
              NexoraUI.toast((body.error && body.error.message) || 'Failed to delete document');
              delBtn.disabled = false;
              delBtn.textContent = 'Delete';
            }
          } catch {
            NexoraUI.toast('Could not reach proxy server');
            delBtn.disabled = false;
            delBtn.textContent = 'Delete';
          }
        };

        // Only the owner may delete (the proxy enforces this too and returns 404 otherwise).
        if (doc.owned_by_me) actionsRow.append(openBtn, delBtn);
        else actionsRow.append(openBtn);
        det.append(actionsRow);
      }
      card.append(det);
    }

    card.onclick = () => {
      expandedDoc = expandedDoc === doc.filename ? null : doc.filename;
      renderDocs();
    };
    grid.append(card);
  });
}

function schedulePollingIfNeeded() {
  if (pollTimer) { clearTimeout(pollTimer); pollTimer = null; }
  const hasPending = documentsList.some(d => d.status === 'uploaded' || d.status === 'processing' || d.status === 'pending_upload');
  if (hasPending && !CONFIG.USE_MOCK) {
    pollTimer = setTimeout(fetchDocuments, 4000);
  }
}

async function fetchDocuments() {
  if (CONFIG.USE_MOCK) {
    documentsList = STATIC_DOCUMENTS.slice();
    renderKpis();
    renderDocs();
    return;
  }
  const token = await getToken();
  if (!token) { location.href = 'login.html'; return; }
  try {
    const res = await fetch(CONFIG.API_BASE_URL + '/api/knowledge/documents', {
      headers: { 'Authorization': 'Bearer ' + token }
    });
    if (res.status === 401) { location.href = 'login.html'; return; }
    if (!res.ok) { NexoraUI.toast('Failed to load documents'); return; }
    const data = await res.json();
    documentsList = data.documents || [];
    renderKpis();
    renderDocs();
    schedulePollingIfNeeded();
  } catch (e) {
    NexoraUI.toast('Could not reach proxy server');
  }
}

uploadBtn.onclick = () => uploadInput.click();
uploadInput.onchange = async () => {
  const file = uploadInput.files && uploadInput.files[0];
  uploadInput.value = '';
  if (!file) return;
  if (!file.name.toLowerCase().endsWith('.pdf')) {
    NexoraUI.toast('Only PDF files are allowed');
    return;
  }
  if (CONFIG.USE_MOCK) {
    documentsList.unshift({ filename: file.name, visibility: 'shared', chunks_count: 0, status: 'indexed' });
    renderKpis();
    renderDocs();
    NexoraUI.toast('Mock PDF added');
    return;
  }
  const token = await getToken();
  if (!token) { location.href = 'login.html'; return; }
  uploadBtn.disabled = true;
  uploadStatus.textContent = 'Uploading...';
  const fd = new FormData();
  fd.append('file', file);
  const shareBox = document.getElementById('upload-shared');
  fd.append('visibility', shareBox && shareBox.checked ? 'shared' : 'private');
  try {
    const res = await fetch(CONFIG.API_BASE_URL + '/api/knowledge/upload', {
      method: 'POST',
      headers: { 'Authorization': 'Bearer ' + token },
      body: fd
    });
    const body = await res.json().catch(() => ({}));
    if (res.status === 401) { location.href = 'login.html'; return; }
    if (!res.ok) {
      NexoraUI.toast((body.error && body.error.message) || 'Upload failed');
    } else {
      NexoraUI.toast('Uploaded — indexing started');
      await fetchDocuments();
    }
  } catch (e) {
    NexoraUI.toast('Could not reach proxy server');
  } finally {
    uploadBtn.disabled = false;
    uploadStatus.textContent = '';
  }
};

NexoraUI.makeFilterChips(
  document.getElementById('vis-filters'),
  [
    { label: 'All', value: 'all' },
    { label: 'Shared', value: 'shared' },
    { label: 'Private', value: 'private' }
  ],
  'all',
  val => { visFilter = val; renderDocs(); }
);

document.getElementById('doc-search').addEventListener('input', e => {
  searchText = e.target.value.trim();
  renderDocs();
});
document.getElementById('doc-sort').addEventListener('change', e => {
  sortBy = e.target.value;
  renderDocs();
});

fetchDocuments();
