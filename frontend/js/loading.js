// NEXORA Loading Screen Controller
(function () {
  'use strict';

  const DURATION_MS = 2600;
  const FADE_OUT_MS = 550;

  const progressFill = document.getElementById('progressFill');
  const percentText = document.getElementById('percentText');
  const statusText = document.getElementById('statusText');

  const STEPS = [
    { at: 0, text: 'Initializing workspace...' },
    { at: 35, text: 'Verifying session...' },
    { at: 72, text: 'Preparing SQL & RAG engine...' },
    { at: 95, text: 'Ready!' }
  ];

  let startTime = null;

  function updateStatus(pct) {
    if (!statusText) return;
    for (let i = STEPS.length - 1; i >= 0; i--) {
      if (pct >= STEPS[i].at) {
        statusText.textContent = STEPS[i].text;
        break;
      }
    }
  }

  function animate(ts) {
    if (!startTime) startTime = ts;
    const pct = Math.min(((ts - startTime) / DURATION_MS) * 100, 100);
    if (progressFill) progressFill.style.width = pct + '%';
    if (percentText) percentText.textContent = Math.round(pct) + '%';
    updateStatus(pct);
    if (pct < 100) requestAnimationFrame(animate);
  }

  async function resolveTarget() {
    if (typeof CONFIG !== 'undefined' && CONFIG.USE_MOCK) return 'chat.html';
    try {
      if (typeof getToken === 'function') {
        const token = await getToken();
        if (token) return 'chat.html';
      }
    } catch (e) {
      // Fallback to login on any auth error
    }
    return 'login.html';
  }

  document.addEventListener('DOMContentLoaded', async () => {
    requestAnimationFrame(animate);
    const target = await resolveTarget();
    const remaining = Math.max(0, DURATION_MS - performance.now());

    setTimeout(() => {
      if (progressFill) progressFill.style.width = '100%';
      if (percentText) percentText.textContent = '100%';
      updateStatus(100);
      setTimeout(() => {
        document.body.classList.add('loading-fade-out');
        setTimeout(() => { window.location.href = target; }, FADE_OUT_MS);
      }, 280);
    }, remaining);
  });
})();
