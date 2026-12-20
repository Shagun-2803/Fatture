# Fatture: portfolio fork

> **Based on [blackms/Fatture](https://github.com/blackms/Fatture)** by Alessio Rocchi.
> The upstream commits are preserved unchanged in this repository's history; every
> commit after `d8d94dd` was added in this fork (developed with AI assistance, credited
> in the commit trailers).
>
> **License note:** the upstream README states the project is MIT-licensed, but the
> repository ships no LICENSE file. See [docs/license-note.md](docs/license-note.md).

## What I added

The upstream code was an **incomplete scaffold that could not run**: it had no
`manage.py`, migrations, or frontend `package.json`, and several import, routing and
configuration errors. Changes in this fork:

**Making it run (Phase 0)** ([docs/phase0-boot.md](docs/phase0-boot.md))
- Added the missing Django entry points, app configs, admin and initial migrations.
- Upgraded to Django 5.2 LTS on Python 3.12 and moved `requirements.txt` to where the Dockerfile expects it.
- Added the missing React files (`package.json`, `index.html`, `index.js`, a dev proxy, the empty Profile page).
- Fixed `NameError` crashes (missing `Q`/`Count` imports), doubled API prefixes (`/api/users/users/`), React render crashes, and the `DEBUG`/`DATABASE_URL` mismatch between docker-compose and settings.

**Security and permission fixes, each with a test written first** ([docs/auth-permission-fixes.md](docs/auth-permission-fixes.md))
- Sign-up no longer requires being logged in.
- Sign-up can no longer create accountant accounts.
- Client-to-accountant assignment works and is restricted to administrators.
- Clients can no longer mark their own invoices as reviewed/processed.
- Invoices uploaded by an accountant are stored under the chosen (assigned) client.
- The frontend actually uploads the invoice file (multipart form data).

**Run locally without AWS (Task 1)** ([docs/local-storage-and-seed.md](docs/local-storage-and-seed.md))
- Uploads go to local disk when `DEBUG=True` or `USE_LOCAL_STORAGE=true`; S3 only in production, which fails fast if AWS is not configured.
- `docker compose up --build` applies migrations and seeds demo data; Postgres healthcheck.
- `seed_demo` management command: demo admin, accountant, two clients and ~100 invoices.

**Tests (Task 2)** ([docs/testing.md](docs/testing.md))
- 102 pytest-django tests, 96% coverage: real JWT flows, invoice CRUD and validation, and a client/accountant permission matrix.
- The tests found five more bugs, each fixed test-first: a client could edit or delete their accountant's account; the comments endpoint crashed on create and let clients rewrite accountants' notes; accountants could delete clients' invoices; invoices were accepted without supplier/customer names; the user list paginated unstably.

**Anomaly detection (Task 3)** ([docs/anomaly-detection.md](docs/anomaly-detection.md))
- `GET /api/invoices/anomalies/`: flags unusual invoice amounts per client and invoice type.
- Implemented from scratch in `backend/core/anomaly.py` (standard library only): robust z-score (median/MAD) and Tukey's IQR rule, each normalised by its threshold and averaged into one score (≈ 3σ cut-off for normal data). Handles small groups, MAD = 0, IQR = 0 and tightly clustered amounts.
- Dashboard panel listing flagged invoices with a severity and a plain-language reason.

**Cash-flow forecast (Task 4)** ([docs/cash-flow-forecast.md](docs/cash-flow-forecast.md))
- `GET /api/invoices/forecast/`: monthly revenue, expenses and net cash flow for the next 1–12 months (default 3) per client.
- Least-squares linear trend written from the closed-form formulas with numpy (`backend/core/forecast.py`), approximate 95% prediction intervals, and one-off invoices (strong Task 3 anomalies) left out of the fit.
- Rolling-origin backtest reporting MAE, RMSE and skill against a naive "same as last month" baseline; on the demo data the trend wins by 18% (revenue) and 25% (expenses).
- Dashboard chart with the forecast, its 95% band and a plain-language backtest summary.

**CI and documentation (Task 5)** ([docs/ci-and-api-docs.md](docs/ci-and-api-docs.md))
- GitHub Actions on every push and pull request: backend checks, migrations check and tests on a real PostgreSQL 15; frontend lint (zero warnings), Jest tests and production build.
- OpenAPI 3 schema and Swagger UI (drf-spectacular) at `/api/schema/` and `/api/docs/`, generated without warnings and guarded by a test.
- Architecture diagram and the run instructions below, tested by following them from a fresh clone (which led to two fixes: SQLite by default in `.env.example`, and the correct "ready" line).

## Architecture

```mermaid
flowchart LR
    Browser["Browser"]

    subgraph Frontend["React 18 + MUI (port 3000)"]
        Pages["Pages: Dashboard, Invoices, Profile"]
        Panels["ForecastPanel, AnomalyPanel (Chart.js)"]
        Auth["AuthContext: JWT in localStorage"]
    end

    subgraph Backend["Django 5.2 + DRF (port 8000)"]
        JWT["/api/token/ (SimpleJWT)"]
        Users["users app: accounts, roles, client assignment"]
        Invoices["invoices app: CRUD, comments, summary"]
        Analytics["core/anomaly.py, core/forecast.py"]
        Docs["/api/schema/, /api/docs/ (drf-spectacular)"]
    end

    DB[("PostgreSQL, or SQLite locally")]
    Files[("Uploaded files: local disk in dev, S3 in production")]

    Browser --> Frontend
    Frontend -- "/api, /media (dev proxy)" --> Backend
    Invoices -- "anomalies/, forecast/" --> Analytics
    Users --> DB
    Invoices --> DB
    Invoices --> Files
```

Every request carries a JWT. Visibility is enforced in each view's queryset: a client sees
only their own invoices, an accountant only their assigned clients'. Anything else returns 404,
and actions on visible rows that the role may not perform return 403. The two analytics
endpoints reuse that same queryset, so they can never compute over invoices the user cannot see.

## How to run

The demo users are `demo_client`, `demo_client2`, `demo_accountant` and `demo_admin`
(Django admin). All use the password `Demo-pass-2026`. These accounts exist only in the
local demo data.

### Option A: Docker

```bash
docker compose up --build
```

This starts PostgreSQL, applies the migrations, creates the demo data and starts both
servers. Wait for the frontend's `webpack compiled` line, then open
http://localhost:3000. (On the first start webpack may add a warning that `bundle.js` is
"written outside of output.path". It comes from Create React App's dev config, not from this
code, and is harmless; `npm run build` is warning-free.) Run the backend tests in the container with
`docker compose exec backend pytest`.

