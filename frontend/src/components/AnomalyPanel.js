import React, { useEffect, useState } from 'react';
import axios from 'axios';
import {
  Alert, Box, Card, CardContent, Chip, CircularProgress, Table, TableBody,
  TableCell, TableContainer, TableHead, TableRow, Tooltip, Typography,
} from '@mui/material';
import { explain, insufficientGroups, severity } from '../utils/anomalyFormat';

// Shows GET /api/invoices/anomalies/: invoices whose amount is unusual
// compared with the same client's other invoices of the same type.
const AnomalyPanel = ({ showClient }) => {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    axios
      .get('/api/invoices/anomalies/')
      .then((res) => setData(res.data))
      .catch(() => setError('Could not load unusual invoices'));
  }, []);

  if (error) return <Alert severity="error">{error}</Alert>;
  if (!data) {
    return (
      <Box display="flex" justifyContent="center" p={3}>
        <CircularProgress size={28} />
      </Box>
    );
  }

  const skipped = insufficientGroups(data.groups);

  return (
    <Card>
      <CardContent>
        <Typography variant="h6">Unusual invoices</Typography>
        <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
          Each amount is compared with the same client's other invoices of
          the same type, using a robust z-score (median and MAD) and the
          IQR rule. A score of 1 or more is flagged.
        </Typography>

        {data.anomalies.length === 0 ? (
          <Alert severity="success">No unusual invoices found.</Alert>
        ) : (
          <TableContainer>
            <Table size="small">
              <TableHead>
                <TableRow>
                  <TableCell>Date</TableCell>
                  {showClient && <TableCell>Client</TableCell>}
                  <TableCell>Type</TableCell>
                  <TableCell align="right">Amount</TableCell>
                  <TableCell>Score</TableCell>
                  <TableCell>Why</TableCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {data.anomalies.map((a) => {
                  const sev = severity(a.score);
                  return (
                    <TableRow key={a.invoice_id}>
                      <TableCell>{new Date(a.date).toLocaleDateString()}</TableCell>
                      {showClient && <TableCell>{a.client_name}</TableCell>}
                      <TableCell>{a.invoice_type}</TableCell>
                      <TableCell align="right">${Number(a.amount).toFixed(2)}</TableCell>
                      <TableCell>
                        <Tooltip title={`${sev.label}: score ${a.score}`}>
                          <Chip size="small" color={sev.color} label={`${a.score.toFixed(1)} · ${sev.label}`} />
                        </Tooltip>
                      </TableCell>
                      <TableCell>
                        <Typography variant="body2">{explain(a)}</Typography>
                        {a.counterparty && (
                          <Typography variant="caption" color="text.secondary">
                            {a.counterparty}
                          </Typography>
                        )}
                      </TableCell>
                    </TableRow>
                  );
                })}
              </TableBody>
            </Table>
          </TableContainer>
        )}

        {skipped.length > 0 && (
          <Typography variant="caption" color="text.secondary" display="block" sx={{ mt: 2 }}>
            Not checked (fewer than {data.method.min_samples} invoices):{' '}
            {skipped.map((g) => `${g.client_name} ${g.invoice_type} (${g.n})`).join(', ')}
          </Typography>
        )}
      </CardContent>
    </Card>
  );
};

export default AnomalyPanel;
