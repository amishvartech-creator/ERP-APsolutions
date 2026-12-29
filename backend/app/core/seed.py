from datetime import date
from decimal import Decimal
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models.accounting import Account, ExpenseCategory
from app.models.core import (
    Company,
    FinancialYear,
    Permission,
    Role,
    RolePermission,
    User,
    UserRole,
)
from app.models.inventory import Unit, Warehouse

MODULES = [
    "dashboard",
    "companies",
    "users",
    "roles",
    "customers",
    "suppliers",
    "products",
    "inventory",
    "purchases",
    "sales",
    "accounting",
    "expenses",
    "employees",
    "payroll",
    "reports",
    "notifications",
    "settings",
    "audit_logs",
]

ACTIONS = ["view", "create", "edit", "delete", "approve", "export", "print"]

ROLE_DEFINITIONS = {
    "super_admin": ("Super Admin", "Full multi-company platform administrator", {m: ACTIONS for m in MODULES}),
    "admin": ("Admin", "Company administrator across all business modules", {m: ACTIONS for m in MODULES}),
    "manager": (
        "Manager",
        "Operational manager with approval and reporting authority",
        {
            "dashboard": ["view", "export"],
            "customers": ["view", "create", "edit", "export", "print"],
            "suppliers": ["view", "create", "edit", "export", "print"],
            "products": ["view", "create", "edit", "export"],
            "inventory": ["view", "create", "edit", "approve", "export"],
            "purchases": ["view", "create", "edit", "approve", "export", "print"],
            "sales": ["view", "create", "edit", "approve", "export", "print"],
            "accounting": ["view", "export", "print"],
            "expenses": ["view", "create", "edit", "approve", "export"],
            "employees": ["view", "export"],
            "payroll": ["view", "approve", "export"],
            "reports": ["view", "export", "print"],
            "notifications": ["view", "edit"],
        },
    ),
    "accountant": (
        "Accountant",
        "Finance, GST, journal, ledger, and statutory reporting role",
        {
            "dashboard": ["view", "export"],
            "customers": ["view", "export", "print"],
            "suppliers": ["view", "export", "print"],
            "purchases": ["view", "approve", "export", "print"],
            "sales": ["view", "approve", "export", "print"],
            "accounting": ACTIONS,
            "expenses": ["view", "create", "edit", "approve", "export", "print"],
            "payroll": ["view", "approve", "export", "print"],
            "reports": ["view", "export", "print"],
            "notifications": ["view", "edit"],
        },
    ),
    "sales_executive": (
        "Sales Executive",
        "Customers, quotations, sales orders, invoices, and receipts",
        {
            "dashboard": ["view"],
            "customers": ["view", "create", "edit", "export", "print"],
            "products": ["view"],
            "inventory": ["view"],
            "sales": ["view", "create", "edit", "export", "print"],
            "reports": ["view", "export", "print"],
            "notifications": ["view", "edit"],
        },
    ),
    "purchase_executive": (
        "Purchase Executive",
        "Suppliers, requisitions, purchase orders, GRN, and purchase bills",
        {
            "dashboard": ["view"],
            "suppliers": ["view", "create", "edit", "export", "print"],
            "products": ["view"],
            "inventory": ["view"],
            "purchases": ["view", "create", "edit", "export", "print"],
            "reports": ["view", "export", "print"],
            "notifications": ["view", "edit"],
        },
    ),
    "inventory_manager": (
        "Inventory Manager",
        "Products, warehouses, stock transfers, adjustments, and batches",
        {
            "dashboard": ["view"],
            "products": ["view", "create", "edit", "delete", "export", "print"],
            "inventory": ACTIONS,
            "purchases": ["view", "create", "print"],
            "sales": ["view", "print"],
            "reports": ["view", "export", "print"],
            "notifications": ["view", "edit"],
        },
    ),
    "hr_manager": (
        "HR Manager",
        "Departments, employees, attendance, leave approvals, and payroll",
        {
            "dashboard": ["view"],
            "employees": ACTIONS,
            "payroll": ACTIONS,
            "expenses": ["view", "approve"],
            "reports": ["view", "export", "print"],
            "notifications": ["view", "edit"],
        },
    ),
    "employee": (
        "Employee",
        "Self-service attendance, leave requests, and payslips",
        {
            "dashboard": ["view"],
            "employees": ["view"],
            "payroll": ["view", "print"],
            "expenses": ["view", "create"],
            "notifications": ["view", "edit"],
        },
    ),
    "viewer": (
        "Viewer",
        "Read-only visibility across permitted operational reports",
        {
            "dashboard": ["view"],
            "customers": ["view"],
            "suppliers": ["view"],
            "products": ["view"],
            "inventory": ["view"],
            "purchases": ["view"],
            "sales": ["view"],
            "reports": ["view", "print"],
            "notifications": ["view"],
        },
    ),
}

