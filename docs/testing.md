# Task 2: tests

## Running them
```bash
# local (Python 3.12 venv, in-memory SQLite, no services needed)
cd backend
python -m pytest                      # 102 tests
python -m pytest --cov=users --cov=invoices --cov=config --cov-report=term-missing

# in Docker (runs against the real Postgres, because DATABASE_URL is set)
docker compose exec backend pytest

# frontend (Jest)
cd frontend && npm test -- --watchAll=false
```

Coverage after Task 2: **96%** of `users`, `invoices` and `config`. The uncovered lines are
mostly `wsgi.py`/`asgi.py` and `__str__` methods. `invoices/views.py` is fully
covered.

## How the suite is organised
| File | What it proves |
|---|---|
| `test_auth_jwt.py` | Real JWT flow: login, wrong/unknown/inactive user, missing/garbage/tampered token, refresh token rejected as access token, refresh rotation, sign-up validation, change password |
| `test_registration.py` | Sign-up is public and always creates a client |
| `test_invoice_crud.py` | Create/list/retrieve/update/delete for the owner, file type and field validation, pagination, file removed on delete, summary maths |
| `test_invoice_create.py` | Who owns a new invoice (client vs accountant on behalf of a client) |
| `test_invoice_status.py` | Only accountants change status |
| `test_permissions.py` | The isolation matrix (below) |
| `test_profile_ownership.py` | Seeing a profile ≠ being allowed to change it |
| `test_comment_endpoint.py` | Comments endpoint is read-only |
| `test_client_assignment.py` | Only staff assign clients to accountants |
| `test_storage_choice.py`, `test_seed_demo.py` | Task 1 |

## The permission matrix
Cast: **alice** (client), **bob** (another client), **carol** (accountant assigned to alice only).

| Action on… | alice's invoice | bob's invoice |
|---|---|---|
| **alice** read / edit / comment / delete | ✅ | 404 |
| **bob** read / edit / comment / delete | 404 | ✅ |
| **carol** read / comment / change status | ✅ | 404 |
| **carol** delete | **403** | 404 |

- `summary`, the comment list and the user list are checked to include only visible rows.
- After `remove_client`, carol gets 404 on alice's invoices.

**404 vs 403.** If you can't *see* a row, you get 404 because it isn't in your
queryset. This doesn't even confirm the id exists. If you *can* see it but not change
it (carol deleting alice's invoice, alice editing carol's profile), you get 403. Tests
assert the exact code *and* re-read the row from the database to prove nothing
changed. A status code alone can lie, for example a 200 that silently ignored the field.

**Parametrised tests.** One test function runs for every HTTP method
(`@pytest.mark.parametrize('method,suffix,body', [...])`), so adding a new
endpoint to the matrix is one line.

## Bugs the tests found (each: failing-test commit, then fix commit)
| Bug | Fix |
|---|---|
| Expense/revenue invoices accepted without supplier/customer name (validation lived in a serializer that create never used) | Shared `validate_counterparty()` used by both serializers |
| User list unordered, so pagination could repeat or skip users | `order_by('id')`; pytest now turns that DRF warning into an error |
| A client could **edit or delete their accountant's account** (and an accountant a client's): the visibility queryset was reused for writes | `IsSelfOrStaffForChanges` object permission on update/delete |
| `POST /api/invoices/comments/` crashed with a 500, and PATCH/DELETE let a client rewrite the accountant's notes | Comments endpoint is `ReadOnlyModelViewSet`; create via `add_comment` |
| An accountant could delete their client's invoices | `destroy()` allows only the owning client (403 otherwise); delete button hidden for accountants |

## Test-design notes worth knowing
- **`force_authenticate` vs real tokens.** Most tests use `APIClient.force_authenticate`
  to skip JWT and focus on permissions. `test_auth_jwt.py` deliberately goes through
  `/api/token/` so the JWT configuration itself is tested.
- **Transactions and `on_commit`.** pytest-django wraps each test in a transaction that is
  rolled back. django-cleanup deletes files in `transaction.on_commit`, which therefore never
  fires in a test. The delete test uses `django_capture_on_commit_callbacks(execute=True)`.
  The first version of that test failed for this reason, not because of a bug.
- **Fast hashing.** `config/test_settings.py` uses the MD5 password hasher. Real PBKDF2 is
  deliberately slow, and the suite makes hundreds of logins.
- **SQLite locally, Postgres in Docker/CI.** The same tests run on both. Postgres is what
  production uses, so CI (Task 5) will run it there.
