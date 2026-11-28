// Shared UI helpers: toast, countUp, copyText, downloadBlob, theme toggle, filter chips.
(function () {
  const reducedMotion = () =>
    window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  function getToastWrap() {
    let wrap = document.getElementById('nx-toast-wrap');
    if (!wrap) {
      wrap = document.createElement('div');
      wrap.id = 'nx-toast-wrap';
      wrap.className = 'toast-wrap';
      wrap.setAttribute('aria-live', 'polite');
      document.body.append(wrap);
    }
    return wrap;
  }

  function toast(message) {
    const wrap = getToastWrap();
    const item = document.createElement('div');
    item.className = 'toast';
    item.textContent = message;
    wrap.append(item);
    setTimeout(() => {
      item.classList.add('out');
      setTimeout(() => item.remove(), 220);
    }, 2000);
  }

  function countUp(el, targetText, durationMs = 500) {
    if (!el) return;
    const match = String(targetText).match(/^([^0-9.-]*)([0-9][0-9,]*(?:\.[0-9]+)?)(.*)$/);
    if (!match || reducedMotion()) {
      el.textContent = targetText;
      return;
    }
    const prefix = match[1];
    const numStr = match[2];
    const suffix = match[3];
    const endVal = parseFloat(numStr.replace(/,/g, ''));
    const decimals = (numStr.split('.')[1] || '').length;
    const hasComma = numStr.includes(',');
    const start = performance.now();

    function step(now) {
      const t = Math.min(1, (now - start) / durationMs);
      const eased = 1 - Math.pow(1 - t, 3);
      const cur = endVal * eased;
      const formatted = cur.toLocaleString('en-US', {
        minimumFractionDigits: decimals,
        maximumFractionDigits: decimals,
        useGrouping: hasComma,
      });
      el.textContent = prefix + formatted + suffix;
      if (t < 1) requestAnimationFrame(step);
      else el.textContent = targetText;
    }
    requestAnimationFrame(step);
  }

  async function copyText(text, label = 'Copied') {
    if (!navigator.clipboard) return false;
    try {
      await navigator.clipboard.writeText(text);
      toast(label);
      return true;
    } catch (e) {
      return false;
    }
  }

  function downloadBlob(dataUrlOrBlob, filename) {
    const a = document.createElement('a');
    let url = dataUrlOrBlob;
    let revoke = false;
    if (dataUrlOrBlob instanceof Blob) {
      url = URL.createObjectURL(dataUrlOrBlob);
      revoke = true;
    }
    a.href = url;
    a.download = filename;
    document.body.append(a);
    a.click();
    a.remove();
    if (revoke) setTimeout(() => URL.revokeObjectURL(url), 1000);
    toast('Downloaded');
  }

  function applyTheme(theme) {
    if (theme === 'dark') document.documentElement.setAttribute('data-theme', 'dark');
    else document.documentElement.removeAttribute('data-theme');
  }

  function initThemeToggle(btn) {
    let saved = null;
    try {
      saved = localStorage.getItem('nx_theme');
    } catch (e) {}
    if (!saved) {
      saved = (window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches) ? 'dark' : 'light';
    }
    applyTheme(saved);
    if (!btn) return;
    btn.textContent = saved === 'dark' ? 'Light' : 'Dark';
    btn.setAttribute('aria-label', 'Toggle dark theme');
    btn.onclick = () => {
      const next = document.documentElement.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
      applyTheme(next);
      btn.textContent = next === 'dark' ? 'Light' : 'Dark';
      try {
        localStorage.setItem('nx_theme', next);
      } catch (e) {}
      window.dispatchEvent(new CustomEvent('nexora:themechange', { detail: { theme: next } }));
    };
  }

  function makeFilterChips(container, options, activeValue, onChange) {
    if (!container) return;
    container.textContent = '';
    options.forEach(opt => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'filter-chip' + (opt.value === activeValue ? ' on' : '');
      btn.textContent = opt.label;
      btn.onclick = () => {
        Array.from(container.children).forEach(c => c.classList.remove('on'));
        btn.classList.add('on');
        onChange(opt.value);
      };
      container.append(btn);
    });
  }

  window.NexoraUI = {
    toast,
    countUp,
    copyText,
    downloadBlob,
    initThemeToggle,
    makeFilterChips,
  };
})();
