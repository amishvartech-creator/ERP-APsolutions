# ERP.APsolutions — Step 1: Complete System Architecture & Database Blueprint

> [!NOTE]
> **Phase Status:** Step 1 of 22 (Requirements Analysis, System Architecture, Database Relationship Design, Module Dependencies, and Development Roadmap).
> Grounded against local environment inspection (`e:\Project\ERP.APSolutions_Enterprise`).

---

## 1. Environment & Stack Readiness Audit

Based on direct workspace and toolchain inspection:

| Component | Target Requirement | Observed Local Status | Architectural Decision |
| :--- | :--- | :--- | :--- |
| **Workspace** | `e:\Project\ERP.APSolutions_Enterprise` | Empty directory (ready for Step 2 init) | Monorepo structure: `backend/`, `frontend/`, `docs/`, `.github/` |
| **Git** | Git & GitHub (`ERP-APsolutions`) | `git 2.56.1` configured (`amishvartech-creator`), `gh` CLI absent | Initialize local repo in Step 2; link remote URL or PAT when ready |
| **Python / Backend** | Python 3.11+ / FastAPI / SQLAlchemy 2.x | `Python 3.14.7`, `pip 26.3` installed | Use venv `.venv`; verify wheel builds for `argon2-cffi`, `pymysql`, `reportlab`, `openpyxl` in Step 4 |
| **Node / Frontend** | React + Vite + Tailwind CSS v4 | `Node v26.14.0`, `npm 12.2.3` installed (`pnpm` absent) | Use `npm` with `package-lock.json` for deterministic builds & CI |
| **Database** | MySQL 8+ | XAMPP `MariaDB 10.4.32` running on `127.0.0.1:3306` + MySQL Workbench 8.0 CE | Configure SQLAlchemy 2.x + Alembic (`mysql+pymysql://`, `utf8mb4_unicode_ci`) compatible with both local XAMPP MariaDB 10.4 and Cloud MySQL 8+ |
| **Cloud / CLI** | Vercel (FE) + Render/Railway (BE) + Cloud MySQL | `vercel` CLI not in PATH; `docker` absent; `vercel-plugin_vercel` MCP available (unauthenticated) | Build production Docker/Procfile/Vercel configs early; connect cloud accounts in Step 21 |

---

## 2. High-Level System Architecture

`ERP.APsolutions` follows a **Multi-Tenant Modular Monolith** with strict separation between presentation, API routing, domain services (where transactional invariants live), and SQLAlchemy data repositories.

```mermaid
flowchart TB
    subgraph Client["Frontend Layer (React 19/18 + Vite + Tailwind CSS v4)"]
        UI["Enterprise UI Shell (Sidebar, Topbar, Dark/Light Theme)"]
        State["Zustand Stores (Auth, Active Company, UI, Notifications)"]
        Forms["React Hook Form + Zod Validation + TanStack Table"]
        Charts["Recharts Analytics + Report Export"]
        HTTP["Axios Client (JWT Interceptor + X-Company-ID + Refresh Queue)"]
    end

    subgraph Security["API Edge & Middleware (FastAPI / Uvicorn)"]
        CORS["Strict CORS & Security Headers"]
        RL["SlowAPI Rate Limiter"]
        AuthMW["JWT Bearer Verification + Session Check"]
        TenantMW["Company Isolation Resolver (X-Company-ID)"]
        RBAC["Permission Guard (Module x Action)"]
    end

    subgraph Domain["Backend Service Layer (/api/v1)"]
        CoreSvc["Auth, Users, Companies, RBAC, Settings, Audit"]
        PartySvc["Customers & Suppliers + Party Ledgers"]
        InvSvc["Products, Warehouses, Batches, Stock Movements"]
        ProcSvc["Purchase Requisition -> PO -> GRN -> Bill -> Payment"]
        SalesSvc["Quotation -> SO -> Challan -> Invoice -> Receipt"]
        FinSvc["Double-Entry Accounting, GST Engine, Financial Reports"]
        ExpSvc["Expenses, Recurring Rules & Approvals"]
        HRSvc["Employees, Attendance, Leaves, Payroll & Payslips"]
        BISvc["Real-Time Dashboard, Analytics, Excel/PDF Export"]
    end

    subgraph Data["Persistence & Artifacts"]
        MySQL[("MySQL 8+ InnoDB (utf8mb4_unicode_ci)")]
        Files["Secure File Storage (Logos, Avatars, Attachments, PDFs)"]
        Jobs["Background Workers (Overdue Checks, Low Stock Alerts, Recurring Expenses)"]
    end

    Client -->|"HTTPS / JSON + Bearer JWT"| Security
    Security --> Domain
    Domain -->|"ACID Transactions (SELECT FOR UPDATE)"| MySQL
    Domain --> Files
    Jobs --> MySQL
```

