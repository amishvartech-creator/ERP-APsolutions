from typing import Any, Optional
from sqlalchemy.orm import Session

from app.models.core import AuditLog


def record_audit_log(
    db: Session,
    *,
    action: str,
    module: str,
    user_id: Optional[int] = None,
    company_id: Optional[int] = None,
    record_id: Optional[int] = None,
    old_values: Optional[dict[str, Any]] = None,
    new_values: Optional[dict[str, Any]] = None,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None,
) -> AuditLog:
    """Append an immutable audit log entry inside the active database transaction."""
    entry = AuditLog(
        company_id=company_id,
        user_id=user_id,
        action=action,
        module=module,
        record_id=record_id,
        old_values=old_values,
        new_values=new_values,
        ip_address=ip_address,
        user_agent=user_agent[:255] if user_agent else None,
    )
    db.add(entry)
    return entry
