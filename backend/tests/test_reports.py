from datetime import date
from decimal import Decimal
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.seed import seed_initial_data
from app.main import app
from app.models.accounting import Account, Expense, ExpenseCategory, JournalEntry, JournalEntryLine
from app.models.core import AuditLog, Company, DocumentSequence, FinancialYear, Notification
from app.models.hr import Department, Employee, Payroll
from app.models.inventory import (
    InventoryTransaction,
    Product,
    ProductCategory,
    Unit,
    Warehouse,
    WarehouseStock,
)
from app.models.parties import Customer, Supplier
from app.models.sales import Invoice, InvoiceItem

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


def test_bi_reports_all_ten_modules_filters_and_xlsx_csv_pdf_exports():
    with SessionLocal() as db:
        seed_initial_data(db)

    base_headers = _superadmin_headers()
    code = f"BI{uuid4().hex[:4].upper()}"
    today = date.today()
    company_id = None

    try:
        co = client.post("/api/v1/companies", headers=base_headers, json={"code": code, "name": f"BI Co {code}"})
        assert co.status_code == 201
        company_id = co.json()["id"]
        headers = {**base_headers, "X-Company-ID": str(company_id)}

        with SessionLocal() as db:
            wh = db.scalar(select(Warehouse).where(Warehouse.company_id == company_id, Warehouse.is_default.is_(True)))
            unit = db.scalar(select(Unit).where(Unit.company_id == company_id))
            exp_cat = db.scalar(select(ExpenseCategory).where(ExpenseCategory.company_id == company_id))

            dept = Department(company_id=company_id, code="OPS", name="Operations")
            pcat = ProductCategory(company_id=company_id, code="HW", name="Hardware")
            cust = Customer(company_id=company_id, customer_code="C-1", name="Acme Retail")
            supp = Supplier(company_id=company_id, supplier_code="S-1", name="Global Supply")
            db.add_all([dept, pcat, cust, supp])
            db.flush()

            prod = Product(
                company_id=company_id,
                product_code="P-1",
                name="Router X1",
                sku="RTR-X1",
                category_id=pcat.id,
                unit_id=unit.id,
                default_warehouse_id=wh.id,
                purchase_price=Decimal("500.00"),
                selling_price=Decimal("1000.00"),
                gst_rate=Decimal("18.00"),
            )
            emp = Employee(
                company_id=company_id,
                employee_code="EMP-1",
                full_name="Priya Nair",
                department_id=dept.id,
                joining_date=today,
                salary=Decimal("30000.00"),
            )
            db.add_all([prod, emp])
            db.flush()

            db.add(
                WarehouseStock(
                    company_id=company_id,
                    product_id=prod.id,
                    warehouse_id=wh.id,
                    quantity_on_hand=Decimal("10.0000"),
                    average_cost=Decimal("500.0000"),
                )
            )
            db.add(
                Expense(
                    company_id=company_id,
                    expense_number="EXP-01",
                    expense_date=today,
                    category_id=exp_cat.id,
                    department_id=dept.id,
                    amount=Decimal("200.00"),
                    gst_amount=Decimal("36.00"),
                    total_amount=Decimal("236.00"),
                    status="APPROVED",
                )
            )
            db.add(
                Payroll(
                    company_id=company_id,
                    payroll_number="PAY-01",
                    employee_id=emp.id,
                    pay_month=today.month,
                    pay_year=today.year,
                    basic_earned=Decimal("30000.00"),
                    gross_salary=Decimal("30000.00"),
                    net_salary=Decimal("30000.00"),
                    status="APPROVED",
                )
            )
            inv = Invoice(
                company_id=company_id,
                invoice_number="INV-01",
                invoice_date=today,
                customer_id=cust.id,
                warehouse_id=wh.id,
                subtotal=Decimal("2000.00"),
                cgst_amount=Decimal("180.00"),
                sgst_amount=Decimal("180.00"),
                grand_total=Decimal("2360.00"),
                balance_due=Decimal("2360.00"),
                status="POSTED",
                payment_status="UNPAID",
            )
            db.add(inv)
            db.flush()
            db.add(
                InvoiceItem(
                    invoice_id=inv.id,
                    product_id=prod.id,
                    quantity=Decimal("2.0000"),
                    unit_price=Decimal("1000.00"),
                    taxable_amount=Decimal("2000.00"),
                    gst_rate=Decimal("18.00"),
                    cgst_amount=Decimal("180.00"),
                    sgst_amount=Decimal("180.00"),
                    line_total=Decimal("2360.00"),
                )
            )
            db.commit()
            dept_id = dept.id
            pcat_id = pcat.id

        meta = client.get("/api/v1/reports/meta", headers=headers)
        assert meta.status_code == 200
        assert len(meta.json()["report_types"]) == 10

        for rtype in [
            "sales",
            "purchases",
            "inventory",
            "customers",
            "suppliers",
            "accounting",
            "expenses",
            "hr",
            "payroll",
            "profitability",
        ]:
            res = client.get(
                f"/api/v1/reports/{rtype}?start_date={today.isoformat()}&end_date={today.isoformat()}",
                headers=headers,
            )
            assert res.status_code == 200, f"{rtype}: {res.text}"
            body = res.json()
            assert "kpis" in body and "columns" in body and "rows" in body and "charts" in body

        # Filtered checks (category + department + search)
        sales_cat = client.get(
            f"/api/v1/reports/sales?start_date={today.isoformat()}&end_date={today.isoformat()}&category_id={pcat_id}&search=Acme",
            headers=headers,
        ).json()
        assert len(sales_cat["rows"]) == 1

        exp_dept = client.get(
            f"/api/v1/reports/expenses?start_date={today.isoformat()}&end_date={today.isoformat()}&department_id={dept_id}",
            headers=headers,
        ).json()
        assert len(exp_dept["rows"]) == 1

        # XLSX, CSV, PDF Exports
        xlsx = client.get(
            f"/api/v1/reports/sales/export?format=xlsx&start_date={today.isoformat()}&end_date={today.isoformat()}",
            headers=headers,
        )
        assert xlsx.status_code == 200 and xlsx.content[:2] == b"PK"

        csv_res = client.get(
            f"/api/v1/reports/inventory/export?format=csv&start_date={today.isoformat()}&end_date={today.isoformat()}",
            headers=headers,
        )
        assert csv_res.status_code == 200 and "Router X1" in csv_res.text

        pdf_res = client.get(
            f"/api/v1/reports/profitability/export?format=pdf&start_date={today.isoformat()}&end_date={today.isoformat()}",
            headers=headers,
        )
        assert pdf_res.status_code == 200 and pdf_res.content[:4] == b"%PDF"
    finally:
        if company_id:
            with SessionLocal() as db:
                inv_ids = db.scalars(select(Invoice.id).where(Invoice.company_id == company_id)).all()
                if inv_ids:
                    db.execute(delete(InvoiceItem).where(InvoiceItem.invoice_id.in_(inv_ids)))
                db.execute(delete(Invoice).where(Invoice.company_id == company_id))
                db.execute(delete(Payroll).where(Payroll.company_id == company_id))
                db.execute(delete(Expense).where(Expense.company_id == company_id))
                db.execute(delete(InventoryTransaction).where(InventoryTransaction.company_id == company_id))
                db.execute(delete(WarehouseStock).where(WarehouseStock.company_id == company_id))
                db.execute(delete(Product).where(Product.company_id == company_id))
                db.execute(delete(ProductCategory).where(ProductCategory.company_id == company_id))
                db.execute(delete(Customer).where(Customer.company_id == company_id))
                db.execute(delete(Supplier).where(Supplier.company_id == company_id))
                db.execute(delete(Employee).where(Employee.company_id == company_id))
                db.execute(delete(Department).where(Department.company_id == company_id))
                je_ids = db.scalars(select(JournalEntry.id).where(JournalEntry.company_id == company_id)).all()
                if je_ids:
                    db.execute(delete(JournalEntryLine).where(JournalEntryLine.journal_entry_id.in_(je_ids)))
                db.execute(delete(JournalEntry).where(JournalEntry.company_id == company_id))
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
