# Auth and permission fixes (test first, then fix)

Each bug has two commits: a test that reproduces it (and fails), then the fix.
`git log --oneline` shows the pairs. Tests are in `backend/tests/` and
`frontend/src/utils/invoiceForm.test.js`.

## How access control works in this project
There are no custom permission classes. Every viewset limits rows in
`get_queryset()`:

- client: `Invoice.objects.filter(client=user)`
- accountant: `Invoice.objects.filter(client__in=user.clients.all())`

If a row is not in your queryset, `get_object()` raises 404, so you cannot read,
edit or delete it. This is why "seeing another client's invoice" returns 404,
not 403: the API does not even confirm the invoice exists.

## The six bugs

| # | Bug | Fix | Test file |
|---|---|---|---|
| 1 | `POST /api/users/` (sign-up) required login | `get_permissions()` returns `AllowAny` for `create` only | `test_registration.py` |
| 2 | Anyone could sign up with `role=accountant` | `role` defaults to `client`; any other value is a 400. Register page no longer shows a role picker | `test_registration.py` |
| 3 | `assign_client` used `get_object()` on a queryset of *already assigned* clients, so it always 404'd | Staff-only action with explicit lookups (see below) | `test_client_assignment.py` |
| 4 | A client could set their own invoice to `processed` | `validate_status` rejects a *changed* status from non-accountants | `test_invoice_status.py` |
| 5 | Invoices uploaded by an accountant were saved with `client = accountant` | Accountant must send `client`, limited to their assigned clients | `test_invoice_create.py` |
| 6 | Frontend posted JSON with no file (file is required) and a datetime string | `buildInvoicePayload()` builds `FormData` with the file and a `YYYY-MM-DD` date; file picker and (for accountants) client picker in the dialog | `invoiceForm.test.js` |

## Design decisions worth defending

**Why is `assign_client` staff-only?** Being assigned to a client gives read access to
their invoices. If any accountant could assign any client to themselves, the
role-based isolation would be meaningless: one API call would expose another
company's books. In a real accounting firm an office administrator assigns clients
to accountants, so this is modelled as an `is_staff` action:
`POST /api/users/<client_id>/assign_client/ {"accountant": <id>}`.
Invalid or missing ids return 400 (not a 500 from `int('abc')`).

**Why reject a changed status, not any status?** The edit form posts the whole object
back, including the unchanged `status`. Rejecting only a *different* value keeps the
existing UI working while closing the hole.

**Why narrow the `client` field's queryset in `__init__`?** DRF's
`PrimaryKeyRelatedField` validates that the id exists in its `queryset`. Setting that
queryset to `request.user.clients.all()` makes "not one of your clients" fail exactly
like "does not exist", with no extra `if`. For clients the field is removed, so a
client cannot create an invoice for someone else even by sending `client=<id>`.

**Why extract `buildInvoicePayload` before testing it?** The bug was in how the
component built its request. I first moved that code into a pure function with *no*
behaviour change (a refactor commit), then wrote a test against the desired
behaviour (fails), then fixed it. That way the failing test really shows the old
behaviour was wrong.

## Known gaps (not fixed here)
- ~~Accountants can still delete their clients' invoices.~~ Fixed in Task 2, see
  [testing.md](testing.md), along with three more permission bugs the tests found.
- Files under `/media/` are served without authentication in development
  (anyone with the URL can download). In production S3 uses private ACLs, but the
  serializer returns a plain URL, not a signed one.
- `refreshToken()` in `AuthContext.js` is never called, so users are logged out
  when the 60-minute access token expires.
