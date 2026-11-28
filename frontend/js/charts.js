// Shared Chart.js 4.4.1 helper with CSS-variable theming, theme-change updates, and reduced-motion support.
(function () {
  const reducedMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const instances = [];

  function cssVar(name, fallback) {
    const v = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
    return v || fallback;
  }

  function themeTokens() {
    return {
      muted: cssVar('--muted', '#556D63'),
      text: cssVar('--text', '#0F2A22'),
      accent: cssVar('--accent', '#12A474'),
      accentStrong: cssVar('--accent-strong', '#0B7A57'),
      purple: cssVar('--purple', '#6D4AFF'),
      amber: cssVar('--amber', '#D97706'),
      danger: cssVar('--danger', '#DC2626'),
      grid: cssVar('--border', '#DCE9E2'),
    };
  }

  function baseOptions() {
    const t = themeTokens();
    return {
      responsive: true,
      maintainAspectRatio: false,
      animation: reducedMotion ? false : { duration: 350 },
      plugins: {
        legend: {
          labels: {
            color: t.muted,
            font: { family: 'Inter, sans-serif', size: 12 },
            usePointStyle: true,
            pointStyle: 'circle',
          },
        },
        tooltip: {
          backgroundColor: '#0F2A22',
          titleColor: '#FFFFFF',
          bodyColor: '#E6F4EE',
          padding: 10,
          cornerRadius: 10,
          displayColors: true,
        },
      },
    };
  }

  function axisDefaults() {
    const t = themeTokens();
    return {
      border: { display: false },
      grid: { color: t.grid, tickLength: 0 },
      ticks: { color: t.muted, font: { family: 'Inter, sans-serif', size: 12 } },
    };
  }

  function register(chart) {
    if (chart) instances.push(chart);
    return chart;
  }

  window.addEventListener('nexora:themechange', () => {
    const t = themeTokens();
    instances.forEach(c => {
      if (!c || !c.options) return;
      if (c.options.plugins && c.options.plugins.legend && c.options.plugins.legend.labels) {
        c.options.plugins.legend.labels.color = t.muted;
      }
      if (c.options.scales) {
        Object.values(c.options.scales).forEach(s => {
          if (s.ticks) s.ticks.color = t.muted;
          if (s.grid) s.grid.color = t.grid;
        });
      }
      c.update();
    });
  });

  window.NexoraCharts = {
    createLineChart(canvas, labels, data, label) {
      if (!window.Chart || !canvas) return null;
      const t = themeTokens();
      const ctx = canvas.getContext('2d');
      const grad = ctx.createLinearGradient(0, 0, 0, canvas.parentElement ? canvas.parentElement.clientHeight || 220 : 220);
      grad.addColorStop(0, 'rgba(18, 164, 116, 0.25)');
      grad.addColorStop(1, 'rgba(18, 164, 116, 0.0)');

      const opts = baseOptions();
      opts.plugins.legend.display = false;
      opts.scales = {
        x: { ...axisDefaults(), grid: { display: false } },
        y: { ...axisDefaults(), beginAtZero: true },
      };

      return register(new Chart(canvas, {
        type: 'line',
        data: {
          labels,
          datasets: [{
            label: label || 'Value',
            data,
            borderColor: t.accent,
            borderWidth: 2,
            backgroundColor: grad,
            fill: true,
            tension: 0.3,
            pointRadius: 0,
            pointHoverRadius: 5,
            pointHoverBackgroundColor: t.accentStrong,
          }],
        },
        options: opts,
      }));
    },

    createStackedBarChart(canvas, labels, datasets) {
      if (!window.Chart || !canvas) return null;
      const opts = baseOptions();
      opts.plugins.legend.position = 'bottom';
      opts.plugins.legend.align = 'start';
      opts.scales = {
        x: { ...axisDefaults(), stacked: true, grid: { display: false } },
        y: { ...axisDefaults(), stacked: true, beginAtZero: true },
      };

      const styledDatasets = datasets.map(ds => ({
        ...ds,
        borderRadius: { topLeft: 6, topRight: 6 },
        maxBarThickness: 28,
      }));

      return register(new Chart(canvas, {
        type: 'bar',
        data: { labels, datasets: styledDatasets },
        options: opts,
      }));
    },

    createDoughnutChart(canvas, labels, data, valueFormatter) {
      if (!window.Chart || !canvas) return null;
      const t = themeTokens();
      const opts = baseOptions();
      opts.cutout = '68%';
      opts.plugins.legend.position = 'bottom';
      if (valueFormatter) {
        opts.plugins.tooltip.callbacks = { label: c => ' ' + valueFormatter(c.parsed) };
      }
      return register(new Chart(canvas, {
        type: 'doughnut',
        data: {
          labels,
          datasets: [{
            data,
            backgroundColor: [t.accent, t.purple, t.amber, t.accentStrong, '#34D399'],
            borderWidth: 0,
          }],
        },
        options: opts,
      }));
    },

    createHorizontalBarChart(canvas, labels, data, plugins, compactFn, fullFn) {
      if (!window.Chart || !canvas) return null;
      const ctx = canvas.getContext('2d');
      const grad = ctx.createLinearGradient(0, 0, 360, 0);
      grad.addColorStop(0, '#0E8F63');
      grad.addColorStop(1, '#34D399');

      const opts = baseOptions();
      opts.indexAxis = 'y';
      opts.layout = { padding: { right: 44 } };
      opts.plugins.legend.display = false;
      if (fullFn) {
        opts.plugins.tooltip.callbacks = { label: c => ' ' + fullFn(c.parsed.x) };
      }
      opts.scales = {
        x: {
          ...axisDefaults(),
          beginAtZero: true,
          ticks: {
            ...axisDefaults().ticks,
            callback: v => (compactFn ? compactFn(v) : v),
          },
        },
        y: { ...axisDefaults(), grid: { display: false } },
      };

      return register(new Chart(canvas, {
        type: 'bar',
        plugins: plugins || [],
        data: {
          labels,
          datasets: [{
            data,
            backgroundColor: grad,
            borderRadius: 6,
            maxBarThickness: 28,
          }],
        },
        options: opts,
      }));
    },
  };
})();