DEFAULT_CHART_OF_ACCOUNTS = [
    ("1001", "Cash in Hand", "ASSET", "CASH", "DEBIT", True),
    ("1010", "Primary Bank Account", "ASSET", "BANK", "DEBIT", True),
    ("1100", "Accounts Receivable", "ASSET", "AR", "DEBIT", True),
    ("1200", "Inventory Asset", "ASSET", "INVENTORY", "DEBIT", True),
    ("1300", "Input CGST", "ASSET", "TAX_INPUT", "DEBIT", True),
    ("1310", "Input SGST", "ASSET", "TAX_INPUT", "DEBIT", True),
    ("1320", "Input IGST", "ASSET", "TAX_INPUT", "DEBIT", True),
    ("2000", "Accounts Payable", "LIABILITY", "AP", "CREDIT", True),
    ("2050", "Goods Received Not Invoiced (GRNI)", "LIABILITY", "GRNI", "CREDIT", True),
    ("2100", "Output CGST", "LIABILITY", "TAX_OUTPUT", "CREDIT", True),
    ("2110", "Output SGST", "LIABILITY", "TAX_OUTPUT", "CREDIT", True),
    ("2120", "Output IGST", "LIABILITY", "TAX_OUTPUT", "CREDIT", True),
    ("2200", "Salaries Payable", "LIABILITY", "PAYROLL_PAYABLE", "CREDIT", True),
    ("2210", "Statutory Deductions Payable", "LIABILITY", "STATUTORY_PAYABLE", "CREDIT", True),
    ("3000", "Owner Equity & Retained Earnings", "EQUITY", "EQUITY", "CREDIT", True),
    ("4000", "Sales Revenue", "INCOME", "SALES", "CREDIT", True),
    ("4100", "Sales Returns & Allowances", "INCOME", "SALES_RETURN", "DEBIT", True),
    ("5000", "Cost of Goods Sold (COGS)", "EXPENSE", "COGS", "DEBIT", True),
    ("5100", "Salaries & Wages Expense", "EXPENSE", "PAYROLL_EXPENSE", "DEBIT", True),
    ("5200", "Office & Admin Expenses", "EXPENSE", "OPERATING_EXPENSE", "DEBIT", True),
    ("5210", "Utilities & Rent Expense", "EXPENSE", "OPERATING_EXPENSE", "DEBIT", True),
    ("5220", "Travel & Conveyance Expense", "EXPENSE", "OPERATING_EXPENSE", "DEBIT", True),
]


def seed_company_defaults(db: Session, company_id: int) -> None:
    """Seed default financial year, warehouse, units, Chart of Accounts, and expense categories."""
    fy = db.scalar(
        select(FinancialYear).where(FinancialYear.company_id == company_id, FinancialYear.name == "2026-27")
    )
    if not fy:
        db.add(
            FinancialYear(
                company_id=company_id,
                name="2026-27",
                start_date=date(2026, 4, 1),
                end_date=date(2027, 3, 31),
                is_current=True,
                is_closed=False,
            )
        )

    wh = db.scalar(select(Warehouse).where(Warehouse.company_id == company_id, Warehouse.code == "MAIN"))
    if not wh:
        db.add(
            Warehouse(
                company_id=company_id,
                code="MAIN",
                name="Main Central Warehouse",
                city="Mumbai",
                state="Maharashtra",
                is_default=True,
                is_active=True,
            )
        )

    for name, short_name, allow_dec in [
        ("Pieces", "PCS", False),
        ("Numbers", "NOS", False),
        ("Kilograms", "KG", True),
        ("Box", "BOX", False),
        ("Litres", "LTR", True),
    ]:
        exists = db.scalar(select(Unit).where(Unit.company_id == company_id, Unit.short_name == short_name))
        if not exists:
            db.add(Unit(company_id=company_id, name=name, short_name=short_name, allow_decimal=allow_dec))

    account_map: dict[str, Account] = {}
    for code, name, acc_type, sub_type, normal_bal, is_sys in DEFAULT_CHART_OF_ACCOUNTS:
        acc = db.scalar(select(Account).where(Account.company_id == company_id, Account.code == code))
        if not acc:
            acc = Account(
                company_id=company_id,
                code=code,
                name=name,
                account_type=acc_type,
                sub_type=sub_type,
                normal_balance=normal_bal,
                is_system=is_sys,
                is_active=True,
                opening_balance=Decimal("0.00"),
                current_balance=Decimal("0.00"),
            )
            db.add(acc)
            db.flush()
        account_map[code] = acc

    for code, name, acc_code in [
        ("OFFICE", "Office & Stationery", "5200"),
        ("UTILITIES", "Rent & Utilities", "5210"),
        ("TRAVEL", "Travel & Conveyance", "5220"),
    ]:
        cat = db.scalar(
            select(ExpenseCategory).where(ExpenseCategory.company_id == company_id, ExpenseCategory.code == code)
        )
        if not cat:
            db.add(
                ExpenseCategory(
                    company_id=company_id,
                    code=code,
                    name=name,
                    default_account_id=account_map[acc_code].id,
                    is_active=True,
                )
            )