### Architectural Principles
1. **Multi-Company Data Isolation:** Every business entity table contains `company_id` indexed as `(company_id, ...)`. Every repository query requires `company_id` derived from the verified `X-Company-ID` header (checked against `user_roles` for non-super-admins).
2. **Financial Precision:** All monetary columns use `DECIMAL(15, 2)` and quantities use `DECIMAL(15, 4)` — never IEEE-754 floats.
3. **ACID Transactional Workflows:** Inventory movements, document numbering (`document_sequences` row lock), party balance updates, and balanced `journal_entries` execute inside one database transaction (`with db.begin():`). Any failure rolls back the entire business event.
4. **Soft Delete vs Ledger Immutability:** Master records (`customers`, `suppliers`, `products`, `employees`, `users`, `companies`) support `deleted_at` soft delete when unreferenced. Posted `journal_entries`, `invoices`, and `inventory_transactions` are **immutable** — corrections happen via reversal/return/credit/debit notes for complete auditability.

---

## 3. Core Technology Stack & Libraries

### 3.1 Frontend (`frontend/`)
- **Core:** React, Vite, JavaScript ES6+, React Router DOM
- **Styling & Motion:** Tailwind CSS v4, Framer Motion (route/modal/card transitions), AOS (scroll animations on landing/analytics sections), Lucide React Icons
- **State & Networking:** Zustand (`authStore`, `companyStore`, `themeStore`, `notificationStore`), Axios (automatic silent refresh token rotation on `401`)
- **Forms, Tables & Viz:** React Hook Form + Zod (`@hookform/resolvers`), TanStack Table v8 (server/client sorting, filtering, pagination, column visibility), Recharts, Day.js, React Hot Toast

### 3.2 Backend (`backend/`)
- **Core:** FastAPI, Uvicorn, Pydantic v2, Pydantic-Settings, SQLAlchemy 2.x (declarative `Mapped` types), Alembic, PyMySQL + Cryptography
- **Security:** `PyJWT` (access + refresh tokens), `argon2-cffi` (Argon2id hashing), `slowapi` (rate limiting), `python-multipart`
- **Documents & BI:** `reportlab` (pure-Python GST Tax Invoices, Salary Payslips, Financial PDFs), `openpyxl` (Excel import/export), `python-barcode` + `pillow` (SKU barcodes), `pytest` + `httpx`

---

## 4. Multi-Tenant RBAC & Security Design

### 4.1 Ten Standard Roles & Permission Matrix
Every permission uses the canonical format `<module>:<action>` across 7 actions: `view`, `create`, `edit`, `delete`, `approve`, `export`, `print`.

