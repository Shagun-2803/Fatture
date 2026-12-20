# Phase 0: making the upstream scaffold boot

## What I found
The upstream repository (blackms/Fatture, commit `d8d94dd`) contains source
files for models, serializers, views and React pages, but it had never been run:

| Problem | Effect |
|---|---|
| No `manage.py`, `wsgi.py`, `asgi.py`, `apps.py`, migrations | Django could not start or create tables |
| `requirements.txt` at repo root, Dockerfile builds from `./backend` | Docker image could not build |
| No `package.json`, `public/index.html`, `src/index.js`; `Profile.js` empty | React app could not install or mount |
| `Q` / `Count` used without import | `NameError` on `/api/users/...` and `/api/invoices/summary/` |
| Router registered `users` under `api/users/` (same for invoices) | Real URLs were `/api/users/users/`; the frontend called `/api/users/` and got 404 |
| `DEBUG = os.getenv('DEBUG') == 'True'`, compose passes `DEBUG=1` | DEBUG silently off in Docker |
| Compose sets `DATABASE_URL`, settings only read `POSTGRES_HOST` (default `localhost`) | Backend container tried to reach Postgres on itself |
| `AuthProvider` (uses `useNavigate`) rendered outside `<Router>`; `{ theme }` named import of a default export | React crashed on first render |

## What I changed (one commit each)
1. `.gitattributes` forcing LF, `.gitignore` additions, `.env.example`.
2. Django 5.2 LTS / Python 3.12, `requirements.txt` moved into `backend/`.
   Django 5.1 removed `DEFAULT_FILE_STORAGE`, so the S3 switch moved to `STORAGES`.
3. Entry points, `AppConfig`s, admin registration, initial migrations.
4. Missing imports.
5. `SimpleRouter` with an empty prefix in each app's `urls.py`.
   `comments` is registered before the invoice viewset so `/api/invoices/comments/`
   is not swallowed by the `/api/invoices/<pk>/` pattern (Django tries URL
   patterns in order and stops at the first match).
6. `env_bool()` for DEBUG; `DATABASE_URL` parsed with `dj-database-url`, `POSTGRES_*` kept as fallback.
7. Frontend `package.json` (versions chosen to match the existing imports, e.g.
   `@mui/x-date-pickers` v5 because the code uses the v5-only `renderInput` prop),
   `setupProxy.js`, and the two render crashes.

## Why a dev proxy instead of CORS
`src/setupProxy.js` makes the React dev server forward `/api` and `/media` to Django.
The browser sees a single origin (`localhost:3000`), so the existing relative URLs
(`axios.get('/api/invoices/')`) work unchanged and no CORS preflight is involved.
In Docker the target is `http://backend:8000` (the compose service name, resolved
by Docker's internal DNS).

## Why LF line endings matter here
On Windows, git checks files out with CRLF by default. The backend folder is
bind-mounted into a Linux container, where a shell script ending in `\r\n` fails
with `/bin/sh^M: not found`. `* text=auto eol=lf` keeps LF in the working tree too.
