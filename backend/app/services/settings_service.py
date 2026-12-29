import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from uuid import uuid4

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppException
from app.models.accounting import Account, Expense, ExpenseCategory
from app.models.core import (
    AuditLog,
    BackupLog,
    Company,
    DocumentSequence,
    FinancialYear,
    LoginActivity,
    SystemSetting,
    User,
)
from app.models.hr import Department, Employee
from app.models.inventory import Product, Warehouse
from app.models.parties import Customer, Supplier
from app.schemas.system import DocumentSequenceUpdateRequest, FinancialYearCreateRequest
from app.services.audit_service import record_audit_log

DEFAULT_SETTINGS: dict[str, dict] = {
    "tax_gst": {
        "gst_enabled": True,
        "default_gst_rate": 18,
        "composite_scheme": False,
        "hsn_mandatory": True,
        "reverse_charge_applicable": False,
    },
    "invoice": {
        "invoice_prefix": "INV",
        "quotation_prefix": "SQ",
        "po_prefix": "PO",
        "default_payment_terms_days": 30,
        "show_gst_breakup": True,
        "invoice_footer_notes": "Thank you for doing business with us.",
    },
    "currency": {
        "currency": "INR",
        "currency_symbol": "₹",
        "decimal_places": 2,
        "number_format": "INDIAN",
    },
    "email": {
        "smtp_host": "",
        "smtp_port": 587,
        "smtp_username": "",
        "smtp_password": "",
        "from_email": "",
        "from_name": "ERP.APsolutions",
        "use_tls": True,
    },
    "security": {
        "access_token_minutes": 30,
        "max_failed_login_attempts": 5,
        "lockout_minutes": 15,
        "require_strong_password": True,
        "audit_logging_enabled": True,
    },
}


def get_all_settings(db: Session, *, company_id: int) -> dict:
    company = db.scalar(select(Company).where(Company.id == company_id))
    stored_rows = list(
        db.scalars(select(SystemSetting).where(SystemSetting.company_id == company_id)).all()
    )
    stored_map = {r.setting_key: r.setting_value for r in stored_rows}

    result = {}
    for group, defaults in DEFAULT_SETTINGS.items():
        merged = {**defaults, **(stored_map.get(group) or {})}
        if group == "invoice" and company:
            merged.setdefault("invoice_prefix", company.invoice_prefix)
            merged["invoice_prefix"] = stored_map.get(group, {}).get("invoice_prefix", company.invoice_prefix)
        if group == "currency" and company:
            merged["currency"] = stored_map.get(group, {}).get("currency", company.currency)
            merged["currency_symbol"] = stored_map.get(group, {}).get("currency_symbol", company.currency_symbol)
        if group == "email" and merged.get("smtp_password"):
            merged["smtp_password"] = "********"
        result[group] = merged
    return result


def update_setting_group(
    db: Session, *, company_id: int, user_id: int, group: str, values: dict
) -> dict:
    if group not in DEFAULT_SETTINGS:
        raise AppException("Unknown settings group", status_code=status.HTTP_404_NOT_FOUND)

    existing = db.scalar(
        select(SystemSetting).where(
            SystemSetting.company_id == company_id,
            SystemSetting.setting_group == group,
            SystemSetting.setting_key == group,
        )
    )
    prior_val = existing.setting_value if existing else {**DEFAULT_SETTINGS[group]}
    cleaned = {**DEFAULT_SETTINGS[group], **prior_val, **values}

    # Preserve stored encrypted/masked password if UI sent placeholder
    if group == "email" and values.get("smtp_password") == "********":
        cleaned["smtp_password"] = prior_val.get("smtp_password", "")

    if existing:
        existing.setting_value = cleaned
        existing.is_encrypted = group == "email" and bool(cleaned.get("smtp_password"))
        existing.updated_by = user_id
    else:
        db.add(
            SystemSetting(
                company_id=company_id,
                setting_group=group,
                setting_key=group,
                setting_value=cleaned,
                is_encrypted=(group == "email" and bool(cleaned.get("smtp_password"))),
                updated_by=user_id,
            )
        )

    company = db.scalar(select(Company).where(Company.id == company_id))
    if company:
        if group == "invoice" and cleaned.get("invoice_prefix"):
            company.invoice_prefix = str(cleaned["invoice_prefix"]).upper()[:16]
        elif group == "currency":
            if cleaned.get("currency"):
                company.currency = str(cleaned["currency"]).upper()[:10]
            if cleaned.get("currency_symbol"):
                company.currency_symbol = str(cleaned["currency_symbol"])[:8]

    record_audit_log(
        db,
        action="UPDATE",
        module="settings",
        user_id=user_id,
        company_id=company_id,
        new_values={"group": group},
    )
    db.commit()
    return get_all_settings(db, company_id=company_id)[group]