def seed_initial_data(db: Session) -> dict:
    """Idempotently seed system permissions, 10 standard roles, default company, and Super Admin."""
    settings = get_settings()

    perm_map: dict[str, Permission] = {}
    for module in MODULES:
        for action in ACTIONS:
            code = f"{module}:{action}"
            perm = db.scalar(select(Permission).where(Permission.code == code))
            if not perm:
                perm = Permission(
                    module=module,
                    action=action,
                    code=code,
                    description=f"Allow {action} on {module}",
                )
                db.add(perm)
                db.flush()
            perm_map[code] = perm

    role_map: dict[str, Role] = {}
    for slug, (name, desc, matrix) in ROLE_DEFINITIONS.items():
        role = db.scalar(select(Role).where(Role.company_id.is_(None), Role.slug == slug))
        if not role:
            role = Role(company_id=None, name=name, slug=slug, description=desc, is_system=True)
            db.add(role)
            db.flush()
        role_map[slug] = role

        existing_perm_ids = {
            rp.permission_id
            for rp in db.scalars(select(RolePermission).where(RolePermission.role_id == role.id)).all()
        }
        for mod, allowed_actions in matrix.items():
            for act in allowed_actions:
                perm_obj = perm_map[f"{mod}:{act}"]
                if perm_obj.id not in existing_perm_ids:
                    db.add(RolePermission(role_id=role.id, permission_id=perm_obj.id))
                    existing_perm_ids.add(perm_obj.id)

    company = db.scalar(select(Company).where(Company.code == "APSOL"))
    if not company:
        company = Company(
            code="APSOL",
            name=settings.FIRST_COMPANY_NAME,
            state="Maharashtra",
            state_code="27",
            country="India",
            financial_year="2026-27",
            currency="INR",
            currency_symbol="₹",
            timezone="Asia/Kolkata",
            invoice_prefix="INV",
            is_active=True,
        )
        db.add(company)
        db.flush()

    seed_company_defaults(db, company.id)

    admin_user = db.scalar(select(User).where(User.email == settings.FIRST_SUPERADMIN_EMAIL))
    if not admin_user:
        admin_user = User(
            email=settings.FIRST_SUPERADMIN_EMAIL,
            username="superadmin",
            password_hash=hash_password(settings.FIRST_SUPERADMIN_PASSWORD),
            full_name="System Super Admin",
            is_active=True,
            is_verified=True,
            is_super_admin=True,
            default_company_id=company.id,
        )
        db.add(admin_user)
        db.flush()

    super_role = role_map["super_admin"]
    ur = db.scalar(
        select(UserRole).where(
            UserRole.user_id == admin_user.id,
            UserRole.role_id == super_role.id,
            UserRole.company_id == company.id,
        )
    )
    if not ur:
        db.add(UserRole(user_id=admin_user.id, role_id=super_role.id, company_id=company.id))

    db.commit()
    return {
        "permissions": len(perm_map),
        "roles": len(role_map),
        "company_id": company.id,
        "superadmin_email": admin_user.email,
    }


if __name__ == "__main__":
    with SessionLocal() as session:
        summary = seed_initial_data(session)
        print("Seed completed:", summary)
