// Pure helpers that turn one client's GET /api/invoices/forecast/ entry into
// Chart.js data and short sentences. Unit-tested in forecastChart.test.js.

const COLORS = {
  revenue: { line: 'rgb(25, 118, 210)', band: 'rgba(25, 118, 210, 0.12)' },
  expense: { line: 'rgb(211, 47, 47)', band: 'rgba(211, 47, 47, 0.12)' },
};

// Labels are the history months followed by the forecast months. Each
// forecast dataset starts at the last actual point so the dashed line joins
// the solid one instead of floating.
export function buildChartData(entry) {
  const kinds = ['revenue', 'expense'].filter((k) => entry.series[k].status === 'ok');
  if (kinds.length === 0) return null;

  const history = entry.series[kinds[0]].history.map((h) => h.month);
  const future = entry.series[kinds[0]].forecast.map((f) => f.month);
  const labels = [...history, ...future];
  const pad = (n) => Array(n).fill(null);

  const datasets = [];
  kinds.forEach((kind) => {
    const s = entry.series[kind];
    const last = s.history[s.history.length - 1].total;
    const name = kind === 'revenue' ? 'Revenue' : 'Expenses';
    const c = COLORS[kind];

    // Band first so it is drawn underneath. "upper" fills down to "lower".
    datasets.push({
      label: `${name} 95% range`, data: [...pad(history.length), ...s.forecast.map((f) => f.upper)],
      borderWidth: 0, pointRadius: 0, backgroundColor: c.band, fill: '+1',
    });
    datasets.push({
      label: `${name} range (low)`, data: [...pad(history.length), ...s.forecast.map((f) => f.lower)],
      borderWidth: 0, pointRadius: 0, fill: false,
    });
    datasets.push({
      label: name, data: [...s.history.map((h) => h.total), ...pad(future.length)],
      borderColor: c.line, backgroundColor: c.line, tension: 0.2,
    });
    datasets.push({
      label: `${name} forecast`,
      data: [...pad(history.length - 1), last, ...s.forecast.map((f) => f.value)],
      borderColor: c.line, backgroundColor: c.line, borderDash: [6, 4],
    });
  });
  return { labels, datasets };
}

// Legend shows only the four lines, not the band helpers.
export function isMainSeries(label) {
  return !label.includes('range');
}

const money = (n) => Number(n).toLocaleString('en-US', { maximumFractionDigits: 0 });

export function backtestSentence(bt) {
  if (!bt || bt.status !== 'ok') return 'Not enough history yet to backtest.';
  if (bt.better === 'model') {
    const pct = Math.round(bt.skill * 100);
    return `Backtest: trend error ${money(bt.mae_model)} vs ${money(bt.mae_naive)} for "same as last month" (${pct}% better, ${bt.n_points} checks).`;
  }
  return `Backtest: "same as last month" was more accurate (${money(bt.mae_naive)} vs ${money(bt.mae_model)}). Treat the trend with caution.`;
}
