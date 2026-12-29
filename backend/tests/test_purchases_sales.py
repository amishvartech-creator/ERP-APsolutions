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
from app.models.core import AuditLog, Company, DocumentSequence, FinancialYear, Notification
from app.models.inventory import InventoryTransaction, Product, Unit, Warehouse, WarehouseStock
from app.models.parties import Customer, Supplier
from app.models.purchases import (
    GoodsReceipt,
    GoodsReceiptItem,
    PurchaseInvoice,
    PurchaseInvoiceItem,
    PurchaseItem,
    PurchaseOrder,
    PurchaseRequisition,
    PurchaseRequisitionItem,
    PurchaseReturn,
    PurchaseReturnItem,
)
from app.models.sales import (
    CreditNote,
    DebitNote,
    DeliveryChallan,
    DeliveryChallanItem,
    Invoice,
    InvoiceItem,
    Payment,
    SalesItem,
    SalesOrder,
    SalesQuotation,
    SalesQuotationItem,
    SalesReturn,
    SalesReturnItem,
)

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


def test_full_purchase_and_sales_workflows_with_stock_gst_pdf_and_accounting():
    with SessionLocal() as db:
        seed_initial_data(db)

    base_headers = _superadmin_headers()
    code = f"TR{uuid4().hex[:5].upper()}"
    today = date.today().isoformat()
    company_id = None

    try:
        co_res = client.post(
            "/api/v1/companies",
            headers=base_headers,
            json={"code": code, "name": f"Trade Co {code}", "state": "Maharashtra", "state_code": "27"},
        )
        assert co_res.status_code == 201
        company_id = co_res.json()["id"]
        headers = {**base_headers, "X-Company-ID": str(company_id)}

        wh_id = client.get("/api/v1/inventory/warehouses", headers=headers).json()[0]["id"]
        prod = client.post(
            "/api/v1/products",
            headers=headers,
            json={
                "name": "Managed Switch 24P",
                "sku": f"SW24-{code}",
                "hsn_sac_code": "8517",
                "purchase_price": "1000.00",
                "selling_price": "1500.00",
                "gst_rate": "18.00",
                "min_stock_level": "2",
            },
        ).json()
        prod_id = prod["id"]

        supp = client.post(
            "/api/v1/suppliers",
            headers=headers,
            json={"name": "Interstate Vendor", "state": "Karnataka", "state_code": "29"},
        ).json()
        cust = client.post(
            "/api/v1/customers",
            headers=headers,
            json={"name": "Mumbai Retail Buyer", "email": "buyer@mumbai.in", "state": "Maharashtra", "state_code": "27"},
        ).json()

        # ---------------- PURCHASE WORKFLOW: PR -> PO -> Approve -> GRN -> Bill -> Payment -> Return ----------------
        pr = client.post(
            "/api/v1/purchases/requisitions",
            headers=headers,
            json={"requisition_date": today, "items": [{"product_id": prod_id, "quantity": "10", "estimated_price": "1000"}]},
        )
        assert pr.status_code == 201
        pr_id = pr.json()["id"]
        assert client.post(f"/api/v1/purchases/requisitions/{pr_id}/approve", headers=headers).status_code == 200

        po = client.post(
            "/api/v1/purchases/orders",
            headers=headers,
            json={
                "po_date": today,
                "supplier_id": supp["id"],
                "warehouse_id": wh_id,
                "requisition_id": pr_id,
                "items": [{"product_id": prod_id, "quantity": "10", "unit_price": "1000.00", "gst_rate": "18.00"}],
            },
        )
        assert po.status_code == 201
        po_data = po.json()
        po_item_id = po_data["items"][0]["id"]

        # GRN blocked before PO approval
        blocked_grn = client.post(
            "/api/v1/purchases/grns",
            headers=headers,
            json={
                "receipt_date": today,
                "purchase_order_id": po_data["id"],
                "items": [{"purchase_item_id": po_item_id, "received_quantity": "10"}],
            },
        )
        assert blocked_grn.status_code == 400

        # Approve PO then Receive GRN -> Stock becomes 10
        assert client.post(f"/api/v1/purchases/orders/{po_data['id']}/approve", headers=headers).status_code == 200
        grn = client.post(
            "/api/v1/purchases/grns",
            headers=headers,
            json={
                "receipt_date": today,
                "purchase_order_id": po_data["id"],
                "items": [{"purchase_item_id": po_item_id, "received_quantity": "10", "batch_number": "BATCH-SW1"}],
            },
        )
        assert grn.status_code == 201, grn.text
        assert Decimal(client.get(f"/api/v1/products/{prod_id}", headers=headers).json()["current_stock"]) == Decimal("10.0000")

        # Purchase Invoice (Interstate IGST 18% -> 10,000 + 1,800 = 11,800) linked to GRN
        bill = client.post(
            "/api/v1/purchases/invoices",
            headers=headers,
            json={
                "bill_date": today,
                "supplier_id": supp["id"],
                "warehouse_id": wh_id,
                "purchase_order_id": po_data["id"],
                "goods_receipt_id": grn.json()["id"],
                "receive_stock": False,
                "items": [{"product_id": prod_id, "quantity": "10", "unit_price": "1000.00", "gst_rate": "18.00"}],
            },
        )
        assert bill.status_code == 201, bill.text
        assert Decimal(bill.json()["grand_total"]) == Decimal("11800.00")

        # Partial Supplier Payment (6800 -> balance 5000)
        spay = client.post(
            "/api/v1/purchases/payments",
            headers=headers,
            json={
                "payment_date": today,
                "supplier_id": supp["id"],
                "purchase_invoice_id": bill.json()["id"],
                "amount": "6800.00",
                "payment_method": "BANK_TRANSFER",
            },
        )
        assert spay.status_code == 201

        # Purchase Return of 1 unit -> stock drops from 10 to 9
        pret = client.post(
            "/api/v1/purchases/returns",
            headers=headers,
            json={
                "return_date": today,
                "supplier_id": supp["id"],
                "warehouse_id": wh_id,
                "purchase_invoice_id": bill.json()["id"],
                "reason": "1 defective port",
                "items": [{"product_id": prod_id, "quantity": "1", "unit_price": "1000.00", "gst_rate": "18.00"}],
            },
        )
        assert pret.status_code == 201
        assert Decimal(client.get(f"/api/v1/products/{prod_id}", headers=headers).json()["current_stock"]) == Decimal("9.0000")

        # ---------------- SALES WORKFLOW: Quote -> SO -> Confirm -> Challan -> Invoice + PDF + Email -> Receipt -> Return ----------------
        quo = client.post(
            "/api/v1/sales/quotations",
            headers=headers,
            json={"quotation_date": today, "customer_id": cust["id"], "items": [{"product_id": prod_id, "quantity": "4", "unit_price": "1500.00"}]},
        )
        assert quo.status_code == 201

        so = client.post(
            "/api/v1/sales/orders",
            headers=headers,
            json={
                "order_date": today,
                "customer_id": cust["id"],
                "warehouse_id": wh_id,
                "quotation_id": quo.json()["id"],
                "items": [{"product_id": prod_id, "quantity": "4", "unit_price": "1500.00"}],
            },
        )
        assert so.status_code == 201
        so_data = so.json()
        assert client.post(f"/api/v1/sales/orders/{so_data['id']}/confirm", headers=headers).status_code == 200

        # Delivery Challan dispatches 4 units -> stock drops from 9 to 5
        dc = client.post(
            "/api/v1/sales/challans",
            headers=headers,
            json={
                "challan_date": today,
                "sales_order_id": so_data["id"],
                "items": [{"sales_item_id": so_data["items"][0]["id"], "quantity": "4"}],
            },
        )
        assert dc.status_code == 201
        assert Decimal(client.get(f"/api/v1/products/{prod_id}", headers=headers).json()["current_stock"]) == Decimal("5.0000")

        # Sales Invoice (Intra-State MH -> CGST 9% + SGST 9% = 6000 + 540 + 540 = 7080), deduct_stock=False since Challan dispatched
        inv = client.post(
            "/api/v1/sales/invoices",
            headers=headers,
            json={
                "invoice_date": today,
                "customer_id": cust["id"],
                "warehouse_id": wh_id,
                "sales_order_id": so_data["id"],
                "deduct_stock": False,
                "items": [{"product_id": prod_id, "quantity": "4", "unit_price": "1500.00", "gst_rate": "18.00"}],
            },
        )
        assert inv.status_code == 201, inv.text
        inv_data = inv.json()
        assert inv_data["supply_type"] == "INTRA_STATE"
        assert Decimal(inv_data["cgst_amount"]) == Decimal("540.00")
        assert Decimal(inv_data["sgst_amount"]) == Decimal("540.00")
        assert Decimal(inv_data["grand_total"]) == Decimal("7080.00")

        # PDF Invoice download & Email Invoice
        pdf_res = client.get(f"/api/v1/sales/invoices/{inv_data['id']}/pdf", headers=headers)
        assert pdf_res.status_code == 200
        assert pdf_res.content[:4] == b"%PDF"

        email_res = client.post(f"/api/v1/sales/invoices/{inv_data['id']}/email", headers=headers)
        assert email_res.status_code == 200
        assert email_res.json()["recipient"] == "buyer@mumbai.in"

        # Customer Receipt (3080 -> balance 4000)
        rec = client.post(
            "/api/v1/sales/payments",
            headers=headers,
            json={
                "payment_date": today,
                "customer_id": cust["id"],
                "invoice_id": inv_data["id"],
                "amount": "3080.00",
                "payment_method": "UPI",
            },
        )
        assert rec.status_code == 201

        # Sales Return of 1 unit -> stock increases back from 5 to 6
        sret = client.post(
            "/api/v1/sales/returns",
            headers=headers,
            json={
                "return_date": today,
                "customer_id": cust["id"],
                "warehouse_id": wh_id,
                "invoice_id": inv_data["id"],
                "reason": "Excess order returned",
                "items": [{"product_id": prod_id, "quantity": "1", "unit_price": "1500.00", "gst_rate": "18.00"}],
            },
        )
        assert sret.status_code == 201
        assert Decimal(client.get(f"/api/v1/products/{prod_id}", headers=headers).json()["current_stock"]) == Decimal("6.0000")

        # Verify ALL Journal Entries in this company are strictly balanced (DR == CR)
        with SessionLocal() as db:
            journals = db.scalars(select(JournalEntry).where(JournalEntry.company_id == company_id)).all()
            assert len(journals) >= 6
            for j in journals:
                assert j.total_debit == j.total_credit
                assert j.total_debit > 0
                lines_dr = sum(Decimal(str(ln.debit_amount)) for ln in j.lines)
                lines_cr = sum(Decimal(str(ln.credit_amount)) for ln in j.lines)
                assert lines_dr == j.total_debit
                assert lines_cr == j.total_credit
    finally:
        if company_id:
            with SessionLocal() as db:
                db.execute(delete(Payment).where(Payment.company_id == company_id))
                db.execute(delete(CreditNote).where(CreditNote.company_id == company_id))
                db.execute(delete(DebitNote).where(DebitNote.company_id == company_id))
                sr_ids = db.scalars(select(SalesReturn.id).where(SalesReturn.company_id == company_id)).all()
                if sr_ids:
                    db.execute(delete(SalesReturnItem).where(SalesReturnItem.sales_return_id.in_(sr_ids)))
                db.execute(delete(SalesReturn).where(SalesReturn.company_id == company_id))
                inv_ids = db.scalars(select(Invoice.id).where(Invoice.company_id == company_id)).all()
                if inv_ids:
                    db.execute(delete(InvoiceItem).where(InvoiceItem.invoice_id.in_(inv_ids)))
                db.execute(delete(Invoice).where(Invoice.company_id == company_id))
                dc_ids = db.scalars(select(DeliveryChallan.id).where(DeliveryChallan.company_id == company_id)).all()
                if dc_ids:
                    db.execute(delete(DeliveryChallanItem).where(DeliveryChallanItem.challan_id.in_(dc_ids)))
                db.execute(delete(DeliveryChallan).where(DeliveryChallan.company_id == company_id))
                so_ids = db.scalars(select(SalesOrder.id).where(SalesOrder.company_id == company_id)).all()
                if so_ids:
                    db.execute(delete(SalesItem).where(SalesItem.sales_order_id.in_(so_ids)))
                db.execute(delete(SalesOrder).where(SalesOrder.company_id == company_id))
                sq_ids = db.scalars(select(SalesQuotation.id).where(SalesQuotation.company_id == company_id)).all()
                if sq_ids:
                    db.execute(delete(SalesQuotationItem).where(SalesQuotationItem.quotation_id.in_(sq_ids)))
                db.execute(delete(SalesQuotation).where(SalesQuotation.company_id == company_id))

                pr_ret_ids = db.scalars(select(PurchaseReturn.id).where(PurchaseReturn.company_id == company_id)).all()
                if pr_ret_ids:
                    db.execute(delete(PurchaseReturnItem).where(PurchaseReturnItem.purchase_return_id.in_(pr_ret_ids)))
                db.execute(delete(PurchaseReturn).where(PurchaseReturn.company_id == company_id))
                pi_ids = db.scalars(select(PurchaseInvoice.id).where(PurchaseInvoice.company_id == company_id)).all()
                if pi_ids:
                    db.execute(delete(PurchaseInvoiceItem).where(PurchaseInvoiceItem.purchase_invoice_id.in_(pi_ids)))
                db.execute(delete(PurchaseInvoice).where(PurchaseInvoice.company_id == company_id))
                grn_ids = db.scalars(select(GoodsReceipt.id).where(GoodsReceipt.company_id == company_id)).all()
                if grn_ids:
                    db.execute(delete(GoodsReceiptItem).where(GoodsReceiptItem.goods_receipt_id.in_(grn_ids)))
                db.execute(delete(GoodsReceipt).where(GoodsReceipt.company_id == company_id))
                po_ids = db.scalars(select(PurchaseOrder.id).where(PurchaseOrder.company_id == company_id)).all()
                if po_ids:
                    db.execute(delete(PurchaseItem).where(PurchaseItem.purchase_order_id.in_(po_ids)))
                db.execute(delete(PurchaseOrder).where(PurchaseOrder.company_id == company_id))
                prq_ids = db.scalars(select(PurchaseRequisition.id).where(PurchaseRequisition.company_id == company_id)).all()
                if prq_ids:
                    db.execute(delete(PurchaseRequisitionItem).where(PurchaseRequisitionItem.requisition_id.in_(prq_ids)))
                db.execute(delete(PurchaseRequisition).where(PurchaseRequisition.company_id == company_id))

                je_ids = db.scalars(select(JournalEntry.id).where(JournalEntry.company_id == company_id)).all()
                if je_ids:
                    db.execute(delete(JournalEntryLine).where(JournalEntryLine.journal_entry_id.in_(je_ids)))
                db.execute(delete(JournalEntry).where(JournalEntry.company_id == company_id))
                db.execute(delete(InventoryTransaction).where(InventoryTransaction.company_id == company_id))
                db.execute(delete(WarehouseStock).where(WarehouseStock.company_id == company_id))
                db.execute(delete(Product).where(Product.company_id == company_id))
                db.execute(delete(Customer).where(Customer.company_id == company_id))
                db.execute(delete(Supplier).where(Supplier.company_id == company_id))
                db.execute(delete(Warehouse).where(Warehouse.company_id == company_id))
                db.execute(delete(Unit).where(Unit.company_id == company_id))
                db.execute(delete(Notification).where(Notification.company_id == company_id))
                db.execute(delete(DocumentSequence).where(DocumentSequence.company_id == company_id))
                db.execute(delete(AuditLog).where(AuditLog.company_id == company_id))
                db.execute(delete(ExpenseCategory).where(ExpenseCategory.company_id == company_id))
                db.execute(delete(Account).where(Account.company_id == company_id))
                db.execute(delete(FinancialYear).where(FinancialYear.company_id == company_id))
                co = db.scalar(select(Company).where(Company.id == company_id))
                if co:
                    db.delete(co)
                db.commit()
