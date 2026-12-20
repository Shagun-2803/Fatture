import { buildInvoicePayload } from './invoiceForm';

// Bug: the create dialog had no file input and posted JSON, but the backend's
// Invoice.file is required and JSON cannot carry a file, so every upload from
// the UI failed. The body must be multipart FormData that includes the file,
// with the date in the YYYY-MM-DD format Django's DateField accepts.

const values = {
  invoice_type: 'expense',
  amount: '120.50',
  date: new Date(2026, 1, 3), // 3 Feb 2026, local time
  description: 'Office chairs',
  supplier_name: 'ACME',
  customer_name: '',
};

test('builds multipart FormData that contains the selected file', () => {
  const file = new File(['%PDF-1.4'], 'invoice.pdf', { type: 'application/pdf' });

  const body = buildInvoicePayload(values, file);

  expect(body).toBeInstanceOf(FormData);
  expect(body.get('file')).toBe(file);
  expect(body.get('amount')).toBe('120.50');
});

test('sends the date as YYYY-MM-DD, not an ISO datetime', () => {
  const body = buildInvoicePayload(values, new File(['x'], 'a.pdf'));

  expect(body.get('date')).toBe('2026-02-03');
});

test('only sends the counterparty field that matches the invoice type', () => {
  const body = buildInvoicePayload(values, new File(['x'], 'a.pdf'));

  expect(body.get('supplier_name')).toBe('ACME');
  expect(body.has('customer_name')).toBe(false);
});

test('includes the client id when an accountant uploads for a client', () => {
  const body = buildInvoicePayload({ ...values, client: 7 }, new File(['x'], 'a.pdf'));

  expect(body.get('client')).toBe('7');
});