| Role | Scope Summary |
| :--- | :--- |
| **1. Super Admin** | Platform & multi-company creation, global settings, all modules, all 7 actions across assigned/all companies |
| **2. Admin** | Full access within assigned company (`users`, `roles`, `settings`, `audit_logs`, all operational & financial modules) |
| **3. Manager** | Operational oversight across Sales, Purchase, Inventory, Expenses, HR, Reports; carries `approve` rights |
| **4. Accountant** | Full Accounting, Expenses, Invoices/Bills posting, Payments, Payroll financial posting, Tax/Financial Reports & Export |
| **5. Sales Executive** | Customers, Quotations, Sales Orders, Delivery Challans, Sales Invoices, Sales Returns, Receipts (`view/create/edit/print/export`) |
| **6. Purchase Executive** | Suppliers, Purchase Requisitions, POs, GRNs, Purchase Invoices, Returns, Supplier Payments (`view/create/edit/print/export`) |
| **7. Inventory Manager** | Products, Categories, Units, Warehouses, Stock In/Out/Transfer/Adjustment, Batches, Low Stock Alerts (`view/create/edit/approve`) |
| **8. HR Manager** | Departments, Designations, Shifts, Employees, Attendance, Leave Approval, Payroll Processing, HR Reports |
| **9. Employee** | Self-service Dashboard summary, own Attendance, own Leave Requests, own Payslips, Profile |
| **10. Viewer** | Read-only `view` (and optional `export`/`print`) across permitted operational dashboards & reports; zero write/delete/approve |

### 4.2 Authentication & Session Lifecycle
- **Login:** Verifies Argon2id hash -> checks `is_active` and brute-force lockout (`failed_login_attempts`, `locked_until`) -> records `login_activities` -> creates row in `user_sessions` (hashed refresh token, IP, UA, expiry) -> returns short-lived Access JWT (15m) + Refresh JWT (7d).
- **Refresh Rotation:** Rotating refresh token revokes old session hash and issues new pair; reuse of a revoked refresh token invalidates the session family.
- **Password Reset:** Cryptographically random token stored SHA-256 hashed in `password_reset_tokens` (15m expiry, single-use).

---

## 5. Normalized MySQL 8+ Database Architecture (56 Tables)

All 33 core tables requested in Phase 5 are included alongside normalized child/workflow tables required by Phase 4 modules.

```mermaid
erDiagram
    companies ||--o{ financial_years : "has"
    companies ||--o{ user_roles : "scopes"
    users ||--o{ user_roles : "assigned"
    roles ||--o{ user_roles : "granted"
    roles ||--o{ role_permissions : "contains"
    permissions ||--o{ role_permissions : "linked"
    users ||--o{ user_sessions : "owns"
    users ||--o{ login_activities : "logs"

    companies ||--o{ customers : "owns"
    companies ||--o{ suppliers : "owns"
    companies ||--o{ product_categories : "owns"
    companies ||--o{ units : "owns"
    companies ||--o{ warehouses : "owns"
    companies ||--o{ products : "owns"
    product_categories ||--o{ products : "categorizes"
    units ||--o{ products : "measures"
    products ||--o{ warehouse_stocks : "stocked_in"
    warehouses ||--o{ warehouse_stocks : "stores"
    products ||--o{ product_batches : "batched"
    products ||--o{ inventory_transactions : "tracks"

    suppliers ||--o{ purchase_orders : "supplies"
    purchase_orders ||--o{ purchase_items : "contains"
    purchase_orders ||--o{ goods_receipts : "receives"
    goods_receipts ||--o{ goods_receipt_items : "details"
    suppliers ||--o{ purchase_invoices : "bills"

    customers ||--o{ sales_orders : "orders"
    sales_orders ||--o{ sales_items : "contains"
    customers ||--o{ invoices : "billed_to"
    sales_orders ||--o{ invoices : "generates"
    invoices ||--o{ invoice_items : "contains"
    invoices ||--o{ payments : "settled_by"

    companies ||--o{ accounts : "chart_of_accounts"
    journal_entries ||--o{ journal_entry_lines : "balances"
    accounts ||--o{ journal_entry_lines : "posts_to"

    expense_categories ||--o{ expenses : "classifies"
    departments ||--o{ expenses : "incurs"
    departments ||--o{ employees : "contains"
    employees ||--o{ attendance : "records"
    employees ||--o{ leave_requests : "requests"
    employees ||--o{ payroll : "paid_via"
```

### Complete Table Inventory by Domain

1. **Identity, Multi-Tenancy & System (13 tables)**
   - `companies`, `financial_years`, `users`, `roles`, `permissions`, `user_roles`, `role_permissions`, `user_sessions`, `password_reset_tokens`, `login_activities`, `notifications`, `audit_logs`, `system_settings` (+ `document_sequences`, `file_attachments`, `backup_logs`)
