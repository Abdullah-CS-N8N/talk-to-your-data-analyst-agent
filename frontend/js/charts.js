// Shared Chart.js 4.4.1 helper with unified styling and prefers-reduced-motion support.
(function () {
  const reducedMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  function baseOptions() {
    return {
      responsive: true,
      maintainAspectRatio: false,
      animation: reducedMotion ? false : { duration: 350 },
      plugins: {
        legend: {
          labels: {
            color: '#5B7268',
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
    return {
      border: { display: false },
      grid: { color: '#E6EEE9', tickLength: 0 },
      ticks: { color: '#5B7268', font: { family: 'Inter, sans-serif', size: 12 } },
    };
  }

  window.NexoraCharts = {
    createLineChart(canvas, labels, data, label) {
      if (!window.Chart || !canvas) return null;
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

      return new Chart(canvas, {
        type: 'line',
        data: {
          labels,
          datasets: [{
            label: label || 'Value',
            data,
            borderColor: '#12A474',
            borderWidth: 2,
            backgroundColor: grad,
            fill: true,
            tension: 0.3,
            pointRadius: 0,
            pointHoverRadius: 5,
            pointHoverBackgroundColor: '#0B7A57',
          }],
        },
        options: opts,
      });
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

      return new Chart(canvas, {
        type: 'bar',
        data: { labels, datasets: styledDatasets },
        options: opts,
      });
    },

    createDoughnutChart(canvas, labels, data, valueFormatter) {
      if (!window.Chart || !canvas) return null;
      const opts = baseOptions();
      opts.cutout = '68%';
      opts.plugins.legend.position = 'bottom';
      if (valueFormatter) {
        opts.plugins.tooltip.callbacks = { label: c => ' ' + valueFormatter(c.parsed) };
      }
      return new Chart(canvas, {
        type: 'doughnut',
        data: {
          labels,
          datasets: [{
            data,
            backgroundColor: ['#12A474', '#7C5CFF', '#F59E0B', '#0B7A57', '#34D399'],
            borderWidth: 0,
          }],
        },
        options: opts,
      });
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

      return new Chart(canvas, {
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
      });
    },
  };
})();
