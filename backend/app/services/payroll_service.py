import calendar
from datetime import date, timedelta
from decimal import Decimal
from typing import Optional

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.core.security import utcnow_naive
from app.models.accounting import Account
from app.models.core import Company, Notification
from app.models.hr import (
    Attendance,
    Department,
    Designation,
    Employee,
    LeaveRequest,
    Payroll,
    SalaryStructure,
)
from app.schemas.payroll import (
    PayrollPayRequest,
    PayrollProcessRequest,
    SalaryStructureCreateRequest,
)
from app.services.accounting_helper import get_account_by_code, post_balanced_journal_entry
from app.services.audit_service import record_audit_log
from app.utils.pdf import generate_payslip_pdf
from app.utils.sequences import next_document_number


def upsert_salary_structure(
    db: Session, *, company_id: int, user_id: int, payload: SalaryStructureCreateRequest
) -> SalaryStructure:
    emp = db.scalar(
        select(Employee).where(
            Employee.id == payload.employee_id,
            Employee.company_id == company_id,
            Employee.deleted_at.is_(None),
        )
    )
    if not emp:
        raise AppException("Employee not found", status_code=status.HTTP_404_NOT_FOUND)

    if payload.is_active:
        prev = list(
            db.scalars(
                select(SalaryStructure).where(
                    SalaryStructure.company_id == company_id,
                    SalaryStructure.employee_id == emp.id,
                    SalaryStructure.is_active.is_(True),
                )
            ).all()
        )
        for p in prev:
            p.is_active = False

    struct = SalaryStructure(
        company_id=company_id,
        employee_id=emp.id,
        basic_salary=payload.basic_salary,
        hra=payload.hra,
        conveyance_allowance=payload.conveyance_allowance,
        special_allowance=payload.special_allowance,
        pf_deduction=payload.pf_deduction,
        tax_deduction=payload.tax_deduction,
        professional_tax=payload.professional_tax,
        overtime_rate_per_hour=payload.overtime_rate_per_hour,
        effective_from=payload.effective_from,
        is_active=payload.is_active,
    )
    db.add(struct)

    monthly_gross = (
        Decimal(str(payload.basic_salary))
        + Decimal(str(payload.hra))
        + Decimal(str(payload.conveyance_allowance))
        + Decimal(str(payload.special_allowance))
    ).quantize(Decimal("0.01"))
    if payload.is_active:
        emp.salary = monthly_gross

    db.flush()
    record_audit_log(
        db,
        action="CREATE",
        module="payroll",
        user_id=user_id,
        company_id=company_id,
        record_id=struct.id,
        new_values={"employee_id": emp.id, "monthly_gross": str(monthly_gross)},
    )
    db.commit()
    db.refresh(struct)
    return struct