2. **CRM & SRM Masters (2 tables)**
   - `customers` (credit limit, opening/current balance, GSTIN, state code, billing/shipping addresses)
   - `suppliers` (payment terms, opening/current balance, GSTIN, state code)
3. **Product & Multi-Warehouse Inventory (11 tables)**
   - `product_categories` (self-referencing `parent_id` for subcategories), `units`, `warehouses`, `products` (SKU, barcode, HSN/SAC, purchase/selling price, GST rate, min stock, batch/expiry flags), `warehouse_stocks`, `product_batches`, `inventory_transactions`, `stock_transfers`, `stock_transfer_items`, `stock_adjustments`, `stock_adjustment_items`
4. **Purchase-to-Pay (9 tables)**
   - `purchase_requisitions`, `purchase_requisition_items`, `purchase_orders`, `purchase_items`, `goods_receipts`, `goods_receipt_items`, `purchase_invoices`, `purchase_invoice_items`, `purchase_returns`, `purchase_return_items`
5. **Order-to-Cash & Settlement (11 tables)**
   - `sales_quotations`, `sales_quotation_items`, `sales_orders`, `sales_items`, `delivery_challans`, `delivery_challan_items`, `invoices`, `invoice_items`, `sales_returns`, `sales_return_items`, `credit_notes`, `debit_notes`, `payments`
6. **Double-Entry Accounting & Expenses (6 tables)**
   - `accounts`, `journal_entries`, `journal_entry_lines`, `bank_reconciliations`, `expense_categories`, `expenses`
7. **HRM & Payroll (8 tables)**
   - `departments`, `designations`, `shifts`, `employees`, `attendance`, `leave_requests`, `salary_structures`, `payroll`, `employee_performances`

---

## 6. Cross-Module Business & Accounting Engine Rules

### 6.1 Indian GST Calculation Logic
- **Intra-State Supply** (`company.state_code == party.state_code`):
  `CGST = taxable_amount * (gst_rate / 2) / 100`, `SGST = taxable_amount * (gst_rate / 2) / 100`, `IGST = 0`.
- **Inter-State Supply** (`company.state_code != party.state_code`):
  `CGST = 0`, `SGST = 0`, `IGST = taxable_amount * gst_rate / 100`.

### 6.2 Automated Double-Entry Journal Posting Rules
Every posted operational event creates a balanced `journal_entries` record (`SUM(debit) == SUM(credit)`):

| Business Event | Debit Accounts | Credit Accounts |
| :--- | :--- | :--- |
| **GRN Confirmed** | `Inventory Asset` (at PO unit cost) | `GRNI (Unbilled Payables)` |
| **Purchase Invoice Posted (from GRN)** | `GRNI`, `Input CGST/SGST/IGST` | `Accounts Payable (Supplier)` |
| **Purchase Invoice Posted (Direct, no GRN)** | `Inventory Asset` (or Purchase), `Input GST` | `Accounts Payable (Supplier)` |
| **Supplier Payment** | `Accounts Payable (Supplier)` | `Cash` or `Bank Account` |
| **Sales Invoice Posted (Revenue)** | `Accounts Receivable (Customer)` | `Sales Revenue`, `Output CGST/SGST/IGST` |
| **Sales Invoice Posted (COGS)** | `Cost of Goods Sold` | `Inventory Asset` (at WAC) |
| **Customer Receipt** | `Cash` or `Bank Account` | `Accounts Receivable (Customer)` |
| **Sales Return / Credit Note** | `Sales Returns`, `Output GST`, `Inventory Asset` | `Accounts Receivable`, `COGS` |
| **Expense Approved & Paid** | `Expense Category Account`, `Input GST` | `Cash` or `Bank` (or `Accrued Payable`) |
| **Payroll Approved** | `Salaries & Allowances Expense` | `Salaries Payable`, `Statutory Deductions (PF/TDS)` |
| **Payroll Disbursed** | `Salaries Payable` | `Bank Account` |

