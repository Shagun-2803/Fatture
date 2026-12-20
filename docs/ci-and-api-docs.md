# Task 5: CI, API docs and run instructions

**Files:** `.github/workflows/ci.yml`, `backend/config/settings.py` (`SPECTACULAR_SETTINGS`),
`backend/config/urls.py`, `backend/invoices/views.py` (schema annotations),
`backend/tests/test_api_docs.py` (6 tests), `README.md` (Architecture, How to run), `.env.example`

## Continuous integration (GitHub Actions)
Two independent jobs run on every push and pull request, so a failure says straight away
which half broke:

| Job | Steps | Why |
|---|---|---|
| **backend** | `manage.py check` → `makemigrations --check` → `pytest --cov` | The tests run against a real **PostgreSQL 15** service container, not SQLite, because production uses Postgres. `makemigrations --check` fails if a model changed without a migration. |
| **frontend** | `npm ci` → `npm run lint` (zero warnings) → Jest → `npm run build` | `npm ci` installs exactly what `package-lock.json` says. With `CI=true`, Create React App treats every warning as a build error. |

**Versions match the Docker images** (Python 3.12, Node 22, Postgres 15), so CI tests what
`docker compose` runs. `concurrency` cancels an older run when a newer commit is pushed to
the same branch, and `permissions: contents: read` gives the workflow's token the least access it needs.

### What running the steps locally caught before the first push
1. **The production storage guard.** The CI job uses `DEBUG=False` to test with production
   settings. The guard from Task 1 then refused to start, because there are no S3 credentials.
   That's correct behaviour, so CI sets `USE_LOCAL_STORAGE=true` instead of weakening the guard.
2. **A too-short JWT key.** My first CI `SECRET_KEY` was 20 bytes. PyJWT warns below 32 bytes
   for HS256, because an HMAC key shorter than the hash output makes brute-forcing easier.
3. **A build warning.** The only frontend warning (`react-hooks/exhaustive-deps` in
   upstream `AuthContext.js`) would have failed the CI build. The lint rule's suggested fix,
   adding `fetchUserProfile` to the dependencies, would introduce a bug. That function reaches
   `navigate`, which gets a new identity on every route change under `<BrowserRouter>`, so the
   profile would be re-fetched after every click. The effect is deliberately mount-only, so
   the fix is a documented `eslint-disable-next-line`.

The secrets in the workflow (`postgres`/`postgres`, `ci-only-not-a-secret...`) are
throwaway values for a database that exists only for the length of the job. Real
deployment secrets would go in GitHub's encrypted Secrets, not in the file.

## API documentation (drf-spectacular)
- `/api/schema/`: the OpenAPI 3 description of every endpoint, generated from the code (serializers, viewsets, URL patterns).
- `/api/docs/`: Swagger UI for that schema. Click **Authorize**, paste an `access` token from `POST /api/token/`, then try any endpoint.

**Why the docs are public but the API isn't.** The schema lists endpoints and field names,
which anyone could also read in this public repository. Every endpoint it describes still
returns 401 without a token, and a test checks exactly that. If an API's shape were
sensitive, the fix would be `SERVE_PERMISSIONS = IsAdminUser`.

**Making the code describe itself.** The first schema generation reported 5 kinds of warnings:
- `get_queryset()` used `request.user.is_accountant`. The generator inspects views with an anonymous
  user, so it crashed, and the generator couldn't tell which model the view served. The views now return
  `Model.objects.none()` when `swagger_fake_view` is set, which is only during schema generation.
- Path ids had no type, so they were documented as strings. They are now declared as integers.
- `get_file_url()` had no return type. It now has a `-> str | None` hint.
- The custom actions (`anomalies`, `forecast`, `summary`, `add_comment`) would have been
  documented as returning an Invoice, which is wrong. Each now has `@extend_schema` with its
  query parameters (typed, with enums and descriptions), its 400 response, and either a real
  response serializer (`summary`) or a description of the JSON shape that links to the doc.

`test_schema_generates_without_warnings` runs the generator with `--validate --fail-on-warn`.
I checked that the test can fail: disabling the `swagger_fake_view` guard makes it fail.
A future `@action` added without annotations will break CI instead of silently producing wrong docs.

## README: architecture and How to run
- **Mermaid diagram:** React (pages, panels, AuthContext) → dev proxy → Django (JWT, users, invoices, analytics, docs) → Postgres/SQLite and local disk/S3. The paragraph under it states the access-control rule everything relies on: visibility is enforced in querysets (404), and actions on visible rows the role may not perform return 403.
- **How to run** was tested by following it from a **fresh clone** in a scratch folder, in PowerShell: venv on Python 3.12, `pip install`, `migrate`, `seed_demo` (4 users, 104 invoices), 167 tests passing, `npm ci`, lint, `npm start`, and logging in as `demo_accountant` with both dashboard panels showing.
  Two README fixes came out of that:
  - **A fresh clone needed PostgreSQL.** With no `DATABASE_URL`, settings fall back to Postgres on localhost. `.env.example` now defaults to a SQLite file. `docker compose` is unaffected: it doesn't read `.env`, and `load_dotenv` never overrides a variable that's already set.
  - **The wrong "ready" line.** The first dev compile prints a harmless webpack warning, so "wait for `Compiled successfully!`" was wrong. The README now says to wait for `webpack compiled`.

## Not verified here
- **Docker:** this machine has no Docker, so `docker compose up --build` was never run.
- **The workflow on GitHub:** every step's command was run locally with the workflow's environment variables, but on SQLite, not the Postgres 15 service. The first real run happens when the branch is pushed.
- **The Mermaid diagram:** it was not rendered locally. It will render (or show an error) on the GitHub README page after the push.
