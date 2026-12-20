import React, { useState, useEffect } from 'react';
import {
  Box,
  Button,
  Typography,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Paper,
  IconButton,
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  TextField,
  FormControl,
  InputLabel,
  Select,
  MenuItem,
  Chip,
  CircularProgress,
  Alert,
} from '@mui/material';
import {
  Add as AddIcon,
  Edit as EditIcon,
  Delete as DeleteIcon,
  Visibility as VisibilityIcon,
  UploadFile as UploadFileIcon,
} from '@mui/icons-material';
import { DatePicker } from '@mui/x-date-pickers/DatePicker';
import { LocalizationProvider } from '@mui/x-date-pickers/LocalizationProvider';
import { AdapterDateFns } from '@mui/x-date-pickers/AdapterDateFns';
import axios from 'axios';
import { useAuth } from '../contexts/AuthContext';
import { buildInvoicePayload } from '../utils/invoiceForm';

const InvoiceDialog = ({ open, onClose, onSubmit, initialData, clients }) => {
  const [formData, setFormData] = useState({
    invoice_type: 'expense',
    amount: '',
    date: new Date(),
    description: '',
    supplier_name: '',
    customer_name: '',
    client: '',
  });
  // The uploaded file lives outside formData: it is a File object, not text.
  const [file, setFile] = useState(null);
  const isEdit = Boolean(initialData);

  useEffect(() => {
    if (initialData) {
      setFormData({
        ...initialData,
        date: new Date(initialData.date),
      });
    }
  }, [initialData]);

  const handleChange = (e) => {
    const { name, value } = e.target;
    setFormData((prev) => ({
      ...prev,
      [name]: value,
    }));
  };

  const handleSubmit = (e) => {
    e.preventDefault();
    onSubmit(formData, file);
  };

  return (
    <Dialog open={open} onClose={onClose} maxWidth="sm" fullWidth>
      <DialogTitle>
        {initialData ? 'Edit Invoice' : 'Add New Invoice'}
      </DialogTitle>
      <form onSubmit={handleSubmit}>
        <DialogContent>
          {!isEdit && clients && (
            <FormControl fullWidth margin="normal" required>
              <InputLabel>Client</InputLabel>
              <Select
                name="client"
                value={formData.client}
                label="Client"
                onChange={handleChange}
              >
                {clients.map((c) => (
                  <MenuItem key={c.id} value={c.id}>
                    {c.company_name || `${c.first_name} ${c.last_name}`.trim() || c.username}
                  </MenuItem>
                ))}
              </Select>
            </FormControl>
          )}
          {!isEdit && (
            <Box sx={{ mt: 2 }}>
              <Button variant="outlined" component="label" startIcon={<UploadFileIcon />}>
                {file ? file.name : 'Choose invoice file'}
                <input
                  hidden
                  type="file"
                  accept=".pdf,.jpg,.jpeg,.png,.xml"
                  onChange={(e) => setFile(e.target.files[0] || null)}
                />
              </Button>
            </Box>
          )}
          <FormControl fullWidth margin="normal">
            <InputLabel>Type</InputLabel>
            <Select
              name="invoice_type"
              value={formData.invoice_type}
              label="Type"
              onChange={handleChange}
            >
              <MenuItem value="expense">Expense</MenuItem>
              <MenuItem value="revenue">Revenue</MenuItem>
            </Select>
          </FormControl>
          <TextField
            margin="normal"
            required
            fullWidth
            name="amount"
            label="Amount"
            type="number"
            value={formData.amount}
            onChange={handleChange}
          />
          <LocalizationProvider dateAdapter={AdapterDateFns}>
            <DatePicker
              label="Date"
              value={formData.date}
              onChange={(date) =>
                setFormData((prev) => ({ ...prev, date }))
              }
              renderInput={(params) => (
                <TextField {...params} fullWidth margin="normal" />
              )}
            />
          </LocalizationProvider>
          <TextField
            margin="normal"
            fullWidth
            name="description"
            label="Description"
            multiline
            rows={2}
            value={formData.description}
            onChange={handleChange}
          />
          {formData.invoice_type === 'expense' ? (
            <TextField
              margin="normal"
              required
              fullWidth
              name="supplier_name"
              label="Supplier Name"
              value={formData.supplier_name}
              onChange={handleChange}
            />
          ) : (
            <TextField
              margin="normal"
              required
              fullWidth
              name="customer_name"
              label="Customer Name"
              value={formData.customer_name}
              onChange={handleChange}
            />
          )}
        </DialogContent>
        <DialogActions>
          <Button onClick={onClose}>Cancel</Button>
          <Button type="submit" variant="contained" disabled={!isEdit && !file}>
            {initialData ? 'Update' : 'Add'}
          </Button>
        </DialogActions>
      </form>
    </Dialog>
  );
};