### 6.3 Automatic Stock Updates & Valuation
- **Weighted Average Cost (WAC):** Updated on every `PURCHASE_IN` and `OPENING`:
  $$\text{New WAC} = \frac{(\text{Old Qty} \times \text{Old WAC}) + (\text{Received Qty} \times \text{Unit Cost})}{\text{Old Qty} + \text{Received Qty}}$$
- **Low Stock Trigger:** Whenever a `SALE_OUT`, `ADJUSTMENT_OUT`, or `TRANSFER_OUT` drops `warehouse_stocks.quantity_on_hand <= products.min_stock_level`, an idempotent `LOW_STOCK` notification is emitted for Inventory Managers & Admins.

---

## 7. Module Dependency Graph

```mermaid
flowchart LR
    M0["Core: Config, DB, Security"] --> M1["Auth, Users & RBAC"]
    M1 --> M2["Company & Financial Years"]
    M2 --> M3["Settings & Document Sequences"]
    M2 --> M4["Chart of Accounts (Seeded per Company)"]
    M2 --> M5["Customers & Suppliers"]
    M2 --> M6["Products, Units, Categories & Warehouses"]
    M6 --> M7["Inventory Ledger & Stock Transfers"]
    M4 --> M8["Double-Entry Accounting Engine"]
    M5 --> M9["Purchase Workflow (PR -> PO -> GRN -> Bill)"]
    M7 --> M9
    M8 --> M9
    M5 --> M10["Sales Workflow (Quote -> SO -> Invoice -> Receipt)"]
    M7 --> M10
    M8 --> M10
    M4 --> M11["Expense Management"]
    M2 --> M12["HRM: Departments, Employees, Attendance, Leave"]
    M12 --> M13["Payroll Processing"]
    M8 --> M13
    M9 --> M14["Real-Time Dashboard & BI Reports"]
    M10 --> M14
    M11 --> M14
    M13 --> M14
    M1 --> M15["Notifications & Audit Trail"]
```

---

## 8. REST API v1 & Monorepo Directory Blueprint

### 8.1 API Surface (`/api/v1`)
- `/auth/*` (login, register, refresh, logout, forgot-password, reset-password, change-password, me, sessions, login-activity)
- `/companies/*`, `/financial-years/*`
- `/users/*`, `/roles/*`, `/permissions/*`
- `/customers/*` (+ `/ledger`, `/export`), `/suppliers/*` (+ `/ledger`, `/export`)
- `/categories/*`, `/units/*`, `/warehouses/*`, `/products/*` (+ `/barcode`, `/import`, `/export`)
- `/inventory/*` (stock-in, stock-out, transfers, adjustments, batches, low-stock, valuation, history)
- `/purchases/*` (requisitions, orders, approvals, grns, invoices, returns, payments)
- `/sales/*` (quotations, orders, challans, invoices, `/pdf`, `/email`, returns, credit-notes, debit-notes, payments)
- `/accounting/*` (accounts, journal-entries, vouchers, ledger, cash-book, bank-book, reconciliation, trial-balance, profit-loss, balance-sheet, cash-flow)
- `/expenses/*` (categories, entries, approve, recurring, department-summary)
- `/hr/*` (departments, designations, shifts, employees, attendance, leaves, performances)
- `/payroll/*` (salary-structures, runs, calculate, approve, pay, payslip-pdf)
- `/dashboard/*` (kpis, charts, recent-transactions, recent-activity with date range filters)
- `/reports/*` (sales, purchase, inventory, party, accounting, expense, hr, payroll, profitability + PDF/CSV/Excel)
- `/notifications/*`, `/settings/*`, `/audit-logs/*`, `/search/*` (global search)