def calculate_employee_month_attendance(
    db: Session,
    *,
    company_id: int,
    employee_id: int,
    pay_month: int,
    pay_year: int,
    working_days: Decimal,
) -> dict[str, Decimal]:
    last_day = calendar.monthrange(pay_year, pay_month)[1]
    month_start = date(pay_year, pay_month, 1)
    month_end = date(pay_year, pay_month, last_day)

    att_rows = list(
        db.scalars(
            select(Attendance).where(
                Attendance.company_id == company_id,
                Attendance.employee_id == employee_id,
                Attendance.attendance_date >= month_start,
                Attendance.attendance_date <= month_end,
            )
        ).all()
    )

    approved_leaves = list(
        db.scalars(
            select(LeaveRequest).where(
                LeaveRequest.company_id == company_id,
                LeaveRequest.employee_id == employee_id,
                LeaveRequest.status == "APPROVED",
                LeaveRequest.start_date <= month_end,
                LeaveRequest.end_date >= month_start,
            )
        ).all()
    )

    paid_leave_dates: set[date] = set()
    unpaid_leave_dates: set[date] = set()
    paid_leave_days = Decimal("0.00")
    unpaid_leave_days = Decimal("0.00")

    for lv in approved_leaves:
        cur = max(lv.start_date, month_start)
        end = min(lv.end_date, month_end)
        span_days = Decimal(str((end - cur).days + 1))
        effective_days = (
            min(span_days, Decimal(str(lv.days_count)))
            if lv.start_date == lv.end_date
            else span_days
        )
        if lv.leave_type == "UNPAID":
            unpaid_leave_days += effective_days
            d = cur
            while d <= end:
                unpaid_leave_dates.add(d)
                d += timedelta(days=1)
        else:
            paid_leave_days += effective_days
            d = cur
            while d <= end:
                paid_leave_dates.add(d)
                d += timedelta(days=1)

    absent_days = Decimal("0.00")
    overtime_hours = Decimal("0.00")
    for att in att_rows:
        overtime_hours += Decimal(str(att.overtime_hours or "0.00"))
        if att.status == "ABSENT" and att.attendance_date not in paid_leave_dates and att.attendance_date not in unpaid_leave_dates:
            absent_days += Decimal("1.00")
        elif att.status == "HALF_DAY" and att.attendance_date not in paid_leave_dates:
            absent_days += Decimal("0.50")

    lop_days = min(working_days, (absent_days + unpaid_leave_days).quantize(Decimal("0.01")))
    payable_days = max(Decimal("0.00"), (working_days - lop_days).quantize(Decimal("0.01")))
    present_days = max(Decimal("0.00"), (payable_days - min(payable_days, paid_leave_days)).quantize(Decimal("0.01")))

    return {
        "working_days": working_days.quantize(Decimal("0.01")),
        "present_days": present_days,
        "leave_days": paid_leave_days.quantize(Decimal("0.01")),
        "lop_days": lop_days,
        "payable_days": payable_days,
        "overtime_hours": overtime_hours.quantize(Decimal("0.01")),
    }


def process_monthly_payroll(
    db: Session, *, company_id: int, user_id: int, payload: PayrollProcessRequest
) -> dict:
    stmt = select(Employee).where(
        Employee.company_id == company_id,
        Employee.deleted_at.is_(None),
        Employee.employment_status.in_(["ACTIVE", "PROBATION", "ON_LEAVE"]),
    )
    if payload.employee_ids:
        stmt = stmt.where(Employee.id.in_(payload.employee_ids))
    employees = list(db.scalars(stmt.order_by(Employee.id.asc())).all())
    if not employees:
        raise AppException("No eligible active employees found for payroll", status_code=status.HTTP_400_BAD_REQUEST)

    created: list[Payroll] = []
    skipped_count = 0

    for emp in employees:
        already = db.scalar(
            select(Payroll).where(
                Payroll.company_id == company_id,
                Payroll.employee_id == emp.id,
                Payroll.pay_month == payload.pay_month,
                Payroll.pay_year == payload.pay_year,
            )
        )
        if already:
            skipped_count += 1
            continue

        struct = db.scalar(
            select(SalaryStructure)
            .where(
                SalaryStructure.company_id == company_id,
                SalaryStructure.employee_id == emp.id,
                SalaryStructure.is_active.is_(True),
            )
            .order_by(SalaryStructure.effective_from.desc(), SalaryStructure.id.desc())
        )
        if struct:
            basic_base = Decimal(str(struct.basic_salary))
            allowances_base = (
                Decimal(str(struct.hra))
                + Decimal(str(struct.conveyance_allowance))
                + Decimal(str(struct.special_allowance))
            )
            deductions_base = (
                Decimal(str(struct.pf_deduction))
                + Decimal(str(struct.tax_deduction))
                + Decimal(str(struct.professional_tax))
            )
            ot_rate = Decimal(str(struct.overtime_rate_per_hour))
        elif Decimal(str(emp.salary or 0)) > 0:
            basic_base = Decimal(str(emp.salary))
            allowances_base = Decimal("0.00")
            deductions_base = Decimal("0.00")
            ot_rate = Decimal("0.00")
        else:
            if payload.employee_ids:
                raise AppException(
                    f"Salary structure or base salary missing for {emp.full_name}",
                    status_code=status.HTTP_400_BAD_REQUEST,
                )
            skipped_count += 1
            continue

        att_calc = calculate_employee_month_attendance(
            db,
            company_id=company_id,
            employee_id=emp.id,
            pay_month=payload.pay_month,
            pay_year=payload.pay_year,
            working_days=payload.working_days,
        )

        proration = (
            att_calc["payable_days"] / att_calc["working_days"]
            if att_calc["working_days"] > 0
            else Decimal("0")
        )
        basic_earned = (basic_base * proration).quantize(Decimal("0.01"))
        allowances_total = (allowances_base * proration).quantize(Decimal("0.01"))
        overtime_amount = (att_calc["overtime_hours"] * ot_rate).quantize(Decimal("0.01"))
        bonus_raw = payload.bonus_map.get(str(emp.id), Decimal("0.00"))
        bonus_amount = Decimal(str(bonus_raw or "0.00")).quantize(Decimal("0.01"))

        gross_salary = (basic_earned + allowances_total + overtime_amount + bonus_amount).quantize(Decimal("0.01"))
        deductions_total = (
            min(gross_salary, deductions_base).quantize(Decimal("0.01"))
            if gross_salary > 0
            else Decimal("0.00")
        )
        net_salary = (gross_salary - deductions_total).quantize(Decimal("0.01"))

        pay_num = next_document_number(db, company_id=company_id, doc_type="PAYROLL", prefix="PAY")
        pr = Payroll(
            company_id=company_id,
            payroll_number=pay_num,
            employee_id=emp.id,
            pay_month=payload.pay_month,
            pay_year=payload.pay_year,
            working_days=att_calc["working_days"],
            present_days=att_calc["present_days"],
            leave_days=att_calc["leave_days"],
            lop_days=att_calc["lop_days"],
            overtime_hours=att_calc["overtime_hours"],
            basic_earned=basic_earned,
            allowances_total=allowances_total,
            bonus_amount=bonus_amount,
            overtime_amount=overtime_amount,
            gross_salary=gross_salary,
            deductions_total=deductions_total,
            net_salary=net_salary,
            status="DRAFT",
            created_by=user_id,
        )
        db.add(pr)
        db.flush()
        created.append(pr)

    if created:
        record_audit_log(
            db,
            action="PROCESS",
            module="payroll",
            user_id=user_id,
            company_id=company_id,
            new_values={
                "period": f"{payload.pay_year}-{payload.pay_month:02d}",
                "processed_count": len(created),
            },
        )
    db.commit()
    for pr in created:
        db.refresh(pr)
    return {"processed_count": len(created), "skipped_count": skipped_count, "payroll_ids": [c.id for c in created]}


