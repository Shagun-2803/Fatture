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

## Quick start (Docker)

```bash
cp .env.example .env        # optional for Docker; required for running without it
docker compose up --build
```

Open http://localhost:3000 and sign in as `demo_client`, `demo_client2` or
`demo_accountant` (password `Demo-pass-2026`, local demo data only).
Django admin: http://localhost:8000/admin/ as `demo_admin`.

Run the backend tests: `docker compose exec backend pytest` (or locally: `cd backend && python -m pytest`)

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