### 8.2 Target Repository Structure
```text
ERP.APSolutions_Enterprise/
├── .github/workflows/          # CI/CD (Pytest, Vitest, Build, Playwright)
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── core/               # config, security, database, permissions, exceptions, logging
│   │   ├── models/             # SQLAlchemy 2.x models across all modules
│   │   ├── schemas/            # Pydantic v2 request/response DTOs
│   │   ├── repositories/       # Company-isolated DB queries
│   │   ├── services/           # Transactional business logic, GST, WAC, Double-Entry, PDF/Excel
│   │   ├── routers/            # /api/v1 FastAPI routers
│   │   └── utils/              # Sequence generator, barcode, file uploads, dates
│   ├── alembic/                # Alembic migrations & seeds
│   ├── tests/                  # Pytest unit & integration workflow tests
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── assets/
│   │   ├── components/         # common/, layout/, forms/, tables/, charts/
│   │   ├── pages/              # auth/, dashboard/, customers/, suppliers/, products/, inventory/,
│   │   │                       # purchases/, sales/, accounting/, expenses/, employees/, payroll/, reports/, settings/
│   │   ├── hooks/
│   │   ├── services/           # Axios client & per-module API modules
│   │   ├── store/              # Zustand slices
│   │   ├── routes/             # ProtectedRoute & PermissionGuard
│   │   ├── utils/              # Formatters (INR/multi-currency, Day.js, Zod schemas)
│   │   └── styles/
│   ├── package.json
│   └── .env.example
├── docs/                       # Architecture, API, Deployment guides
├── README.md
└── .gitignore
```

---

## 9. Step-by-Step 22-Step Implementation Roadmap

1. **Step 1 (Current):** Requirements analysis, architecture, ER design, module dependencies, roadmap.
2. **Step 2:** Local Git initialization (`ERP-APsolutions`), full directory scaffold, `.gitignore`, `README.md`, `.env.example`.
3. **Step 3:** Frontend bootstrap (`React + Vite + Tailwind CSS v4 + dependencies + ESLint/Vitest setup`).
4. **Step 4:** Backend bootstrap (`Python venv`, `FastAPI`, `Pydantic`, structured logging, health endpoint, error handlers).
5. **Step 5:** MySQL 8+ & SQLAlchemy 2.x async/sync engine setup, session lifecycle, connection verification.
6. **Step 6:** Complete 56-table SQLAlchemy schema + initial Alembic migration + default seed script (roles, permissions, default CoA template).
7. **Step 7:** Authentication, JWT access/refresh sessions, Argon2id, RBAC guards, user/role management + auth tests.
8. **Step 8:** Enterprise UI layout shell (collapsible sidebar, topbar, global search, notification bell, breadcrumbs, dark/light mode, responsive drawers).
9. **Step 9:** Real-time ERP Dashboard backend aggregation + frontend KPI cards & Recharts visualizations.
10. **Step 10:** Master modules: Company Management (multi-company switcher), Customers, Suppliers, Products.
11. **Step 11:** Inventory & Warehouse management (multi-warehouse stock, transfers, adjustments, batches, expiry, barcodes, low-stock alerts).
12. **Step 12:** Purchase & Sales full workflows (PR -> PO -> GRN -> Purchase Invoice -> Payment; Quotation -> SO -> Challan -> GST Invoice PDF -> Receipt) with atomic stock updates.
13. **Step 13:** Double-entry Accounting & Finance (Chart of Accounts, Vouchers, Ledgers, Trial Balance, P&L, Balance Sheet, Cash Flow, Bank Reconciliation).
14. **Step 14:** Expense Management (categories, approvals, recurring expenses, attachments, department-wise ledger posting).
15. **Step 15:** HRM & Payroll (departments, designations, shifts, employees, attendance, leave approvals, payroll calculation, PDF payslips, ledger posting).
16. **Step 16:** Dedicated Reports & Analytics center (all module reports + Recharts + Excel/CSV/PDF/Print export).
17. **Step 17:** Notification Center, System Settings, Audit Logs, Backup/Recovery & Global Search.
18. **Step 18:** Full end-to-end Frontend-Backend API integration audit (zero mock/hardcoded data).
19. **Step 19:** Comprehensive QA: Pytest backend suite, Vitest frontend tests, Playwright E2E workflow suite.
20. **Step 20:** GitHub Actions CI/CD workflows (lint, test, build).
21. **Step 21:** Cloud deployment (Vercel frontend, Render/Railway backend, Managed Cloud MySQL, CORS, HTTPS, migrations, Super Admin bootstrap).
22. **Step 22:** Final production smoke, responsive, and regression verification.
