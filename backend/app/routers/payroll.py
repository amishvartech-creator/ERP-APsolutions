from datetime import date
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.permissions import AuthContext, require_permission
from app.models.hr import Department, Employee, Payroll, SalaryStructure
from app.schemas.payroll import (
    PayrollPayRequest,
    PayrollProcessRequest,
    SalaryStructureCreateRequest,
)
from app.services.payroll_service import (
    approve_payroll,
    build_payslip_pdf_bytes,
    get_payroll_reports,
    pay_payroll,
    process_monthly_payroll,
    upsert_salary_structure,
)
from app.utils.excel import build_excel_response

router = APIRouter(prefix="/payroll", tags=["Payroll"])


@router.get("/structures")
def list_salary_structures(
    employee_id: Optional[int] = Query(default=None),
    ctx: AuthContext = Depends(require_permission("payroll", "view")),
    db: Session = Depends(get_db),
):
    stmt = (
        select(SalaryStructure, Employee.employee_code, Employee.full_name)
        .join(Employee, Employee.id == SalaryStructure.employee_id)
        .where(SalaryStructure.company_id == ctx.company_id, SalaryStructure.is_active.is_(True))
    )
    if employee_id:
        stmt = stmt.where(SalaryStructure.employee_id == employee_id)

    rows = db.execute(stmt.order_by(Employee.full_name.asc(), SalaryStructure.id.desc())).all()
    return [
        {
            "id": s.id,
            "employee_id": s.employee_id,
            "employee_code": ecode,
            "employee_name": ename,
            "basic_salary": s.basic_salary,
            "hra": s.hra,
            "conveyance_allowance": s.conveyance_allowance,
            "special_allowance": s.special_allowance,
            "pf_deduction": s.pf_deduction,
            "tax_deduction": s.tax_deduction,
            "professional_tax": s.professional_tax,
            "overtime_rate_per_hour": s.overtime_rate_per_hour,
            "effective_from": s.effective_from,
            "is_active": s.is_active,
            "monthly_gross": (
                Decimal(str(s.basic_salary))
                + Decimal(str(s.hra))
                + Decimal(str(s.conveyance_allowance))
                + Decimal(str(s.special_allowance))
            ).quantize(Decimal("0.01")),
        }
        for s, ecode, ename in rows
    ]


@router.post("/structures", status_code=status.HTTP_201_CREATED)
def save_salary_structure(
    payload: SalaryStructureCreateRequest,
    ctx: AuthContext = Depends(require_permission("payroll", "create")),
    db: Session = Depends(get_db),
):
    struct = upsert_salary_structure(db, company_id=ctx.company_id, user_id=ctx.user.id, payload=payload)
    return {"id": struct.id, "employee_id": struct.employee_id, "effective_from": struct.effective_from}


@router.post("/process", status_code=status.HTTP_201_CREATED)
def run_payroll_processing(
    payload: PayrollProcessRequest,
    ctx: AuthContext = Depends(require_permission("payroll", "create")),
    db: Session = Depends(get_db),
):
    return process_monthly_payroll(db, company_id=ctx.company_id, user_id=ctx.user.id, payload=payload)


@router.get("/reports")
def payroll_reports(
    pay_month: Optional[int] = Query(default=None, ge=1, le=12),
    pay_year: Optional[int] = Query(default=None, ge=2000, le=2100),
    ctx: AuthContext = Depends(require_permission("payroll", "view")),
    db: Session = Depends(get_db),
):
    return get_payroll_reports(db, company_id=ctx.company_id, pay_month=pay_month, pay_year=pay_year)


@router.get("/export")
def export_payroll_excel(
    pay_month: Optional[int] = Query(default=None, ge=1, le=12),
    pay_year: Optional[int] = Query(default=None, ge=2000, le=2100),
    ctx: AuthContext = Depends(require_permission("payroll", "export")),
    db: Session = Depends(get_db),
):
    stmt = (
        select(Payroll, Employee.employee_code, Employee.full_name, Department.name)
        .join(Employee, Employee.id == Payroll.employee_id)
        .outerjoin(Department, Department.id == Employee.department_id)
        .where(Payroll.company_id == ctx.company_id)
    )
    if pay_month:
        stmt = stmt.where(Payroll.pay_month == pay_month)
    if pay_year:
        stmt = stmt.where(Payroll.pay_year == pay_year)

    rows = db.execute(stmt.order_by(Payroll.pay_year.desc(), Payroll.pay_month.desc(), Payroll.id.desc())).all()
    return build_excel_response(
        filename="payroll_register.xlsx",
        sheet_title="Payroll",
        headers=[
            "Payroll #",
            "Emp Code",
            "Employee",
            "Department",
            "Period",
            "Working",
            "LOP",
            "OT Hrs",
            "Gross",
            "Deductions",
            "Net Salary",
            "Status",
        ],
        rows=[
            [
                p.payroll_number,
                ecode,
                ename,
                dname or "Unassigned",
                f"{p.pay_month:02d}/{p.pay_year}",
                p.working_days,
                p.lop_days,
                p.overtime_hours,
                p.gross_salary,
                p.deductions_total,
                p.net_salary,
                p.status,
            ]
            for p, ecode, ename, dname in rows
        ],
    )


