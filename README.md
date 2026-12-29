# ERP.APsolutions — Enterprise Resource Planning SaaS

A full-stack, multi-company, double-entry **Enterprise Resource Planning (ERP)** SaaS web application built with **React + Vite + Tailwind CSS v4** on the frontend and **Python + FastAPI + SQLAlchemy 2.x + MySQL 8+ / MariaDB** on the backend.

Reference: `https://ERP.APsolutions.in/`

## Technology Stack

- **Frontend:** React, Vite, JavaScript (ES6+), Tailwind CSS v4, React Router DOM, Axios, React Hook Form, Zod, Zustand, TanStack Table, Recharts, Framer Motion, AOS, Lucide React, Day.js, React Hot Toast
- **Backend:** Python 3.11+, FastAPI, Uvicorn, SQLAlchemy 2.x, Alembic, PyMySQL, Pydantic v2, PyJWT, Argon2 (`argon2-cffi`), SlowAPI, ReportLab, OpenPyXL
- **Database:** MySQL 8+ (local XAMPP MariaDB 10.4+ compatible with `utf8mb4_unicode_ci`)
- **Testing:** Pytest, HTTPX, Vitest, React Testing Library, Playwright
- **CI/CD & Cloud:** GitHub Actions, Vercel (Frontend), Render/Railway (Backend), Managed Cloud MySQL

## Repository Structure

```text
ERP.APSolutions_Enterprise/
├── .github/workflows/       # CI/CD workflows
├── backend/                 # FastAPI modular backend, Alembic migrations, Pytest suite
├── frontend/                # React + Vite + Tailwind CSS v4 SPA & Vitest suite
├── docs/                    # Architecture, ER blueprint, API, and deployment guides
├── .gitignore
└── README.md
```

## Quick Start (Local Development)

### 1. Database Setup
Create the database in MySQL / MariaDB (`utf8mb4_unicode_ci`):
```sql
CREATE DATABASE IF NOT EXISTS erp_apsolutions
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;
```

### 2. Backend Setup
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

### 3. Frontend Setup
```powershell
cd frontend
npm install
copy .env.example .env
npm run dev
```

## Documentation
- [System Architecture & ER Blueprint](docs/ARCHITECTURE.md)
