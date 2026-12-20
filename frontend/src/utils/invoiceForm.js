// Builds the request body for creating an invoice from the dialog's values.
//
// It must be multipart FormData because the invoice file is required and a
// JSON body cannot carry a file. Django's DateField expects "YYYY-MM-DD",
// so the Date object is formatted here (JSON.stringify would produce a full
// ISO datetime in UTC, which is rejected and can even shift the day).

const pad = (n) => String(n).padStart(2, '0');

export function formatDate(date) {
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

export function buildInvoicePayload(values, file) {
  const body = new FormData();
  body.append('invoice_type', values.invoice_type);
  body.append('amount', values.amount);
  body.append('date', formatDate(values.date));
  body.append('description', values.description || '');

  if (values.invoice_type === 'expense') {
    body.append('supplier_name', values.supplier_name);
  } else {
    body.append('customer_name', values.customer_name);
  }

  // Accountants upload on behalf of one of their clients.
  if (values.client) {
    body.append('client', String(values.client));
  }

  if (file) {
    body.append('file', file);
  }
  return body;
}
