from datetime import date
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.permissions import AuthContext, require_permission
from app.models.core import Company
from app.services.reports_service import ReportType, build_report, get_report_filter_metadata
from app.utils.excel import build_csv_response, build_excel_response
from app.utils.pdf import generate_report_pdf

router = APIRouter(prefix="/reports", tags=["Reports & Analytics"])


@router.get("/meta")
def report_metadata(
    ctx: AuthContext = Depends(require_permission("reports", "view")),
    db: Session = Depends(get_db),
):
    return {
        "report_types": [
            {"id": "sales", "label": "Sales Reports"},
            {"id": "purchases", "label": "Purchase Reports"},
            {"id": "inventory", "label": "Inventory Reports"},
            {"id": "customers", "label": "Customer Reports"},
            {"id": "suppliers", "label": "Supplier Reports"},
            {"id": "accounting", "label": "Accounting Reports"},
            {"id": "expenses", "label": "Expense Reports"},
            {"id": "hr", "label": "HR Reports"},
            {"id": "payroll", "label": "Payroll Reports"},
            {"id": "profitability", "label": "Profitability Reports"},
        ],
        "filters": get_report_filter_metadata(db, company_id=ctx.company_id),
    }


@router.get("/{report_type}/export")
def export_report(
    report_type: ReportType,
    format: Literal["xlsx", "csv", "pdf"] = Query(default="xlsx"),
    start_date: date = Query(default_factory=lambda: date.today().replace(day=1)),
    end_date: date = Query(default_factory=date.today),
    department_id: Optional[int] = Query(default=None),
    category_id: Optional[int] = Query(default=None),
    search: Optional[str] = Query(default=None),
    sort_by: Optional[str] = Query(default=None),
    sort_dir: Literal["asc", "desc"] = Query(default="desc"),
    ctx: AuthContext = Depends(require_permission("reports", "view")),
    db: Session = Depends(get_db),
):
    allowed = ctx.has_permission("reports", "export") or (
        format == "pdf" and ctx.has_permission("reports", "print")
    )
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Missing permission: reports:export",
        )

    rep = build_report(
        db,
        company_id=ctx.company_id,
        report_type=report_type,
        start_date=start_date,
        end_date=end_date,
        department_id=department_id,
        category_id=category_id,
        search=search,
        sort_by=sort_by,
        sort_dir=sort_dir,
    )
    cols = rep["columns"]
    headers = [c["label"] for c in cols]
    keys = [c["key"] for c in cols]
    matrix = [[row.get(k) for k in keys] for row in rep["rows"]]

    if format == "csv":
        return build_csv_response(filename=f"{report_type}_report.csv", headers=headers, rows=matrix)
    if format == "pdf":
        company = db.scalar(select(Company).where(Company.id == ctx.company_id))
        pdf_bytes = generate_report_pdf(
            company_name=company.name if company else "ERP.APsolutions",
            report_title=rep["title"],
            period_label=f"{start_date.isoformat()} to {end_date.isoformat()}",
            kpis=rep["kpis"],
            headers=headers,
            rows=matrix,
        )
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{report_type}_report.pdf"'},
        )

    return build_excel_response(
        filename=f"{report_type}_report.xlsx",
        sheet_title=rep["title"],
        headers=headers,
        rows=matrix,
    )


@router.get("/{report_type}")
def get_report(
    report_type: ReportType,
    start_date: date = Query(default_factory=lambda: date.today().replace(day=1)),
    end_date: date = Query(default_factory=date.today),
    department_id: Optional[int] = Query(default=None),
    category_id: Optional[int] = Query(default=None),
    search: Optional[str] = Query(default=None),
    sort_by: Optional[str] = Query(default=None),
    sort_dir: Literal["asc", "desc"] = Query(default="desc"),
    ctx: AuthContext = Depends(require_permission("reports", "view")),
    db: Session = Depends(get_db),
):
    return build_report(
        db,
        company_id=ctx.company_id,
        report_type=report_type,
        start_date=start_date,
        end_date=end_date,
        department_id=department_id,
        category_id=category_id,
        search=search,
        sort_by=sort_by,
        sort_dir=sort_dir,
    )