def create_financial_year(
    db: Session, *, company_id: int, user_id: int, payload: FinancialYearCreateRequest
) -> FinancialYear:
    if payload.end_date <= payload.start_date:
        raise AppException("end_date must be after start_date", status_code=status.HTTP_400_BAD_REQUEST)
    dup = db.scalar(
        select(FinancialYear).where(
            FinancialYear.company_id == company_id, FinancialYear.name == payload.name.strip()
        )
    )
    if dup:
        raise AppException("Financial year name already exists", status_code=status.HTTP_409_CONFLICT)

    if payload.is_current:
        for fy in db.scalars(select(FinancialYear).where(FinancialYear.company_id == company_id)).all():
            fy.is_current = False
        co = db.scalar(select(Company).where(Company.id == company_id))
        if co:
            co.financial_year = payload.name.strip()

    fy = FinancialYear(
        company_id=company_id,
        name=payload.name.strip(),
        start_date=payload.start_date,
        end_date=payload.end_date,
        is_current=payload.is_current,
        is_closed=False,
    )
    db.add(fy)
    db.flush()
    record_audit_log(
        db,
        action="CREATE",
        module="settings",
        user_id=user_id,
        company_id=company_id,
        record_id=fy.id,
        new_values={"financial_year": fy.name, "is_current": fy.is_current},
    )
    db.commit()
    db.refresh(fy)
    return fy


def activate_financial_year(db: Session, *, company_id: int, user_id: int, fy_id: int) -> FinancialYear:
    target = db.scalar(
        select(FinancialYear).where(FinancialYear.id == fy_id, FinancialYear.company_id == company_id)
    )
    if not target:
        raise AppException("Financial year not found", status_code=status.HTTP_404_NOT_FOUND)
    if target.is_closed:
        raise AppException("Cannot activate a closed financial year", status_code=status.HTTP_400_BAD_REQUEST)

    for fy in db.scalars(select(FinancialYear).where(FinancialYear.company_id == company_id)).all():
        fy.is_current = fy.id == target.id

    co = db.scalar(select(Company).where(Company.id == company_id))
    if co:
        co.financial_year = target.name

    record_audit_log(
        db,
        action="UPDATE",
        module="settings",
        user_id=user_id,
        company_id=company_id,
        record_id=target.id,
        new_values={"active_financial_year": target.name},
    )
    db.commit()
    db.refresh(target)
    return target


def close_financial_year(db: Session, *, company_id: int, user_id: int, fy_id: int) -> FinancialYear:
    target = db.scalar(
        select(FinancialYear).where(FinancialYear.id == fy_id, FinancialYear.company_id == company_id)
    )
    if not target:
        raise AppException("Financial year not found", status_code=status.HTTP_404_NOT_FOUND)
    if target.is_current:
        raise AppException("Switch active financial year before closing this one", status_code=status.HTTP_400_BAD_REQUEST)
    target.is_closed = True
    record_audit_log(
        db,
        action="CLOSE",
        module="settings",
        user_id=user_id,
        company_id=company_id,
        record_id=target.id,
        new_values={"closed_financial_year": target.name},
    )
    db.commit()
    db.refresh(target)
    return target


def update_document_sequence(
    db: Session, *, company_id: int, user_id: int, seq_id: int, payload: DocumentSequenceUpdateRequest
) -> DocumentSequence:
    seq = db.scalar(
        select(DocumentSequence).where(
            DocumentSequence.id == seq_id, DocumentSequence.company_id == company_id
        )
    )
    if not seq:
        raise AppException("Document sequence not found", status_code=status.HTTP_404_NOT_FOUND)
    seq.prefix = payload.prefix.strip().upper()
    seq.padding_length = payload.padding_length
    if payload.current_number is not None:
        seq.current_number = payload.current_number
    record_audit_log(
        db,
        action="UPDATE",
        module="settings",
        user_id=user_id,
        company_id=company_id,
        record_id=seq.id,
        new_values={"doc_type": seq.doc_type, "prefix": seq.prefix},
    )
    db.commit()
    db.refresh(seq)
    return seq


def _row_to_dict(obj) -> dict:
    data = {}
    for col in obj.__table__.columns:
        val = getattr(obj, col.name)
        data[col.name] = val.isoformat() if hasattr(val, "isoformat") else str(val) if isinstance(val, (float,)) else val
    return data