def approve_payroll(
    db: Session, *, company_id: int, user_id: int, payroll_id: int
) -> Payroll:
    pr = db.scalar(
        select(Payroll)
        .where(Payroll.id == payroll_id, Payroll.company_id == company_id)
        .with_for_update()
    )
    if not pr:
        raise AppException("Payroll record not found", status_code=status.HTTP_404_NOT_FOUND)
    if pr.status != "DRAFT":
        raise AppException(f"Payroll already {pr.status}", status_code=status.HTTP_400_BAD_REQUEST)

    emp = db.scalar(select(Employee).where(Employee.id == pr.employee_id))

    if Decimal(str(pr.gross_salary)) > 0:
        sal_exp_acc = get_account_by_code(db, company_id, "5100")
        sal_pay_acc = get_account_by_code(db, company_id, "2200")
        lines = [
            {
                "account_id": sal_exp_acc.id,
                "debit": pr.gross_salary,
                "credit": Decimal("0.00"),
                "description": f"{pr.payroll_number} Gross Salary ({emp.full_name if emp else ''})",
            },
            {
                "account_id": sal_pay_acc.id,
                "debit": Decimal("0.00"),
                "credit": pr.net_salary,
                "description": f"{pr.payroll_number} Net Salary Payable",
            },
        ]
        if Decimal(str(pr.deductions_total)) > 0:
            stat_pay_acc = get_account_by_code(db, company_id, "2210")
            lines.append(
                {
                    "account_id": stat_pay_acc.id,
                    "debit": Decimal("0.00"),
                    "credit": pr.deductions_total,
                    "description": f"{pr.payroll_number} PF/TDS/PT Deductions",
                }
            )
        je = post_balanced_journal_entry(
            db,
            company_id=company_id,
            entry_date=date.today(),
            voucher_type="PAYROLL",
            narration=f"Payroll Accrual {pr.payroll_number} ({pr.pay_month:02d}/{pr.pay_year})",
            reference_type="PAYROLL",
            reference_id=pr.id,
            created_by=user_id,
            lines=lines,
        )
        pr.journal_entry_id = je.id

    pr.status = "APPROVED"
    pr.approved_by = user_id
    pr.approved_at = utcnow_naive()
    pr.payslip_url = f"/api/v1/payroll/{pr.id}/payslip"

    db.add(
        Notification(
            company_id=company_id,
            category="PAYROLL",
            title=f"Payroll Approved: {pr.payroll_number}",
            message=f"Net payable {pr.net_salary} for {emp.full_name if emp else 'Employee'} ({pr.pay_month:02d}/{pr.pay_year}).",
            reference_type="PAYROLL",
            reference_id=pr.id,
        )
    )
    record_audit_log(
        db,
        action="APPROVE",
        module="payroll",
        user_id=user_id,
        company_id=company_id,
        record_id=pr.id,
        new_values={"payroll_number": pr.payroll_number, "journal_entry_id": pr.journal_entry_id},
    )
    db.commit()
    db.refresh(pr)
    return pr


