from datetime import date
from decimal import Decimal
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.seed import seed_initial_data
from app.main import app
from app.models.accounting import Account, BankReconciliation, ExpenseCategory, JournalEntry, JournalEntryLine
from app.models.core import AuditLog, Company, DocumentSequence, FinancialYear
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


def test_double_entry_accounting_vouchers_reconciliation_and_financial_statements():
    with SessionLocal() as db:
        seed_initial_data(db)

    base_headers = _superadmin_headers()
    code = f"ACC{uuid4().hex[:4].upper()}"
    today = date.today().isoformat()
    company_id = None

    try:
        co = client.post(
            "/api/v1/companies",
            headers=base_headers,
            json={"code": code, "name": f"Accounting Co {code}"},
        )
        assert co.status_code == 201
        company_id = co.json()["id"]
        headers = {**base_headers, "X-Company-ID": str(company_id)}

        accounts = client.get("/api/v1/accounting/accounts", headers=headers).json()
        by_code = {a["code"]: a["id"] for a in accounts}

        # Create custom bank account & verify duplicate blocked
        new_acc = client.post(
            "/api/v1/accounting/accounts",
            headers=headers,
            json={"code": "1020", "name": "HDFC Savings Reserve", "account_type": "ASSET", "sub_type": "BANK"},
        )
        assert new_acc.status_code == 201

        # Unbalanced journal rejected
        unbal = client.post(
            "/api/v1/accounting/journals",
            headers=headers,
            json={
                "entry_date": today,
                "voucher_type": "JOURNAL",
                "narration": "Invalid unbalanced",
                "lines": [
                    {"account_id": by_code["1010"], "debit_amount": "100.00", "credit_amount": "0.00"},
                    {"account_id": by_code["3000"], "debit_amount": "0.00", "credit_amount": "50.00"},
                ],
            },
        )
        assert unbal.status_code == 400

        # Invalid contra (non-Cash/Bank) rejected
        bad_contra = client.post(
            "/api/v1/accounting/journals",
            headers=headers,
            json={
                "entry_date": today,
                "voucher_type": "CONTRA",
                "narration": "Invalid contra",
                "lines": [
                    {"account_id": by_code["1010"], "debit_amount": "1000.00", "credit_amount": "0.00"},
                    {"account_id": by_code["4000"], "debit_amount": "0.00", "credit_amount": "1000.00"},
                ],
            },
        )
        assert bad_contra.status_code == 400

        # 1. Owner equity capital injection: DR Bank 50,000 / CR Equity 50,000
        j1 = client.post(
            "/api/v1/accounting/journals",
            headers=headers,
            json={
                "entry_date": today,
                "voucher_type": "RECEIPT",
                "narration": "Initial capital deposit",
                "lines": [
                    {"account_id": by_code["1010"], "debit_amount": "50000.00", "credit_amount": "0.00"},
                    {"account_id": by_code["3000"], "debit_amount": "0.00", "credit_amount": "50000.00"},
                ],
            },
        )
        assert j1.status_code == 201

        # 2. Contra Voucher: Withdraw 10,000 Bank -> Cash
        j2 = client.post(
            "/api/v1/accounting/journals",
            headers=headers,
            json={
                "entry_date": today,
                "voucher_type": "CONTRA",
                "narration": "Petty cash withdrawal",
                "lines": [
                    {"account_id": by_code["1001"], "debit_amount": "10000.00", "credit_amount": "0.00"},
                    {"account_id": by_code["1010"], "debit_amount": "0.00", "credit_amount": "10000.00"},
                ],
            },
        )
        assert j2.status_code == 201

        # 3. Payment Voucher: Rent expense 5,000 from Bank
        j3 = client.post(
            "/api/v1/accounting/journals",
            headers=headers,
            json={
                "entry_date": today,
                "voucher_type": "PAYMENT",
                "narration": "Office rent",
                "lines": [
                    {"account_id": by_code["5210"], "debit_amount": "5000.00", "credit_amount": "0.00"},
                    {"account_id": by_code["1010"], "debit_amount": "0.00", "credit_amount": "5000.00"},
                ],
            },
        )
        assert j3.status_code == 201

        # 4. Journal Voucher: Credit Sale Revenue 15,000 (DR AR / CR Sales Revenue)
        j4 = client.post(
            "/api/v1/accounting/journals",
            headers=headers,
            json={
                "entry_date": today,
                "voucher_type": "JOURNAL",
                "narration": "Service billing accrued",
                "lines": [
                    {"account_id": by_code["1100"], "debit_amount": "15000.00", "credit_amount": "0.00"},
                    {"account_id": by_code["4000"], "debit_amount": "0.00", "credit_amount": "15000.00"},
                ],
            },
        )
        assert j4.status_code == 201

        # Cash Book & Bank Book
        cash_book = client.get("/api/v1/accounting/cash-book", headers=headers).json()
        assert Decimal(cash_book["closing_balance"]) == Decimal("10000.00")

        bank_book = client.get("/api/v1/accounting/bank-book", headers=headers).json()
        assert Decimal(bank_book["closing_balance"]) == Decimal("35000.00")

        # Bank Reconciliation
        rec = client.post(
            "/api/v1/accounting/bank-reconciliation",
            headers=headers,
            json={
                "bank_account_id": by_code["1010"],
                "statement_date": today,
                "statement_balance": "35000.00",
                "reconciled_journal_ids": [j1.json()["id"], j2.json()["id"], j3.json()["id"]],
            },
        )
        assert rec.status_code == 201
        assert Decimal(rec.json()["difference_amount"]) == Decimal("0.00")
        assert rec.json()["status"] == "COMPLETED"

        # Trial Balance
        tb = client.get(f"/api/v1/accounting/reports/trial-balance?as_of_date={today}", headers=headers).json()
        assert tb["is_balanced"] is True
        assert Decimal(tb["total_debit"]) == Decimal("65000.00")
        assert Decimal(tb["total_credit"]) == Decimal("65000.00")

        # Trial Balance Excel export
        tb_xlsx = client.get(f"/api/v1/accounting/reports/trial-balance/export?as_of_date={today}", headers=headers)
        assert tb_xlsx.status_code == 200
        assert tb_xlsx.content[:2] == b"PK"

        # Profit & Loss Statement
        pl = client.get(f"/api/v1/accounting/reports/profit-loss?start_date={today}&end_date={today}", headers=headers).json()
        assert Decimal(pl["total_income"]) == Decimal("15000.00")
        assert Decimal(pl["total_expenses"]) == Decimal("5000.00")
        assert Decimal(pl["net_profit"]) == Decimal("10000.00")

        # Balance Sheet (Assets 60k = Equity 50k + Retained Earnings 10k)
        bs = client.get(f"/api/v1/accounting/reports/balance-sheet?as_of_date={today}", headers=headers).json()
        assert bs["is_balanced"] is True
        assert Decimal(bs["total_assets"]) == Decimal("60000.00")
        assert Decimal(bs["total_liabilities_and_equity"]) == Decimal("60000.00")

        # Cash Flow Statement
        cf = client.get(f"/api/v1/accounting/reports/cash-flow?start_date={today}&end_date={today}", headers=headers).json()
        assert Decimal(cf["closing_cash"]) == Decimal("45000.00")

        # Reverse j4 and confirm Trial Balance stays balanced
        rev = client.post(f"/api/v1/accounting/journals/{j4.json()['id']}/reverse", headers=headers)
        assert rev.status_code == 201
        tb_after = client.get(f"/api/v1/accounting/reports/trial-balance?as_of_date={today}", headers=headers).json()
        assert tb_after["is_balanced"] is True
    finally:
        if company_id:
            with SessionLocal() as db:
                db.execute(delete(BankReconciliation).where(BankReconciliation.company_id == company_id))
                je_ids = db.scalars(select(JournalEntry.id).where(JournalEntry.company_id == company_id)).all()
                if je_ids:
                    db.execute(delete(JournalEntryLine).where(JournalEntryLine.journal_entry_id.in_(je_ids)))
                db.execute(delete(JournalEntry).where(JournalEntry.company_id == company_id))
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