### Option B: without Docker (Python 3.12 and Node 22)

Backend, in one terminal, from the repository root (Windows PowerShell shown; on
macOS/Linux use `python3.12` and `.venv/bin/python`):

```powershell
Copy-Item .env.example .env
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r backend\requirements-dev.txt
cd backend
..\.venv\Scripts\python manage.py migrate
..\.venv\Scripts\python manage.py seed_demo
..\.venv\Scripts\python manage.py runserver
```

`seed_demo` should report 4 users and 104 invoices. `.env` uses SQLite and local file
storage, so nothing else needs installing.

Frontend, in a second terminal:

```powershell
cd frontend
npm ci
npm start
```

When the terminal shows `webpack compiled`, open http://localhost:3000 (the same harmless
first-start warning may appear). The dev server forwards `/api` and `/media` to port 8000.

### Tests, lint and API docs

| What | Command | Expected |
|---|---|---|
| Backend tests | `cd backend` then `..\.venv\Scripts\python -m pytest` | `167 passed` |
| Frontend tests | `cd frontend` then `npx react-scripts test --watchAll=false` | `17 passed` |
| Frontend lint | `cd frontend` then `npm run lint` | no output |
| API docs | open http://localhost:8000/api/docs/ | Swagger UI; click **Authorize** and paste an `access` token from `POST /api/token/` |

---

*The original upstream README follows unchanged.*

# 📊 Client-Accountant Invoice Management System

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python](https://img.shields.io/badge/Python-3.11-blue.svg)](https://www.python.org/downloads/)
[![Django](https://img.shields.io/badge/Django-5.0.2-green.svg)](https://www.djangoproject.com/)
[![React](https://img.shields.io/badge/React-18.0-blue.svg)](https://reactjs.org/)
[![Docker](https://img.shields.io/badge/Docker-🐳-blue.svg)](https://www.docker.com/)

A modern, secure web application for managing invoices between clients and accountants. Built with Django and React. 🚀

## ✨ Features

- 🔐 Secure authentication for clients and accountants
- 📄 Invoice upload and management
- 📊 Interactive dashboard views
- 💰 Expense and revenue tracking
- 🗄️ Document storage and retrieval
- 👥 Role-based access control

## 🛠️ Tech Stack

- 🐍 **Backend**: Python/Django
- ⚛️ **Frontend**: React
- 🐘 **Database**: PostgreSQL
- ☁️ **File Storage**: AWS S3
- 🔑 **Authentication**: JWT

## 📁 Project Structure

```
fatture/
├── backend/           # Django backend
│   ├── api/          # REST API endpoints
│   ├── core/         # Core functionality
│   └── users/        # User management
├── frontend/         # React frontend
│   ├── src/
│   │   ├── components/
│   │   ├── pages/
│   │   └── services/
│   └── public/
└── docker/           # Docker configuration
```

## 🚀 Setup Instructions

1. 📥 Clone the repository
2. ⚙️ Set up environment variables
3. 📦 Install dependencies
4. 🔄 Run migrations
5. 🎯 Start the development servers

### 🐍 Backend Setup

```bash
cd backend
python -m venv venv
source venv/bin/activate  # or `venv\Scripts\activate` on Windows
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

### ⚛️ Frontend Setup

```bash
cd frontend
npm install
npm start
```

## 🔧 Environment Variables

Create a `.env` file in the backend directory with:

```env
DEBUG=True
SECRET_KEY=your-secret-key
DATABASE_URL=postgres://user:password@localhost:5432/fatture
AWS_ACCESS_KEY_ID=your-aws-key
AWS_SECRET_ACCESS_KEY=your-aws-secret
AWS_STORAGE_BUCKET_NAME=your-bucket-name
```

## 🐳 Docker Support

The application can be run using Docker Compose:

```bash
docker-compose up --build
```

This will start:
- 🐘 PostgreSQL database
- 🐍 Django backend
- ⚛️ React frontend

## 🤝 Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

## 📝 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## 🙏 Acknowledgments

- Material-UI for the beautiful React components
- Django REST framework for the powerful API tools
- All our contributors and users 