def pay_payroll(
    db: Session, *, company_id: int, user_id: int, payroll_id: int, payload: PayrollPayRequest
) -> dict:
    pr = db.scalar(
        select(Payroll)
        .where(Payroll.id == payroll_id, Payroll.company_id == company_id)
        .with_for_update()
    )
    if not pr:
        raise AppException("Payroll record not found", status_code=status.HTTP_404_NOT_FOUND)
    if pr.status != "APPROVED":
        raise AppException("Payroll must be APPROVED before disbursement", status_code=status.HTTP_400_BAD_REQUEST)

    pay_date = payload.payment_date or date.today()
    payment_je_id = None

    if Decimal(str(pr.net_salary)) > 0:
        if payload.paid_from_account_id:
            pay_acc = db.scalar(
                select(Account).where(Account.id == payload.paid_from_account_id, Account.company_id == company_id)
            )
            if not pay_acc:
                raise AppException("Payment account not found", status_code=status.HTTP_404_NOT_FOUND)
        else:
            pay_acc = get_account_by_code(db, company_id, "1001" if payload.payment_method == "CASH" else "1010")

        sal_pay_acc = get_account_by_code(db, company_id, "2200")
        je = post_balanced_journal_entry(
            db,
            company_id=company_id,
            entry_date=pay_date,
            voucher_type="PAYMENT",
            narration=f"Salary Disbursement {pr.payroll_number}",
            reference_type="PAYROLL_PAYMENT",
            reference_id=pr.id,
            created_by=user_id,
            lines=[
                {"account_id": sal_pay_acc.id, "debit": pr.net_salary, "credit": Decimal("0.00")},
                {"account_id": pay_acc.id, "debit": Decimal("0.00"), "credit": pr.net_salary},
            ],
        )
        payment_je_id = je.id

    pr.status = "PAID"
    pr.payment_date = pay_date
    pr.payment_method = payload.payment_method
    record_audit_log(
        db,
        action="PAY",
        module="payroll",
        user_id=user_id,
        company_id=company_id,
        record_id=pr.id,
        new_values={"payroll_number": pr.payroll_number, "payment_journal_entry_id": payment_je_id},
    )
    db.commit()
    db.refresh(pr)
    return {
        "id": pr.id,
        "payroll_number": pr.payroll_number,
        "status": pr.status,
        "payment_date": pr.payment_date,
        "payment_journal_entry_id": payment_je_id,
    }


