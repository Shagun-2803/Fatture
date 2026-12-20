import React, { useEffect, useState } from 'react';
import axios from 'axios';
import {
  Chart as ChartJS, CategoryScale, LinearScale, PointElement, LineElement, Filler, Tooltip, Legend,
} from 'chart.js';
import { Line } from 'react-chartjs-2';
import {
  Alert, Box, Card, CardContent, CircularProgress, FormControl, InputLabel, MenuItem, Select,
  Table, TableBody, TableCell, TableHead, TableRow, Typography,
} from '@mui/material';
import { backtestSentence, buildChartData, isMainSeries } from '../utils/forecastChart';

ChartJS.register(CategoryScale, LinearScale, PointElement, LineElement, Filler, Tooltip, Legend);

const money = (n) => (n == null ? '—' : `$${Number(n).toLocaleString('en-US', { maximumFractionDigits: 0 })}`);

const chartOptions = {
  responsive: true,
  maintainAspectRatio: false,
  interaction: { mode: 'index', intersect: false },
  plugins: {
    legend: { position: 'top', labels: { filter: (item) => isMainSeries(item.text) } },
    tooltip: { filter: (item) => isMainSeries(item.dataset.label) && item.raw != null },
  },
  scales: { y: { beginAtZero: true } },
};

// GET /api/invoices/forecast/: monthly revenue and expenses, the next months
// from a least-squares trend line, and how that line did in a backtest.
const ForecastPanel = () => {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [clientId, setClientId] = useState('');

  useEffect(() => {
    axios
      .get('/api/invoices/forecast/')
      .then((res) => {
        setData(res.data);
        if (res.data.clients.length > 0) setClientId(res.data.clients[0].client);
      })
      .catch(() => setError('Could not load the forecast'));
  }, []);

  if (error) return <Alert severity="error">{error}</Alert>;
  if (!data) {
    return (
      <Box display="flex" justifyContent="center" p={3}>
        <CircularProgress size={28} />
      </Box>
    );
  }

  const entry = data.clients.find((c) => c.client === clientId);
  const chart = entry && buildChartData(entry);

  return (
    <Card>
      <CardContent>
        <Box display="flex" justifyContent="space-between" alignItems="flex-start" flexWrap="wrap" gap={2}>
          <Box>
            <Typography variant="h6">Cash-flow forecast</Typography>
            <Typography variant="body2" color="text.secondary">
              Monthly totals with a straight-line trend (least squares) for the next{' '}
              {data.horizon_months} months. The shaded area is an approximate 95% range.
            </Typography>
          </Box>
          {data.clients.length > 1 && (
            <FormControl size="small" sx={{ minWidth: 200 }}>
              <InputLabel>Client</InputLabel>
              <Select value={clientId} label="Client" onChange={(e) => setClientId(e.target.value)}>
                {data.clients.map((c) => (
                  <MenuItem key={c.client} value={c.client}>{c.client_name}</MenuItem>
                ))}
              </Select>
            </FormControl>
          )}
        </Box>

        {!chart ? (
          <Alert severity="info" sx={{ mt: 2 }}>
            Not enough complete months of invoices to forecast yet (at least 3 are needed).
          </Alert>
        ) : (
          <>
            <Box sx={{ height: 320, mt: 2 }}>
              <Line data={chart} options={chartOptions} />
            </Box>

            <Table size="small" sx={{ mt: 2 }}>
              <TableHead>
                <TableRow>
                  <TableCell>Month</TableCell>
                  <TableCell align="right">Revenue</TableCell>
                  <TableCell align="right">Expenses</TableCell>
                  <TableCell align="right">Net</TableCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {entry.series.revenue.forecast.map((r, i) => {
                  const e = entry.series.expense.forecast[i];
                  const net = entry.net_forecast[i];
                  return (
                    <TableRow key={r.month}>
                      <TableCell>{r.month}</TableCell>
                      <TableCell align="right">
                        {money(r.value)}
                        <Typography variant="caption" color="text.secondary" display="block">
                          {money(r.lower)} – {money(r.upper)}
                        </Typography>
                      </TableCell>
                      <TableCell align="right">
                        {money(e?.value)}
                        {e && (
                          <Typography variant="caption" color="text.secondary" display="block">
                            {money(e.lower)} – {money(e.upper)}
                          </Typography>
                        )}
                      </TableCell>
                      <TableCell align="right">{money(net?.value)}</TableCell>
                    </TableRow>
                  );
                })}
              </TableBody>
            </Table>

            <Box sx={{ mt: 2 }}>
              {['revenue', 'expense'].map((kind) => (
                <Typography key={kind} variant="body2" color="text.secondary">
                  <strong>{kind === 'revenue' ? 'Revenue' : 'Expenses'}:</strong>{' '}
                  {backtestSentence(entry.series[kind].backtest)}
                </Typography>
              ))}
              {entry.excluded_outliers.length > 0 && (
                <Typography variant="caption" color="text.secondary" display="block" sx={{ mt: 1 }}>
                  Left out as one-offs (strong anomalies):{' '}
                  {entry.excluded_outliers
                    .map((o) => `${money(o.amount)} ${o.invoice_type} on ${o.date}`)
                    .join(', ')}
                </Typography>
              )}
            </Box>
          </>
        )}
      </CardContent>
    </Card>
  );
};

export default ForecastPanel;
