from sqlalchemy import inspect, select, text

from app.core.database import SessionLocal, engine
from app.core.security import verify_password
from app.core.seed import seed_initial_data
from app.models.accounting import Account
from app.models.core import Company, Permission, Role, User


def test_alembic_migrated_all_tables_in_mysql():
    inspector = inspect(engine)
    table_names = set(inspector.get_table_names())
    required_tables = {
        "alembic_version",
        "companies",
        "users",
        "roles",
        "permissions",
        "user_roles",
        "role_permissions",
        "customers",
        "suppliers",
        "products",
        "product_categories",
        "units",
        "warehouses",
        "inventory_transactions",
        "purchase_orders",
        "purchase_items",
        "goods_receipts",
        "sales_orders",
        "sales_items",
        "invoices",
        "invoice_items",
        "payments",
        "accounts",
        "journal_entries",
        "journal_entry_lines",
        "expenses",
        "expense_categories",
        "employees",
        "departments",
        "attendance",
        "leave_requests",
        "payroll",
        "notifications",
        "audit_logs",
    }
    missing = required_tables - table_names
    assert not missing, f"Missing migrated tables: {missing}"
    assert len(table_names) >= 67


def test_seed_initial_data_is_idempotent_and_populates_rbac_and_coa():
    with SessionLocal() as db:
        summary = seed_initial_data(db)
        assert summary["permissions"] == 126
        assert summary["roles"] == 10

        roles_count = db.execute(text("SELECT COUNT(*) FROM roles")).scalar_one()
        perms_count = db.execute(text("SELECT COUNT(*) FROM permissions")).scalar_one()
        coa_count = db.execute(
            text("SELECT COUNT(*) FROM accounts WHERE company_id = :cid"),
            {"cid": summary["company_id"]},
        ).scalar_one()
        assert roles_count >= 10
        assert perms_count == 126
        assert coa_count >= 22

        admin = db.scalar(select(User).where(User.email == summary["superadmin_email"]))
        assert admin is not None
        assert admin.is_super_admin is True
        assert admin.password_hash.startswith("$argon2")
        assert verify_password("Admin@Erp2026!", admin.password_hash) is True

        company = db.scalar(select(Company).where(Company.id == summary["company_id"]))
        assert company is not None
        assert company.code == "APSOL"
