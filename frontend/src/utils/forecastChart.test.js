import { buildChartData, backtestSentence, isMainSeries } from './forecastChart';

const entry = {
  series: {
    revenue: {
      status: 'ok',
      history: [{ month: '2026-09', total: 100 }, { month: '2026-10', total: 110 }],
      forecast: [
        { month: '2026-11', value: 120, lower: 100, upper: 140 },
        { month: '2026-12', value: 130, lower: 105, upper: 155 },
      ],
    },
    expense: { status: 'insufficient_data', history: [], forecast: [] },
  },
};

test('labels are history then forecast months', () => {
  expect(buildChartData(entry).labels).toEqual(['2026-09', '2026-10', '2026-11', '2026-12']);
});

test('forecast line starts at the last actual value so the lines join', () => {
  const forecast = buildChartData(entry).datasets.find((d) => d.label === 'Revenue forecast');
  expect(forecast.data).toEqual([null, 110, 120, 130]);
});

test('actual line stops where the forecast starts', () => {
  const actual = buildChartData(entry).datasets.find((d) => d.label === 'Revenue');
  expect(actual.data).toEqual([100, 110, null, null]);
});

test('series without enough data are left out', () => {
  const labels = buildChartData(entry).datasets.map((d) => d.label);
  expect(labels.some((l) => l.startsWith('Expenses'))).toBe(false);
});

test('returns null when nothing can be charted', () => {
  const none = { series: { revenue: { status: 'insufficient_data' }, expense: { status: 'insufficient_data' } } };
  expect(buildChartData(none)).toBeNull();
});

test('legend hides the band helper datasets', () => {
  expect(isMainSeries('Revenue forecast')).toBe(true);
  expect(isMainSeries('Revenue 95% range')).toBe(false);
});

test('backtest sentence when the trend wins', () => {
  expect(backtestSentence({ status: 'ok', better: 'model', skill: 0.18, mae_model: 167.8, mae_naive: 204.6, n_points: 30 }))
    .toBe('Backtest: trend error 168 vs 205 for "same as last month" (18% better, 30 checks).');
});

test('backtest sentence when the baseline wins', () => {
  expect(backtestSentence({ status: 'ok', better: 'naive', mae_model: 4052, mae_naive: 2965 }))
    .toMatch(/more accurate .*caution/);
});

test('backtest sentence without enough history', () => {
  expect(backtestSentence({ status: 'insufficient_history' })).toBe('Not enough history yet to backtest.');
});
