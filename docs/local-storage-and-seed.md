# Task 1: run locally without AWS

## Storage rule
`backend/config/storage.py` holds one pure function:

```
choose_file_storage(debug, use_local_storage, aws_configured)
  debug or use_local_storage  -> FileSystemStorage  (files in backend/media/)
  production + AWS configured -> S3Boto3Storage
  production, no AWS          -> ImproperlyConfigured (refuse to start)
```

- **Why a function instead of an `if` in settings?** Settings are evaluated once at
  import, so testing all four combinations there would mean reloading the module.
  A pure function is tested directly (`tests/test_storage_choice.py`).
- **Why fail loudly in production without AWS?** A container's filesystem is thrown
  away on redeploy. Silently falling back to local disk would lose invoices.
- **Why not "use S3 whenever AWS keys are present" (the old rule)?** The old
  compose file contained placeholder keys, which turned S3 on with fake credentials
  and broke every upload. Development should never touch the real bucket either.

`STORAGES` is the Django 4.2+ setting; `DEFAULT_FILE_STORAGE` was removed in 5.1.

## Startup order in Docker
`backend/docker-entrypoint.sh` runs before the server:
1. `migrate --noinput`
2. `seed_demo` if `SEED_DEMO=true`
3. `exec "$@"`: replaces the shell with the real command (runserver), so it
   receives stop signals directly.

Previously compose's `command:` overrode the Dockerfile's `CMD`, which was the only
place `migrate` ran, so tables were never created. The Postgres service has a
`pg_isready` healthcheck and the backend waits for `service_healthy`. Without it,
`migrate` can run while Postgres is still initialising and fail with
"connection refused".

## Demo data (`python manage.py seed_demo`)
| User | Role | Notes |
|---|---|---|
| `demo_admin` | staff superuser | Django admin at `/admin/`, can call `assign_client` |
| `demo_accountant` | accountant | assigned to `demo_client` only |
| `demo_client` | client | ~18 months: 2 revenue + 3 expense invoices/month, revenue trending up, plus 2 outliers (a 7,800 expense, a 14,500 revenue) for Task 3 |
| `demo_client2` | client | 6 months, *not* assigned: shows the accountant cannot see it |

Password: `DEMO_PASSWORD` env var, default `Demo-pass-2026` (local development only).

- **Deterministic:** `random.Random(42)`, so the same data every run, which keeps
  the anomaly/forecast results reproducible.
- **Idempotent:** if demo users exist it does nothing; `--reset` recreates them. That is
  why it is safe to run on every container start.
- **Guarded:** refuses with `DEBUG=False` unless `--force`.
- Each invoice gets a tiny but *valid* PDF built by hand (`placeholder_pdf`): a PDF is
  numbered objects plus an `xref` table of byte offsets, which the function computes.