def create_company_backup(
    db: Session, *, company_id: int, user_id: int, notes: Optional[str] = None
) -> BackupLog:
    settings = get_settings()
    backup_dir = Path(settings.UPLOAD_DIR) / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)

    company = db.scalar(select(Company).where(Company.id == company_id))
    if not company:
        raise AppException("Company not found", status_code=status.HTTP_404_NOT_FOUND)

    snapshot = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "company": _row_to_dict(company),
        "financial_years": [_row_to_dict(r) for r in db.scalars(select(FinancialYear).where(FinancialYear.company_id == company_id)).all()],
        "system_settings": [_row_to_dict(r) for r in db.scalars(select(SystemSetting).where(SystemSetting.company_id == company_id)).all()],
        "accounts": [_row_to_dict(r) for r in db.scalars(select(Account).where(Account.company_id == company_id)).all()],
        "customers": [_row_to_dict(r) for r in db.scalars(select(Customer).where(Customer.company_id == company_id)).all()],
        "suppliers": [_row_to_dict(r) for r in db.scalars(select(Supplier).where(Supplier.company_id == company_id)).all()],
        "warehouses": [_row_to_dict(r) for r in db.scalars(select(Warehouse).where(Warehouse.company_id == company_id)).all()],
        "products": [_row_to_dict(r) for r in db.scalars(select(Product).where(Product.company_id == company_id)).all()],
        "departments": [_row_to_dict(r) for r in db.scalars(select(Department).where(Department.company_id == company_id)).all()],
        "employees": [_row_to_dict(r) for r in db.scalars(select(Employee).where(Employee.company_id == company_id)).all()],
        "expense_categories": [_row_to_dict(r) for r in db.scalars(select(ExpenseCategory).where(ExpenseCategory.company_id == company_id)).all()],
        "expenses": [_row_to_dict(r) for r in db.scalars(select(Expense).where(Expense.company_id == company_id)).all()],
    }

    payload_bytes = json.dumps(snapshot, default=str, indent=2).encode("utf-8")
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    filename = f"backup_{company.code.lower()}_{ts}_{uuid4().hex[:6]}.json"
    file_path = backup_dir / filename
    file_path.write_bytes(payload_bytes)

    log = BackupLog(
        company_id=company_id,
        backup_filename=filename,
        file_path=str(file_path),
        size_bytes=len(payload_bytes),
        status="COMPLETED",
        notes=notes or f"Full JSON snapshot for {company.name}",
        created_by=user_id,
    )
    db.add(log)
    db.flush()
    record_audit_log(
        db,
        action="BACKUP",
        module="settings",
        user_id=user_id,
        company_id=company_id,
        record_id=log.id,
        new_values={"filename": filename, "size_bytes": len(payload_bytes)},
    )
    db.commit()
    db.refresh(log)
    return log


def list_audit_logs(
    db: Session,
    *,
    company_id: int,
    module: Optional[str] = None,
    action: Optional[str] = None,
    search: Optional[str] = None,
    limit: int = 100,
) -> list[dict]:
    stmt = (
        select(AuditLog, User.full_name, User.email)
        .outerjoin(User, User.id == AuditLog.user_id)
        .where(AuditLog.company_id == company_id)
    )
    if module:
        stmt = stmt.where(AuditLog.module == module)
    if action:
        stmt = stmt.where(AuditLog.action == action)

    rows = db.execute(stmt.order_by(AuditLog.id.desc()).limit(limit)).all()
    items = []
    for log, uname, uemail in rows:
        item = {
            "id": log.id,
            "module": log.module,
            "action": log.action,
            "record_id": log.record_id,
            "user_name": uname or "System",
            "user_email": uemail or "",
            "new_values": log.new_values,
            "ip_address": log.ip_address,
            "created_at": log.created_at,
        }
        if search and search.strip():
            needle = search.strip().lower()
            blob = f"{item['module']} {item['action']} {item['user_name']} {json.dumps(item['new_values'] or {})}".lower()
            if needle not in blob:
                continue
        items.append(item)
    return items


def list_login_activities(db: Session, *, company_id: int, limit: int = 50) -> list[dict]:
    rows = db.execute(
        select(LoginActivity, User.full_name)
        .outerjoin(User, User.id == LoginActivity.user_id)
        .where(
            (LoginActivity.company_id == company_id) | (LoginActivity.company_id.is_(None))
        )
        .order_by(LoginActivity.id.desc())
        .limit(limit)
    ).all()
    return [
        {
            "id": act.id,
            "user_name": uname or act.email_attempted,
            "email_attempted": act.email_attempted,
            "status": act.status,
            "ip_address": act.ip_address,
            "failure_reason": act.failure_reason,
            "created_at": act.created_at,
        }
        for act, uname in rows
    ]
