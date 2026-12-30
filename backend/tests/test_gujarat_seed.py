from datetime import date, timedelta
from decimal import Decimal
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.seed_gujarat import seed_gujarat_erp_data
from app.main import app
from app.models.accounting import (
    Account,
    ExpenseCategory,
    JournalEntry,
    JournalEntryLine,
)
from app.models.core import (
    AuditLog,
    Company,
    DocumentSequence,
    FinancialYear,
    Notification,
)
from app.models.inventory import (
    InventoryTransaction,
    Product,
    ProductBatch,
    ProductCategory,
    StockTransfer,
    StockTransferItem,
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
from app.routers.inventory import _query_stock_rows
from app.services.accounting_service import (
    generate_balance_sheet,
    generate_profit_and_loss,
    generate_trial_balance,
)


def _cleanup_company_tree(db, company_id: int) -> None:
    db.execute(delete(Notification).where(Notification.company_id == company_id))
    db.execute(delete(AuditLog).where(AuditLog.company_id == company_id))
    db.execute(delete(CreditNote).where(CreditNote.company_id == company_id))
    db.execute(delete(DebitNote).where(DebitNote.company_id == company_id))
    db.execute(delete(Payment).where(Payment.company_id == company_id))

    sr_ids = list(db.scalars(select(SalesReturn.id).where(SalesReturn.company_id == company_id)).all())
    if sr_ids:
        db.execute(delete(SalesReturnItem).where(SalesReturnItem.sales_return_id.in_(sr_ids)))
    db.execute(delete(SalesReturn).where(SalesReturn.company_id == company_id))

    inv_ids = list(db.scalars(select(Invoice.id).where(Invoice.company_id == company_id)).all())
    if inv_ids:
        db.execute(delete(InvoiceItem).where(InvoiceItem.invoice_id.in_(inv_ids)))
    db.execute(delete(Invoice).where(Invoice.company_id == company_id))

    dc_ids = list(db.scalars(select(DeliveryChallan.id).where(DeliveryChallan.company_id == company_id)).all())
    if dc_ids:
        db.execute(delete(DeliveryChallanItem).where(DeliveryChallanItem.challan_id.in_(dc_ids)))
    db.execute(delete(DeliveryChallan).where(DeliveryChallan.company_id == company_id))

    so_ids = list(db.scalars(select(SalesOrder.id).where(SalesOrder.company_id == company_id)).all())
    if so_ids:
        db.execute(delete(SalesItem).where(SalesItem.sales_order_id.in_(so_ids)))
    db.execute(delete(SalesOrder).where(SalesOrder.company_id == company_id))

    sq_ids = list(db.scalars(select(SalesQuotation.id).where(SalesQuotation.company_id == company_id)).all())
    if sq_ids:
        db.execute(delete(SalesQuotationItem).where(SalesQuotationItem.quotation_id.in_(sq_ids)))
    db.execute(delete(SalesQuotation).where(SalesQuotation.company_id == company_id))

    pr_ret_ids = list(db.scalars(select(PurchaseReturn.id).where(PurchaseReturn.company_id == company_id)).all())
    if pr_ret_ids:
        db.execute(delete(PurchaseReturnItem).where(PurchaseReturnItem.purchase_return_id.in_(pr_ret_ids)))
    db.execute(delete(PurchaseReturn).where(PurchaseReturn.company_id == company_id))

    pi_ids = list(db.scalars(select(PurchaseInvoice.id).where(PurchaseInvoice.company_id == company_id)).all())
    if pi_ids:
        db.execute(delete(PurchaseInvoiceItem).where(PurchaseInvoiceItem.purchase_invoice_id.in_(pi_ids)))
    db.execute(delete(PurchaseInvoice).where(PurchaseInvoice.company_id == company_id))

    grn_ids = list(db.scalars(select(GoodsReceipt.id).where(GoodsReceipt.company_id == company_id)).all())
    if grn_ids:
        db.execute(delete(GoodsReceiptItem).where(GoodsReceiptItem.goods_receipt_id.in_(grn_ids)))
    db.execute(delete(GoodsReceipt).where(GoodsReceipt.company_id == company_id))

    po_ids = list(db.scalars(select(PurchaseOrder.id).where(PurchaseOrder.company_id == company_id)).all())
    if po_ids:
        db.execute(delete(PurchaseItem).where(PurchaseItem.purchase_order_id.in_(po_ids)))
    db.execute(delete(PurchaseOrder).where(PurchaseOrder.company_id == company_id))

    preq_ids = list(db.scalars(select(PurchaseRequisition.id).where(PurchaseRequisition.company_id == company_id)).all())
    if preq_ids:
        db.execute(delete(PurchaseRequisitionItem).where(PurchaseRequisitionItem.requisition_id.in_(preq_ids)))
    db.execute(delete(PurchaseRequisition).where(PurchaseRequisition.company_id == company_id))

    trf_ids = list(db.scalars(select(StockTransfer.id).where(StockTransfer.company_id == company_id)).all())
    if trf_ids:
        db.execute(delete(StockTransferItem).where(StockTransferItem.transfer_id.in_(trf_ids)))
    db.execute(delete(StockTransfer).where(StockTransfer.company_id == company_id))

    db.execute(delete(InventoryTransaction).where(InventoryTransaction.company_id == company_id))
    db.execute(delete(ProductBatch).where(ProductBatch.company_id == company_id))
    db.execute(delete(WarehouseStock).where(WarehouseStock.company_id == company_id))
    db.execute(delete(Product).where(Product.company_id == company_id))
    db.execute(delete(ProductCategory).where(ProductCategory.company_id == company_id))
    db.execute(delete(Customer).where(Customer.company_id == company_id))
    db.execute(delete(Supplier).where(Supplier.company_id == company_id))

    je_ids = list(db.scalars(select(JournalEntry.id).where(JournalEntry.company_id == company_id)).all())
    if je_ids:
        db.execute(delete(JournalEntryLine).where(JournalEntryLine.journal_entry_id.in_(je_ids)))
    db.execute(delete(JournalEntry).where(JournalEntry.company_id == company_id))

    db.execute(delete(DocumentSequence).where(DocumentSequence.company_id == company_id))
    db.execute(delete(ExpenseCategory).where(ExpenseCategory.company_id == company_id))
    db.execute(delete(Account).where(Account.company_id == company_id))
    db.execute(delete(Warehouse).where(Warehouse.company_id == company_id))
    db.execute(delete(Unit).where(Unit.company_id == company_id))
    db.execute(delete(FinancialYear).where(FinancialYear.company_id == company_id))
    co = db.scalar(select(Company).where(Company.id == company_id))
    if co:
        db.delete(co)
    db.commit()


def test_seed_gujarat_erp_data_creates_balanced_all_gujarat_workflow_and_is_idempotent():
    code = f"GJ{uuid4().hex[:5].upper()}"
    company_id = None
    try:
        with SessionLocal() as db:
            first = seed_gujarat_erp_data(db, company_code=code)
            company_id = first["company_id"]

            assert first["company_state"] == "Gujarat"
            assert first["warehouses"] == 8
            assert first["categories"] == 8
            assert first["customers"] == 26
            assert first["suppliers"] == 16
            assert first["products"] == 24
            assert first["transactions_seeded_now"] is True

            # Verify idempotency on second run
            second = seed_gujarat_erp_data(db, company_code=code)
            assert second["transactions_seeded_now"] is False

            # Verify accounting integrity: Trial Balance, Balance Sheet, Inventory Valuation vs GL 1200
            today = date.today()
            tb = generate_trial_balance(db, company_id=company_id, as_of_date=today)
            assert tb["is_balanced"] is True
            assert Decimal(tb["total_debit"]) == Decimal(tb["total_credit"])

            bs = generate_balance_sheet(db, company_id=company_id, as_of_date=today)
            assert bs["is_balanced"] is True

            pnl = generate_profit_and_loss(
                db,
                company_id=company_id,
                start_date=today - timedelta(days=90),
                end_date=today,
            )
            assert Decimal(pnl["total_income"]) > Decimal("0.00")

            stock_rows = _query_stock_rows(db, company_id)
            total_val = sum((r.stock_value for r in stock_rows), Decimal("0.00"))
            low_count = sum(1 for r in stock_rows if r.is_low_stock)
            assert total_val > Decimal("0.00")
            assert low_count >= 2

            inv_acc = db.scalar(select(Account).where(Account.company_id == company_id, Account.code == "1200"))
            assert inv_acc is not None
            assert abs(Decimal(str(inv_acc.current_balance)) - total_val) <= Decimal("5.00")

        # Verify API city/state search on seeded Gujarat Customers & Suppliers
        client = TestClient(app)
        app.state.limiter.enabled = False
        settings = get_settings()
        login_res = client.post(
            "/api/v1/auth/login",
            json={"email": settings.FIRST_SUPERADMIN_EMAIL, "password": settings.FIRST_SUPERADMIN_PASSWORD},
        )
        assert login_res.status_code == 200
        hdrs = {"Authorization": f"Bearer {login_res.json()['access_token']}", "X-Company-ID": str(company_id)}

        cust_morbi = client.get("/api/v1/customers?search=Surat", headers=hdrs)
        assert cust_morbi.status_code == 200
        assert any(c["city"] == "Surat" for c in cust_morbi.json()["items"])

        supp_vapi = client.get("/api/v1/suppliers?search=Vapi", headers=hdrs)
        assert supp_vapi.status_code == 200
        assert any(s["city"] == "Vapi" for s in supp_vapi.json()["items"])
    finally:
        if company_id:
            with SessionLocal() as db:
                _cleanup_company_tree(db, company_id)
