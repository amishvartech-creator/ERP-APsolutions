from datetime import date
from decimal import Decimal
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.seed import seed_initial_data
from app.main import app
from app.models.accounting import Account, ExpenseCategory, JournalEntry, JournalEntryLine
from app.models.core import (
    AuditLog,
    Company,
    DocumentSequence,
    FinancialYear,
    LoginActivity,
    Notification,
    User,
    UserRole,
    UserSession,
)
from app.models.inventory import (
    InventoryTransaction,
    Product,
    Unit,
    Warehouse,
    WarehouseStock,
)
from app.models.parties import Customer, Supplier
from app.models.purchases import (
    GoodsReceipt,
    GoodsReceiptItem,
    PurchaseInvoice,
    PurchaseInvoiceItem,
    PurchaseItem,
    PurchaseOrder,
)
from app.models.sales import Invoice, InvoiceItem, Payment

client = TestClient(app)


def test_phase10_complete_12_step_erp_business_workflow_and_security_checks():
    """
    Phase 10 12-step end-to-end verification:
    1. Register & log in -> create isolated company workspace
    2. Create customer
    3. Create supplier
    4. Add product
    5. Create & approve purchase order
    6. Receive purchased inventory (GRN + purchase bill)
    7. Generate sales invoice
    8. Process customer payment
    9. Verify stock updates
    10. Verify balanced double-entry accounting entries
    11. Generate Trial Balance, Profit & Loss, and Balance Sheet
    12. Export Excel reports (.xlsx)
    Plus security regressions (SQLi resilience, path traversal 404, RBAC 403)
    """
    with SessionLocal() as db:
        seed_initial_data(db)

    settings = get_settings()
    app.state.limiter.enabled = False
    uniq = uuid4().hex[:6].lower()
    email = f"e2e_{uniq}@apsolutions.in"
    today = date.today().isoformat()
    created_user_id = None
    company_id = None

    try:
        # Step 1: Register and log in (Bootstrap role -> Super Admin creates company & assigns admin)
        reg = client.post(
            "/api/v1/auth/register",
            json={
                "email": email,
                "username": f"e2e_{uniq}",
                "full_name": "E2E QA Owner",
                "password": "StrongPassword!123",
            },
        )
        assert reg.status_code == 201
        created_user_id = reg.json()["user"]["id"]

        viewer_login = client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": "StrongPassword!123"},
        )
        assert viewer_login.status_code == 200
        viewer_headers = {"Authorization": f"Bearer {viewer_login.json()['access_token']}"}

        # RBAC check: newly registered 'viewer' user is blocked from creating customers (403)
        assert (
            client.post(
                "/api/v1/customers",
                headers=viewer_headers,
                json={"name": "Blocked Customer"},
            ).status_code
            == 403
        )

        # Admin login & company setup for isolated multi-tenant execution
        admin_login = client.post(
            "/api/v1/auth/login",
            json={
                "email": settings.FIRST_SUPERADMIN_EMAIL,
                "password": settings.FIRST_SUPERADMIN_PASSWORD,
            },
        )
        assert admin_login.status_code == 200
        admin_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}

        co = client.post(
            "/api/v1/companies",
            headers=admin_headers,
            json={
                "code": f"QA{uniq[:4].upper()}",
                "name": f"QA Enterprise {uniq}",
                "state": "Maharashtra",
                "state_code": "27",
            },
        )
        assert co.status_code == 201
        company_id = co.json()["id"]
        headers = {**admin_headers, "X-Company-ID": str(company_id)}

        wh_id = client.get("/api/v1/products/warehouses", headers=headers).json()[0]["id"]
        unit_id = client.get("/api/v1/products/units", headers=headers).json()[0]["id"]

        # Step 2: Create a customer (same state -> INTRA_STATE GST)
        cust = client.post(
            "/api/v1/customers",
            headers=headers,
            json={
                "name": "QA Buyer Pvt Ltd",
                "state": "Maharashtra",
                "credit_limit": "500000.00",
            },
        )
        assert cust.status_code == 201
        cust_id = cust.json()["id"]

        # Security SQLi check: SQL-like search string is safely parameterized
        sqli = client.get("/api/v1/customers?search=' OR '1'='1", headers=headers)
        assert sqli.status_code == 200 and sqli.json()["items"] == []

        # Step 3: Create a supplier
        supp = client.post(
            "/api/v1/suppliers",
            headers=headers,
            json={"name": "QA Supplier Corp", "state": "Maharashtra"},
        )
        assert supp.status_code == 201
        supp_id = supp.json()["id"]

        # Step 4: Add a product (18% GST)
        prod = client.post(
            "/api/v1/products",
            headers=headers,
            json={
                "name": "QA Network Switch",
                "sku": f"QA-SW-{uniq.upper()}",
                "unit_id": unit_id,
                "default_warehouse_id": wh_id,
                "purchase_price": "1000.00",
                "selling_price": "1500.00",
                "gst_rate": "18.00",
                "opening_stock": "0.0000",
                "min_stock_level": "2.0000",
            },
        )
        assert prod.status_code == 201
        prod_id = prod.json()["id"]

        # Step 5: Create and approve Purchase Order (10 units @ 1000)
        po = client.post(
            "/api/v1/purchases/orders",
            headers=headers,
            json={
                "po_date": today,
                "supplier_id": supp_id,
                "warehouse_id": wh_id,
                "items": [{"product_id": prod_id, "quantity": "10.0000", "unit_price": "1000.00", "gst_rate": "18.00"}],
            },
        )
        assert po.status_code == 201
        po_id = po.json()["id"]
        po_item_id = po.json()["items"][0]["id"]
        assert client.post(f"/api/v1/purchases/orders/{po_id}/approve", headers=headers).status_code == 200

        # Step 6: Receive purchased inventory (GRN) + Post Purchase Bill
        grn = client.post(
            "/api/v1/purchases/grns",
            headers=headers,
            json={
                "receipt_date": today,
                "purchase_order_id": po_id,
                "items": [{"purchase_item_id": po_item_id, "received_quantity": "10.0000"}],
            },
        )
        assert grn.status_code == 201
        grn_id = grn.json()["id"]

        pb = client.post(
            "/api/v1/purchases/invoices",
            headers=headers,
            json={
                "bill_date": today,
                "supplier_id": supp_id,
                "purchase_order_id": po_id,
                "goods_receipt_id": grn_id,
                "warehouse_id": wh_id,
                "receive_stock": False,
                "items": [{"product_id": prod_id, "quantity": "10.0000", "unit_price": "1000.00", "gst_rate": "18.00"}],
            },
        )
        assert pb.status_code == 201

        # Step 7: Generate Sales Invoice (4 units @ 1500 + 18% GST = 7080.00)
        inv = client.post(
            "/api/v1/sales/invoices",
            headers=headers,
            json={
                "invoice_date": today,
                "customer_id": cust_id,
                "warehouse_id": wh_id,
                "items": [{"product_id": prod_id, "quantity": "4.0000", "unit_price": "1500.00", "gst_rate": "18.00"}],
            },
        )
        assert inv.status_code == 201
        inv_id = inv.json()["id"]
        assert Decimal(inv.json()["grand_total"]) == Decimal("7080.00")

        # Step 8: Process Customer Payment (full 7080.00)
        pay = client.post(
            "/api/v1/sales/payments",
            headers=headers,
            json={
                "payment_date": today,
                "customer_id": cust_id,
                "invoice_id": inv_id,
                "amount": "7080.00",
                "payment_method": "BANK_TRANSFER",
            },
        )
        assert pay.status_code == 201

        # Step 9: Verify Stock Updates (10 received - 4 sold = 6.0000 units left)
        stocks = client.get("/api/v1/inventory/stocks", headers=headers).json()
        assert Decimal(str(stocks[0]["quantity_on_hand"])) == Decimal("6.0000")

        # Step 10 & 11: Verify Balanced Accounting Entries & Financial Reports
        tb = client.get(f"/api/v1/accounting/reports/trial-balance?as_of_date={today}", headers=headers).json()
        assert tb["is_balanced"] is True
        assert Decimal(tb["total_debit"]) == Decimal(tb["total_credit"])

        pl = client.get(f"/api/v1/accounting/reports/profit-loss?start_date={today}&end_date={today}", headers=headers).json()
        # Net revenue 6000.00 - COGS 4000.00 = Net profit 2000.00
        assert Decimal(pl["total_income"]) == Decimal("6000.00")
        assert Decimal(pl["total_expenses"]) == Decimal("4000.00")
        assert Decimal(pl["net_profit"]) == Decimal("2000.00")

        bs = client.get(f"/api/v1/accounting/reports/balance-sheet?as_of_date={today}", headers=headers).json()
        assert bs["is_balanced"] is True

        # BI Accounting & Profitability reports with real GL entries
        bi_acc = client.get(f"/api/v1/reports/accounting?start_date={today}&end_date={today}", headers=headers)
        assert bi_acc.status_code == 200 and len(bi_acc.json()["rows"]) > 0
        bi_prof = client.get(f"/api/v1/reports/profitability?start_date={today}&end_date={today}", headers=headers)
        assert bi_prof.status_code == 200 and len(bi_prof.json()["rows"]) == 1

        # Step 12: Export Excel Reports
        for ep in [
            "/api/v1/customers/export",
            "/api/v1/inventory/valuation/export",
            "/api/v1/accounting/reports/trial-balance/export",
            f"/api/v1/reports/sales/export?format=xlsx&start_date={today}&end_date={today}",
        ]:
            ex = client.get(ep, headers=headers)
            assert ex.status_code == 200 and ex.content[:2] == b"PK"

        # Security check: path traversal blocked
        assert client.get("/api/v1/auth/avatars/..%2F..%2F.env").status_code in {400, 404}
    finally:
        with SessionLocal() as db:
            if company_id:
                db.execute(delete(Payment).where(Payment.company_id == company_id))
                inv_ids = db.scalars(select(Invoice.id).where(Invoice.company_id == company_id)).all()
                if inv_ids:
                    db.execute(delete(InvoiceItem).where(InvoiceItem.invoice_id.in_(inv_ids)))
                db.execute(delete(Invoice).where(Invoice.company_id == company_id))

                pb_ids = db.scalars(select(PurchaseInvoice.id).where(PurchaseInvoice.company_id == company_id)).all()
                if pb_ids:
                    db.execute(delete(PurchaseInvoiceItem).where(PurchaseInvoiceItem.purchase_invoice_id.in_(pb_ids)))
                db.execute(delete(PurchaseInvoice).where(PurchaseInvoice.company_id == company_id))

                grn_ids = db.scalars(select(GoodsReceipt.id).where(GoodsReceipt.company_id == company_id)).all()
                if grn_ids:
                    db.execute(delete(GoodsReceiptItem).where(GoodsReceiptItem.goods_receipt_id.in_(grn_ids)))
                db.execute(delete(GoodsReceipt).where(GoodsReceipt.company_id == company_id))

                po_ids = db.scalars(select(PurchaseOrder.id).where(PurchaseOrder.company_id == company_id)).all()
                if po_ids:
                    db.execute(delete(PurchaseItem).where(PurchaseItem.purchase_order_id.in_(po_ids)))
                db.execute(delete(PurchaseOrder).where(PurchaseOrder.company_id == company_id))

                db.execute(delete(InventoryTransaction).where(InventoryTransaction.company_id == company_id))
                db.execute(delete(WarehouseStock).where(WarehouseStock.company_id == company_id))
                db.execute(delete(Product).where(Product.company_id == company_id))
                db.execute(delete(Customer).where(Customer.company_id == company_id))
                db.execute(delete(Supplier).where(Supplier.company_id == company_id))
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

            if created_user_id:
                db.execute(delete(LoginActivity).where(LoginActivity.user_id == created_user_id))
                db.execute(delete(UserSession).where(UserSession.user_id == created_user_id))
                db.execute(delete(UserRole).where(UserRole.user_id == created_user_id))
                u = db.scalar(select(User).where(User.id == created_user_id))
                if u:
                    db.delete(u)
            db.commit()
