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
from app.models.accounting import Account, Expense, ExpenseCategory, JournalEntry, JournalEntryLine
from app.models.core import AuditLog, Company, DocumentSequence, FinancialYear, Notification
from app.models.hr import Department
from app.models.inventory import Unit, Warehouse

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


def test_expense_workflow_recurring_attachments_gl_and_reports():
    with SessionLocal() as db:
        seed_initial_data(db)

    base_headers = _superadmin_headers()
    code = f"EXP{uuid4().hex[:4].upper()}"
    today = date.today()
    company_id = None
    uploaded: list[Path] = []

    try:
        co = client.post("/api/v1/companies", headers=base_headers, json={"code": code, "name": f"Exp Co {code}"})
        assert co.status_code == 201
        company_id = co.json()["id"]
        headers = {**base_headers, "X-Company-ID": str(company_id)}

        with SessionLocal() as db:
            dept = Department(company_id=company_id, code="OPS", name="Operations", is_active=True)
            db.add(dept)
            db.commit()
            dept_id = dept.id

        cats = client.get("/api/v1/expenses/categories", headers=headers).json()
        cat_id = cats[0]["id"]

        # Create recurring monthly expense due today
        exp = client.post(
            "/api/v1/expenses",
            headers=headers,
            json={
                "expense_date": today.isoformat(),
                "category_id": cat_id,
                "department_id": dept_id,
                "vendor_name": "Cloud Fiber Broadband",
                "amount": "1000.00",
                "gst_amount": "180.00",
                "is_recurring": True,
                "recurring_frequency": "MONTHLY",
                "next_due_date": today.isoformat(),
                "notes": "Office internet",
            },
        )
        assert exp.status_code == 201, exp.text
        exp_id = exp.json()["id"]
        assert Decimal(exp.json()["total_amount"]) == Decimal("1180.00")

        # Cannot pay before approval
        assert client.post(f"/api/v1/expenses/{exp_id}/pay", headers=headers, json={}).status_code == 400

        # Upload PDF receipt attachment
        pdf_bytes = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"
        att = client.post(
            f"/api/v1/expenses/{exp_id}/attachment",
            headers=headers,
            files={"file": ("receipt.pdf", pdf_bytes, "application/pdf")},
        )
        assert att.status_code == 200
        att_url = att.json()["attachment_url"]
        uploaded.append(Path(get_settings().UPLOAD_DIR) / "expenses" / Path(att_url).name)
        assert client.get(att_url).status_code == 200

        # Approve & Pay -> posts balanced journal entry
        assert client.post(f"/api/v1/expenses/{exp_id}/approve", headers=headers, json={"approve": True}).status_code == 200
        pay_res = client.post(f"/api/v1/expenses/{exp_id}/pay", headers=headers, json={"payment_method": "BANK_TRANSFER"})
        assert pay_res.status_code == 200
        je_id = pay_res.json()["journal_entry_id"]
        assert je_id is not None

        with SessionLocal() as db:
            je = db.scalar(select(JournalEntry).where(JournalEntry.id == je_id))
            assert je.total_debit == Decimal("1180.00")
            assert je.total_credit == Decimal("1180.00")

        # Generate due recurring expense
        rec_run = client.post(f"/api/v1/expenses/recurring/generate?as_of_date={today.isoformat()}", headers=headers)
        assert rec_run.status_code == 200
        assert rec_run.json()["generated_count"] == 1

        # Reports & Excel Export
        rep = client.get(f"/api/v1/expenses/reports?start_date={today.isoformat()}&end_date={today.isoformat()}", headers=headers).json()
        assert len(rep["daily_expenses"]) == 1
        assert len(rep["monthly_expenses"]) == 1
        assert len(rep["category_wise"]) == 1
        assert rep["department_wise"][0]["department"] == "Operations"
        assert Decimal(rep["department_wise"][0]["amount"]) == Decimal("1180.00")

        xlsx = client.get("/api/v1/expenses/export", headers=headers)
        assert xlsx.status_code == 200
        assert xlsx.content[:2] == b"PK"
    finally:
        for p in uploaded:
            if p.exists():
                p.unlink()
        if company_id:
            with SessionLocal() as db:
                db.execute(delete(Expense).where(Expense.company_id == company_id))
                je_ids = db.scalars(select(JournalEntry.id).where(JournalEntry.company_id == company_id)).all()
                if je_ids:
                    db.execute(delete(JournalEntryLine).where(JournalEntryLine.journal_entry_id.in_(je_ids)))
                db.execute(delete(JournalEntry).where(JournalEntry.company_id == company_id))
                db.execute(delete(Department).where(Department.company_id == company_id))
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