def build_payslip_pdf_bytes(db: Session, *, company_id: int, payroll_id: int) -> tuple[Payroll, bytes]:
    pr = db.scalar(select(Payroll).where(Payroll.id == payroll_id, Payroll.company_id == company_id))
    if not pr:
        raise AppException("Payroll record not found", status_code=status.HTTP_404_NOT_FOUND)

    company = db.scalar(select(Company).where(Company.id == company_id))
    emp = db.scalar(select(Employee).where(Employee.id == pr.employee_id))
    dept = db.scalar(select(Department).where(Department.id == emp.department_id)) if emp and emp.department_id else None
    desig = db.scalar(select(Designation).where(Designation.id == emp.designation_id)) if emp and emp.designation_id else None

    period_label = f"{calendar.month_name[pr.pay_month]} {pr.pay_year}"
    pdf_bytes = generate_payslip_pdf(
        company_name=company.name if company else "ERP.APsolutions",
        company_gst=company.gst_number if company else None,
        company_address=company.address if company else None,
        payroll_number=pr.payroll_number,
        pay_period_label=period_label,
        employee_code=emp.employee_code if emp else "-",
        employee_name=emp.full_name if emp else "-",
        department_name=dept.name if dept else None,
        designation_title=desig.title if desig else None,
        bank_account_no=emp.bank_account_no if emp else None,
        pan_number=emp.pan_number if emp else None,
        currency_symbol=company.currency_symbol if company else "₹",
        working_days=f"{pr.working_days}",
        present_days=f"{pr.present_days}",
        leave_days=f"{pr.leave_days}",
        lop_days=f"{pr.lop_days}",
        overtime_hours=f"{pr.overtime_hours}",
        basic_earned=f"{Decimal(str(pr.basic_earned)):.2f}",
        allowances_total=f"{Decimal(str(pr.allowances_total)):.2f}",
        bonus_amount=f"{Decimal(str(pr.bonus_amount)):.2f}",
        overtime_amount=f"{Decimal(str(pr.overtime_amount)):.2f}",
        gross_salary=f"{Decimal(str(pr.gross_salary)):.2f}",
        deductions_total=f"{Decimal(str(pr.deductions_total)):.2f}",
        net_salary=f"{Decimal(str(pr.net_salary)):.2f}",
        status=pr.status,
        payment_date=pr.payment_date.isoformat() if pr.payment_date else None,
        payment_method=pr.payment_method,
    )
    return pr, pdf_bytes


def get_payroll_reports(
    db: Session, *, company_id: int, pay_month: Optional[int] = None, pay_year: Optional[int] = None
) -> dict:
    filters = [Payroll.company_id == company_id]
    if pay_month:
        filters.append(Payroll.pay_month == pay_month)
    if pay_year:
        filters.append(Payroll.pay_year == pay_year)

    totals = db.execute(
        select(
            func.count(Payroll.id),
            func.coalesce(func.sum(Payroll.gross_salary), 0),
            func.coalesce(func.sum(Payroll.deductions_total), 0),
            func.coalesce(func.sum(Payroll.net_salary), 0),
            func.coalesce(func.sum(Payroll.overtime_amount), 0),
            func.coalesce(func.sum(Payroll.bonus_amount), 0),
        ).where(*filters)
    ).one()

    dept_rows = db.execute(
        select(
            func.coalesce(Department.name, "Unassigned"),
            func.count(Payroll.id),
            func.coalesce(func.sum(Payroll.gross_salary), 0),
            func.coalesce(func.sum(Payroll.net_salary), 0),
        )
        .select_from(Payroll)
        .join(Employee, Employee.id == Payroll.employee_id)
        .outerjoin(Department, Department.id == Employee.department_id)
        .where(*filters)
        .group_by(Department.name)
    ).all()

    status_rows = db.execute(
        select(Payroll.status, func.count(Payroll.id), func.coalesce(func.sum(Payroll.net_salary), 0))
        .where(*filters)
        .group_by(Payroll.status)
    ).all()

    return {
        "total_runs": int(totals[0] or 0),
        "total_gross": str(Decimal(str(totals[1] or 0)).quantize(Decimal("0.01"))),
        "total_deductions": str(Decimal(str(totals[2] or 0)).quantize(Decimal("0.01"))),
        "total_net": str(Decimal(str(totals[3] or 0)).quantize(Decimal("0.01"))),
        "total_overtime": str(Decimal(str(totals[4] or 0)).quantize(Decimal("0.01"))),
        "total_bonus": str(Decimal(str(totals[5] or 0)).quantize(Decimal("0.01"))),
        "by_department": [
            {
                "department": d,
                "employees": int(c),
                "gross": str(Decimal(str(g)).quantize(Decimal("0.01"))),
                "net": str(Decimal(str(n)).quantize(Decimal("0.01"))),
            }
            for d, c, g, n in dept_rows
        ],
        "by_status": [
            {"status": s, "count": int(c), "net": str(Decimal(str(n)).quantize(Decimal("0.01")))}
            for s, c, n in status_rows
        ],
    }
