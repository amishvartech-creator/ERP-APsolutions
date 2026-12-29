import re
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.seed import seed_initial_data
from app.main import app
from app.models.accounting import Account, ExpenseCategory
from app.models.core import AuditLog, Company, DocumentSequence, FinancialYear, Notification
from app.models.inventory import Unit, Warehouse
from app.models.parties import Customer

client = TestClient(app)


def _match_openapi_route(api_paths: set[str], frontend_path: str) -> bool:
    clean = frontend_path.split("?")[0]
    full = f"/api/v1{clean}" if clean.startswith("/") else f"/api/v1/{clean}"
    for op_path in api_paths:
        pattern = "^" + re.sub(r"\{[^}]+\}", r"[^/]+", op_path) + "$"
        if re.match(pattern, full):
            return True
    return False


def test_every_frontend_service_endpoint_matches_mounted_backend_openapi():
    openapi_paths = set(app.openapi()["paths"].keys())
    services_dir = Path(__file__).resolve().parents[2] / "frontend" / "src" / "services"
    assert services_dir.is_dir()

    # Extract literals passed to apiClient.<method>(...) or downloadAuthenticatedBlob(...)
    call_pattern = re.compile(
        r"(?:apiClient\.(?:get|post|put|patch|delete)|downloadAuthenticatedBlob)\(\s*([`'\"])([^`'\"]+)\1"
    )
    checked = 0
    for js_file in services_dir.glob("*.js"):
        src = js_file.read_text(encoding="utf-8")
        for _, raw_path in call_pattern.findall(src):
            normalized = re.sub(r"\$\{[^}]+\}", "{param}", raw_path)
            if normalized.startswith("{param}/") or normalized == "{param}":
                continue
            checked += 1
            assert _match_openapi_route(openapi_paths, normalized), (
                f"Frontend {js_file.name} calls '{raw_path}' which has no matching FastAPI OpenAPI route"
            )
    assert checked >= 60


def test_global_erp_search_returns_company_isolated_live_records():
    with SessionLocal() as db:
        seed_initial_data(db)

    settings = get_settings()
    app.state.limiter.enabled = False
    login = client.post(
        "/api/v1/auth/login",
        json={"email": settings.FIRST_SUPERADMIN_EMAIL, "password": settings.FIRST_SUPERADMIN_PASSWORD},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    code = f"SRCH{uuid4().hex[:4].upper()}"
    company_id = None

    try:
        co = client.post("/api/v1/companies", headers=headers, json={"code": code, "name": f"Search Co {code}"})
        assert co.status_code == 201
        company_id = co.json()["id"]
        co_headers = {**headers, "X-Company-ID": str(company_id)}

        unique_tag = f"ZephyrFind{uuid4().hex[:5]}"
        with SessionLocal() as db:
            db.add(Customer(company_id=company_id, customer_code="Z-1", name=f"{unique_tag} Enterprises"))
            db.commit()

        res = client.get(f"/api/v1/dashboard/search?q={unique_tag}", headers=co_headers)
        assert res.status_code == 200
        hits = res.json()
        assert len(hits) == 1
        assert hits[0]["type"] == "Customer"
        assert hits[0]["path"] == "/customers"

        # Isolated from company 1
        other = client.get(f"/api/v1/dashboard/search?q={unique_tag}", headers={**headers, "X-Company-ID": "1"})
        assert other.status_code == 200
        assert other.json() == []
    finally:
        if company_id:
            with SessionLocal() as db:
                db.execute(delete(Customer).where(Customer.company_id == company_id))
                db.execute(delete(Notification).where(Notification.company_id == company_id))
                db.execute(delete(DocumentSequence).where(DocumentSequence.company_id == company_id))
                db.execute(delete(AuditLog).where(AuditLog.company_id == company_id))
                db.execute(delete(ExpenseCategory).where(ExpenseCategory.company_id == company_id))
                db.execute(delete(Account).where(Account.company_id == company_id))
                db.execute(delete(Warehouse).where(Warehouse.company_id == company_id))
                db.execute(delete(Unit).where(Unit.company_id == company_id))
                db.execute(delete(FinancialYear).where(FinancialYear.company_id == company_id))
                co = db.scalar(select(Company).where(Company.id == company_id))
                if co:
                    db.delete(co)
                db.commit()
