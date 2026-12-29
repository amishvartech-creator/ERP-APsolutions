from typing import Optional
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.core import DocumentSequence, FinancialYear


def next_document_number(
    db: Session,
    *,
    company_id: int,
    doc_type: str,
    prefix: str,
    financial_year_id: Optional[int] = None,
    padding: int = 4,
) -> str:
    """Atomically increment and return the next formatted document number using row-level locking."""
    if financial_year_id is None:
        current_fy = db.scalar(
            select(FinancialYear).where(
                FinancialYear.company_id == company_id,
                FinancialYear.is_current.is_(True),
            )
        )
        financial_year_id = current_fy.id if current_fy else None

    stmt = select(DocumentSequence).where(
        DocumentSequence.company_id == company_id,
        DocumentSequence.doc_type == doc_type,
    )
    if financial_year_id is not None:
        stmt = stmt.where(DocumentSequence.financial_year_id == financial_year_id)
    else:
        stmt = stmt.where(DocumentSequence.financial_year_id.is_(None))

    seq = db.scalar(stmt.with_for_update())
    if not seq:
        seq = DocumentSequence(
            company_id=company_id,
            financial_year_id=financial_year_id,
            doc_type=doc_type,
            prefix=prefix,
            current_number=0,
            padding_length=padding,
        )
        db.add(seq)
        db.flush()
        seq = db.scalar(stmt.with_for_update())

    seq.current_number += 1
    return f"{seq.prefix}-{seq.current_number:0{seq.padding_length}d}"