const Invoices = () => {
  const [invoices, setInvoices] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [dialogOpen, setDialogOpen] = useState(false);
  const [selectedInvoice, setSelectedInvoice] = useState(null);
  const [clients, setClients] = useState(null);
  const { user } = useAuth();
  const isAccountant = user?.role === 'accountant';

  useEffect(() => {
    fetchInvoices();
  }, []);

  // Accountants upload on behalf of a client, so they need the list of their
  // clients (GET /api/users/ returns only users they are linked to).
  useEffect(() => {
    if (!isAccountant) return;
    axios
      .get('/api/users/')
      .then((res) => setClients(res.data.results.filter((u) => u.role === 'client')))
      .catch(() => setClients([]));
  }, [isAccountant]);

  const fetchInvoices = async () => {
    try {
      const response = await axios.get('/api/invoices/');
      setInvoices(response.data.results);
    } catch (error) {
      setError('Failed to load invoices');
    } finally {
      setLoading(false);
    }
  };

  const handleAddInvoice = () => {
    setSelectedInvoice(null);
    setDialogOpen(true);
  };

  const handleEditInvoice = (invoice) => {
    setSelectedInvoice(invoice);
    setDialogOpen(true);
  };

  const handleDeleteInvoice = async (id) => {
    if (window.confirm('Are you sure you want to delete this invoice?')) {
      try {
        await axios.delete(`/api/invoices/${id}/`);
        fetchInvoices();
      } catch (error) {
        setError('Failed to delete invoice');
      }
    }
  };

  const handleSubmitInvoice = async (formData, file) => {
    try {
      if (selectedInvoice) {
        // Only description and status are editable after upload.
        await axios.patch(`/api/invoices/${selectedInvoice.id}/`, {
          description: formData.description,
          status: formData.status,
        });
      } else {
        await axios.post('/api/invoices/', buildInvoicePayload(formData, file));
      }
      setDialogOpen(false);
      fetchInvoices();
    } catch (error) {
      setError('Failed to save invoice');
    }
  };

  const getStatusColor = (status) => {
    switch (status) {
      case 'uploaded':
        return 'default';
      case 'reviewed':
        return 'primary';
      case 'processed':
        return 'success';
      default:
        return 'default';
    }
  };

  if (loading) {
    return (
      <Box display="flex" justifyContent="center" alignItems="center" minHeight="60vh">
        <CircularProgress />
      </Box>
    );
  }

  return (
    <Box>
      <Box display="flex" justifyContent="space-between" alignItems="center" mb={3}>
        <Typography variant="h4">Invoices</Typography>
        <Button
          variant="contained"
          startIcon={<AddIcon />}
          onClick={handleAddInvoice}
        >
          Add Invoice
        </Button>
      </Box>

      {error && (
        <Alert severity="error" sx={{ mb: 3 }}>
          {error}
        </Alert>
      )}

      <TableContainer component={Paper}>
        <Table>
          <TableHead>
            <TableRow>
              <TableCell>Date</TableCell>
              <TableCell>Type</TableCell>
              <TableCell>Amount</TableCell>
              <TableCell>Description</TableCell>
              <TableCell>Status</TableCell>
              <TableCell>Actions</TableCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {invoices.map((invoice) => (
              <TableRow key={invoice.id}>
                <TableCell>{new Date(invoice.date).toLocaleDateString()}</TableCell>
                <TableCell>{invoice.invoice_type}</TableCell>
                <TableCell>${invoice.amount}</TableCell>
                <TableCell>{invoice.description}</TableCell>
                <TableCell>
                  <Chip
                    label={invoice.status}
                    color={getStatusColor(invoice.status)}
                    size="small"
                  />
                </TableCell>
                <TableCell>
                  <IconButton
                    size="small"
                    onClick={() => window.open(invoice.file_url, '_blank')}
                  >
                    <VisibilityIcon />
                  </IconButton>
                  <IconButton
                    size="small"
                    onClick={() => handleEditInvoice(invoice)}
                  >
                    <EditIcon />
                  </IconButton>
                  {/* Only the owning client may delete (the API returns 403 otherwise). */}
                  {!isAccountant && (
                    <IconButton
                      size="small"
                      onClick={() => handleDeleteInvoice(invoice.id)}
                    >
                      <DeleteIcon />
                    </IconButton>
                  )}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </TableContainer>

      <InvoiceDialog
        open={dialogOpen}
        onClose={() => setDialogOpen(false)}
        onSubmit={handleSubmitInvoice}
        initialData={selectedInvoice}
        clients={isAccountant ? clients || [] : null}
      />
    </Box>
  );
};

export default Invoices; 