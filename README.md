# ERP.APsolutions — Enterprise Resource Planning SaaS

A full-stack, multi-company, double-entry **Enterprise Resource Planning (ERP)** SaaS web application built with **React + Vite + Tailwind CSS v4** on the frontend and **Python + FastAPI + SQLAlchemy 2.x + MySQL 8+ / MariaDB** on the backend.

Reference: `https://ERP.APsolutions.in/`

## Technology Stack

- **Frontend:** React 19, Vite, JavaScript (ES6+), Tailwind CSS v4, React Router DOM, Axios, React Hook Form, Zod, Zustand, TanStack Table, Recharts, Framer Motion, AOS, Lucide React, Day.js, React Hot Toast
- **Backend:** Python 3.11+, FastAPI, Uvicorn, SQLAlchemy 2.x, Alembic, PyMySQL, Pydantic v2, PyJWT, Argon2 (`argon2-cffi`), SlowAPI, ReportLab, OpenPyXL, `python-barcode`
- **Database:** MySQL 8+ / MariaDB (`utf8mb4_unicode_ci`, 67 normalized relational tables)
- **Testing & QA:** Pytest, HTTPX, Vitest, React Testing Library, Playwright
- **CI/CD & Cloud:** GitHub Actions ([ci.yml](.github/workflows/ci.yml), [deploy.yml](.github/workflows/deploy.yml)), Vercel ([frontend/vercel.json](frontend/vercel.json)), Render ([render.yaml](render.yaml)) / Railway ([backend/Dockerfile](backend/Dockerfile)), Managed Cloud MySQL

## Key Implemented Modules

1. **Authentication & RBAC:** JWT access + refresh session rotation, Argon2id hashing, brute-force lockout, password reset, login activity logs, 10 roles & granular permissions (`view`, `create`, `edit`, `delete`, `approve`, `export`, `print`).
2. **Real-Time SQL Dashboard:** 12 live KPIs, 7 date presets, monthly revenue/purchases/P&L series, department performance, top products, recent activity/transactions.
3. **Master Modules:** Multi-company isolation, Customers (credit limits, ledgers, Excel export), Suppliers (terms, payables, ledgers), Products (categories, units, HSN/GST, Code128 SVG barcodes).
4. **Multi-Warehouse Inventory:** Stock In/Out, Warehouse Transfers, Stock Adjustments, Weighted Average Cost (WAC), Batch & Expiry tracking, automated low-stock notifications.
5. **Purchases & Sales (GST + PDF):** Purchase Requisition → PO → GRN → Purchase Bill → Return → Supplier Payment; Quotation → Sales Order → Delivery Challan → GST Invoice (PDF) → Sales Return → Customer Receipt.
6. **Double-Entry Accounting:** Chart of Accounts, balanced Journal/Payment/Receipt/Contra Vouchers, reversals, General Ledger, Cash/Bank Books, Bank Reconciliation, Trial Balance, Profit & Loss, Balance Sheet, Cash Flow.
7. **Expense Management:** Categories, approvals, receipt attachments (`PNG`/`JPEG`/`WebP`/`PDF`), recurring generation, GL expense & Input GST posting, trends.
8. **HRM & Attendance Payroll:** Departments, Designations, Shifts, Employees, Attendance & Overtime, Leave approvals, Performance reviews, Salary Structures, Attendance/LOP-prorated Payroll runs, two-stage GL postings, ReportLab Salary Payslip PDFs.
9. **BI Reports & Analytics:** 10 module reports (`sales`, `purchases`, `inventory`, `customers`, `suppliers`, `accounting`, `expenses`, `hr`, `payroll`, `profitability`) with Recharts Bar/Line/Area/Pie/Donut charts and `.xlsx`/`.csv`/`.pdf`/Print exports.
10. **Notification Center & System Settings:** Live scanner across stock/overdue/payables/approvals, grouped Tax/Invoice/Currency/SMTP/Security settings, Financial Years, Company JSON Snapshot Backups, and Audit Logs.

## Quick Start (Local Development)

### One-Command Local Launch (Windows — Recommended)
Run the repository launcher so **XAMPP MySQL**, **FastAPI (`127.0.0.1:8000`)**, and **Vite (`localhost:5173`)** start as standalone local processes without tying up any editor or agent background tasks:

```powershell
# Double-click start-local.bat, or run in PowerShell:
.\start-local.ps1

# Start without opening a browser tab, or restart running local servers:
.\start-local.ps1 -NoBrowser
.\start-local.ps1 -Restart

# Stop local FastAPI & Vite servers cleanly (double-click stop-local.bat or run):
.\stop-local.ps1
```
Logs and PID files are stored locally under `.local-run/` (gitignored).

```powershell
# Optional: Seed the full All-Gujarat dataset (26 customers, 16 suppliers, 24 products, 8 hubs, purchases, sales & billing)
cd backend; .\.venv\Scripts\python.exe -m app.core.seed_gujarat
```

### 1. Database Setup (Manual)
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
python -m app.core.seed
uvicorn app.main:app --reload --port 8000
```
Interactive API Swagger UI: `http://127.0.0.1:8000/docs`

### 3. Frontend Setup
```powershell
cd frontend
npm install
copy .env.example .env
npm run dev
```

## Running Tests

```powershell
# Backend (21 Pytest specs: auth, RBAC, accounting, trade, HR/payroll, BI reports, 12-step E2E, OpenAPI contracts)
cd backend; .\.venv\Scripts\python.exe -m pytest -v

# Frontend Unit & Component Suite (14 Vitest files / 19 tests)
cd frontend; npm test

# Frontend E2E Browser Suite (Playwright)
cd frontend; npm run test:e2e
```

## Documentation
- [System Architecture & ER Blueprint](docs/ARCHITECTURE.md)
- [Cloud Deployment & CI/CD Guide](docs/DEPLOYMENT.md)
