# Cloud Deployment & CI/CD Guide — ERP.APsolutions

## 1. GitHub Actions CI/CD Overview

Two workflows live under `.github/workflows/`:

- **`ci.yml` (`ERP.APsolutions CI`)**: Runs automatically on every push and PR to `main`:
  - `backend-test`: Spins up MySQL 8.0, executes `alembic upgrade head`, seeds RBAC/COA (`python -m app.core.seed`), and runs `pytest -v` (21 tests).
  - `frontend-test`: Runs Vitest (`npm test`, 14 files / 19 tests) and builds the Vite production bundle (`npm run build`).
  - `e2e-playwright`: Starts Uvicorn + Vite Preview backed by MySQL 8.0 and runs Playwright in headless Chromium (`npx playwright test`).
- **`deploy.yml` (`ERP.APsolutions CD`)**: Triggers after CI succeeds on `main` (or manually via `workflow_dispatch`) when repository variables are enabled:
  - Set GitHub Repository Variable `ENABLE_VERCEL_DEPLOY=true` and add secrets `VERCEL_TOKEN`, `VERCEL_ORG_ID`, `VERCEL_PROJECT_ID`.
  - Optionally set `ENABLE_BACKEND_DEPLOY=true` and secret `BACKEND_DEPLOY_HOOK_URL` (Render or Railway deploy webhook).

---

## 2. Managed Cloud MySQL 8 Setup

Provision a managed MySQL 8+ instance (e.g., Railway MySQL, Aiven for MySQL, DigitalOcean Managed MySQL, or AWS RDS) with `utf8mb4_unicode_ci`:

```sql
CREATE DATABASE IF NOT EXISTS erp_apsolutions
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;
```

Obtain the connection string (`mysql+pymysql://<user>:<pass>@<host>:<port>/erp_apsolutions?charset=utf8mb4`; `mysql://` URLs are automatically normalized to `mysql+pymysql://`).

---

## 3. Backend Deployment (Render or Railway)

### Render (Blueprint via `render.yaml`)
1. Connect the GitHub repository `amishvartech-creator/ERP-APsolutions` in Render (`New +` -> `Blueprint`).
2. Configure secret environment variables:
   - `DATABASE_URL`
   - `CORS_ORIGINS` (e.g., `["https://your-vercel-domain.vercel.app","https://ERP.APsolutions.in"]`)
   - `FIRST_SUPERADMIN_EMAIL`
   - `FIRST_SUPERADMIN_PASSWORD` (strong production password)
3. Health check endpoint: `/api/v1/health/ready`.

### Railway (`backend/Dockerfile` or `backend/Procfile`)
1. Deploy service from `/backend` directory.
2. Add the same production environment variables (`DATABASE_URL`, `JWT_SECRET_KEY`, `JWT_REFRESH_SECRET_KEY`, `CORS_ORIGINS`, `APP_ENV=production`, `DEBUG=false`).
3. Run the one-time initial seed in the Railway shell after `alembic upgrade head`:
   ```bash
   python -m app.core.seed
   ```

---

## 4. Frontend Deployment (Vercel)

1. Import repository in Vercel with **Root Directory** set to `frontend`.
2. Framework Preset: **Vite** (`npm run build`, output directory `dist`).
3. Set Vercel Environment Variables:
   - `VITE_API_BASE_URL`: `https://<your-backend-domain>/api/v1`
   - `VITE_APP_NAME`: `ERP.APsolutions`
   - `VITE_APP_ENV`: `production`
4. [frontend/vercel.json](../frontend/vercel.json) configures SPA client routing rewrites (`/* -> /index.html`) and strict security headers.

---

## 5. Post-Deployment Verification Checklist

1. `GET https://<backend>/api/v1/health/ready` returns `{"status":"ready"}`.
2. `https://<frontend>/login` signs in with Super Admin credentials over HTTPS.
3. Verify `/docs` OpenAPI schema, Customer/Product creation, Purchase Order → GRN → Sales Invoice → Payment, Trial Balance balance check, and `.xlsx`/`.pdf` exports.
