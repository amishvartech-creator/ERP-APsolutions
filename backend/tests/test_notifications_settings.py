from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.seed import seed_initial_data
from app.main import app
from app.models.accounting import Account, ExpenseCategory
from app.models.core import (
    AuditLog,
    BackupLog,
    Company,
    DocumentSequence,
    FinancialYear,
    Notification,
    SystemSetting,
)
from app.models.inventory import Product, Unit, Warehouse, WarehouseStock
from app.models.parties import Customer
from app.models.sales import Invoice

client = TestClient(app)


def _superadmin_headers() -> dict[str, str]:
    settings = get_settings()
    app.state.limiter.enabled = False
    res = client.post(
        "/api/v1/auth/login",
        json={
            "email": settings.FIRST_SUPERADMIN_EMAIL,
            "password": settings.FIRST_SUPERADMIN_PASSWORD,
        },
    )
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_notification_center_live_scan_and_system_settings_backup_audit_flow():
    with SessionLocal() as db:
        seed_initial_data(db)

    base_headers = _superadmin_headers()
    code = f"SET{uuid4().hex[:4].upper()}"
    today = date.today()
    company_id = None
    backup_files: list[Path] = []

    try:
        co = client.post("/api/v1/companies", headers=base_headers, json={"code": code, "name": f"Set Co {code}"})
        assert co.status_code == 201
        company_id = co.json()["id"]
        headers = {**base_headers, "X-Company-ID": str(company_id)}

        with SessionLocal() as db:
            wh = db.scalar(select(Warehouse).where(Warehouse.company_id == company_id, Warehouse.is_default.is_(True)))
            unit = db.scalar(select(Unit).where(Unit.company_id == company_id))
            cust = Customer(company_id=company_id, customer_code="C-OVERDUE", name="Late Payer Ltd")
            db.add(cust)
            db.flush()

            prod = Product(
                company_id=company_id,
                product_code="LOW-1",
                name="Low Stock Printer",
                sku="LOW-PRN-1",
                unit_id=unit.id,
                default_warehouse_id=wh.id,
                min_stock_level=Decimal("10.0000"),
            )
            db.add(prod)
            db.flush()
            db.add(
                WarehouseStock(
                    company_id=company_id,
                    product_id=prod.id,
                    warehouse_id=wh.id,
                    quantity_on_hand=Decimal("2.0000"),
                    average_cost=Decimal("100.0000"),
                )
            )
            db.add(
                Invoice(
                    company_id=company_id,
                    invoice_number="INV-OVERDUE",
                    invoice_date=today - timedelta(days=20),
                    due_date=today - timedelta(days=5),
                    customer_id=cust.id,
                    warehouse_id=wh.id,
                    grand_total=Decimal("5000.00"),
                    balance_due=Decimal("5000.00"),
                    status="POSTED",
                    payment_status="UNPAID",
                )
            )
            db.commit()

        # 1. Scan live alerts -> Low Stock + Overdue Invoice created, non-duplicating
        scan = client.post("/api/v1/notifications/scan", headers=headers)
        assert scan.status_code == 200 and scan.json()["new_alerts"] >= 2

        scan_again = client.post("/api/v1/notifications/scan", headers=headers)
        assert scan_again.json()["new_alerts"] == 0

        # System alert + Read / Read-All
        sys_notif = client.post(
            "/api/v1/notifications",
            headers=headers,
            json={"category": "SYSTEM", "title": "Maintenance Window", "message": "Scheduled backup tonight."},
        )
        assert sys_notif.status_code == 201

        listed = client.get("/api/v1/notifications", headers=headers).json()
        assert listed["unread_count"] >= 3
        first_id = listed["items"][0]["id"]

        assert client.post(f"/api/v1/notifications/{first_id}/read", headers=headers, json={"is_read": True}).status_code == 200
        assert client.post("/api/v1/notifications/read-all", headers=headers).status_code == 200
        after_read = client.get("/api/v1/notifications", headers=headers).json()
        assert after_read["unread_count"] == 0

        # 2. System Settings (Tax/GST, Email secret masking, Currency, Invoice sync)
        upd_tax = client.put(
            "/api/v1/settings/tax_gst",
            headers=headers,
            json={"values": {"default_gst_rate": 12, "hsn_mandatory": True}},
        )
        assert upd_tax.status_code == 200 and upd_tax.json()["default_gst_rate"] == 12

        upd_email = client.put(
            "/api/v1/settings/email",
            headers=headers,
            json={"values": {"smtp_host": "smtp.example.com", "smtp_password": "top-secret-password"}},
        )
        assert upd_email.status_code == 200
        assert upd_email.json()["smtp_password"] == "********"

        upd_inv = client.put(
            "/api/v1/settings/invoice",
            headers=headers,
            json={"values": {"invoice_prefix": "APINV"}},
        )
        assert upd_inv.status_code == 200 and upd_inv.json()["invoice_prefix"] == "APINV"

        # 3. Financial Years create & activate
        fy_res = client.post(
            "/api/v1/settings/financial-years",
            headers=headers,
            json={"name": "2027-28", "start_date": "2027-04-01", "end_date": "2028-03-31", "is_current": True},
        )
        assert fy_res.status_code == 201 and fy_res.json()["is_current"] is True

        # 4. Company JSON Snapshot Backup & Download + Audit Logs
        bk = client.post("/api/v1/settings/backups", headers=headers, json={"notes": "Pre-release test backup"})
        assert bk.status_code == 201
        bk_id = bk.json()["id"]
        bk_file = Path(get_settings().UPLOAD_DIR) / "backups" / bk.json()["backup_filename"]
        backup_files.append(bk_file)

        dl = client.get(f"/api/v1/settings/backups/{bk_id}/download", headers=headers)
        assert dl.status_code == 200 and "Low Stock Printer" in dl.text

        audits = client.get("/api/v1/settings/audit-logs?module=settings", headers=headers).json()
        assert len(audits) >= 4
    finally:
        for bf in backup_files:
            if bf.exists():
                bf.unlink()
        if company_id:
            with SessionLocal() as db:
                db.execute(delete(Invoice).where(Invoice.company_id == company_id))
                db.execute(delete(WarehouseStock).where(WarehouseStock.company_id == company_id))
                db.execute(delete(Product).where(Product.company_id == company_id))
                db.execute(delete(Customer).where(Customer.company_id == company_id))
                db.execute(delete(BackupLog).where(BackupLog.company_id == company_id))
                db.execute(delete(SystemSetting).where(SystemSetting.company_id == company_id))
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