@router.get("")
def list_payroll_runs(
    pay_month: Optional[int] = Query(default=None, ge=1, le=12),
    pay_year: Optional[int] = Query(default=None, ge=2000, le=2100),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    ctx: AuthContext = Depends(require_permission("payroll", "view")),
    db: Session = Depends(get_db),
):
    stmt = (
        select(Payroll, Employee.employee_code, Employee.full_name, Department.name)
        .join(Employee, Employee.id == Payroll.employee_id)
        .outerjoin(Department, Department.id == Employee.department_id)
        .where(Payroll.company_id == ctx.company_id)
    )
    if pay_month:
        stmt = stmt.where(Payroll.pay_month == pay_month)
    if pay_year:
        stmt = stmt.where(Payroll.pay_year == pay_year)
    if status_filter:
        stmt = stmt.where(Payroll.status == status_filter)

    rows = db.execute(stmt.order_by(Payroll.pay_year.desc(), Payroll.pay_month.desc(), Payroll.id.desc())).all()
    return [
        {
            "id": p.id,
            "payroll_number": p.payroll_number,
            "employee_id": p.employee_id,
            "employee_code": ecode,
            "employee_name": ename,
            "department_name": dname,
            "pay_month": p.pay_month,
            "pay_year": p.pay_year,
            "working_days": p.working_days,
            "present_days": p.present_days,
            "leave_days": p.leave_days,
            "lop_days": p.lop_days,
            "overtime_hours": p.overtime_hours,
            "basic_earned": p.basic_earned,
            "allowances_total": p.allowances_total,
            "bonus_amount": p.bonus_amount,
            "overtime_amount": p.overtime_amount,
            "gross_salary": p.gross_salary,
            "deductions_total": p.deductions_total,
            "net_salary": p.net_salary,
            "status": p.status,
            "payment_date": p.payment_date,
            "payment_method": p.payment_method,
            "journal_entry_id": p.journal_entry_id,
            "payslip_url": p.payslip_url,
        }
        for p, ecode, ename, dname in rows
    ]


@router.get("/{payroll_id}")
def get_payroll_detail(
    payroll_id: int,
    ctx: AuthContext = Depends(require_permission("payroll", "view")),
    db: Session = Depends(get_db),
):
    row = db.execute(
        select(Payroll, Employee.employee_code, Employee.full_name)
        .join(Employee, Employee.id == Payroll.employee_id)
        .where(Payroll.id == payroll_id, Payroll.company_id == ctx.company_id)
    ).first()
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payroll record not found")
    p, ecode, ename = row
    return {
        "id": p.id,
        "payroll_number": p.payroll_number,
        "employee_id": p.employee_id,
        "employee_code": ecode,
        "employee_name": ename,
        "pay_month": p.pay_month,
        "pay_year": p.pay_year,
        "working_days": p.working_days,
        "present_days": p.present_days,
        "leave_days": p.leave_days,
        "lop_days": p.lop_days,
        "overtime_hours": p.overtime_hours,
        "basic_earned": p.basic_earned,
        "allowances_total": p.allowances_total,
        "bonus_amount": p.bonus_amount,
        "overtime_amount": p.overtime_amount,
        "gross_salary": p.gross_salary,
        "deductions_total": p.deductions_total,
        "net_salary": p.net_salary,
        "status": p.status,
        "journal_entry_id": p.journal_entry_id,
    }


@router.post("/{payroll_id}/approve")
def approve_payroll_run(
    payroll_id: int,
    ctx: AuthContext = Depends(require_permission("payroll", "approve")),
    db: Session = Depends(get_db),
):
    pr = approve_payroll(db, company_id=ctx.company_id, user_id=ctx.user.id, payroll_id=payroll_id)
    return {
        "id": pr.id,
        "payroll_number": pr.payroll_number,
        "status": pr.status,
        "journal_entry_id": pr.journal_entry_id,
        "payslip_url": pr.payslip_url,
    }


@router.post("/{payroll_id}/pay")
def pay_payroll_run(
    payroll_id: int,
    payload: PayrollPayRequest,
    ctx: AuthContext = Depends(require_permission("payroll", "approve")),
    db: Session = Depends(get_db),
):
    return pay_payroll(db, company_id=ctx.company_id, user_id=ctx.user.id, payroll_id=payroll_id, payload=payload)


@router.get("/{payroll_id}/payslip")
def download_payslip_pdf(
    payroll_id: int,
    ctx: AuthContext = Depends(require_permission("payroll", "print")),
    db: Session = Depends(get_db),
):
    pr, pdf_bytes = build_payslip_pdf_bytes(db, company_id=ctx.company_id, payroll_id=payroll_id)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{pr.payroll_number}.pdf"'},
    )


@router.delete("/{payroll_id}")
def delete_draft_payroll(
    payroll_id: int,
    ctx: AuthContext = Depends(require_permission("payroll", "delete")),
    db: Session = Depends(get_db),
):
    pr = db.scalar(select(Payroll).where(Payroll.id == payroll_id, Payroll.company_id == ctx.company_id))
    if not pr:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payroll record not found")
    if pr.status != "DRAFT":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Only DRAFT payroll can be deleted")
    db.delete(pr)
    db.commit()
    return {"success": True}
