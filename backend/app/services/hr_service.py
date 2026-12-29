from datetime import date, timedelta
from decimal import Decimal
from typing import Optional

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.core.security import utcnow_naive
from app.models.core import Notification
from app.models.hr import (
    Attendance,
    Department,
    Designation,
    Employee,
    EmployeePerformance,
    LeaveRequest,
    Shift,
)
from app.schemas.employees import (
    AttendanceMarkRequest,
    DepartmentCreateRequest,
    DepartmentUpdateRequest,
    DesignationCreateRequest,
    DesignationUpdateRequest,
    EmployeeCreateRequest,
    EmployeePerformanceCreateRequest,
    EmployeeUpdateRequest,
    LeaveDecisionRequest,
    LeaveRequestCreateRequest,
    ShiftCreateRequest,
    ShiftUpdateRequest,
)
from app.services.audit_service import record_audit_log
from app.utils.sequences import next_document_number


def create_department(db: Session, *, company_id: int, payload: DepartmentCreateRequest) -> Department:
    code = payload.code.strip().upper()
    dup = db.scalar(
        select(Department).where(Department.company_id == company_id, Department.code == code)
    )
    if dup:
        raise AppException("Department code already exists", status_code=status.HTTP_409_CONFLICT)
    dept = Department(
        company_id=company_id,
        code=code,
        name=payload.name.strip(),
        manager_employee_id=payload.manager_employee_id,
        description=payload.description,
        is_active=payload.is_active,
    )
    db.add(dept)
    db.commit()
    db.refresh(dept)
    return dept


def update_department(
    db: Session, *, company_id: int, dept_id: int, payload: DepartmentUpdateRequest
) -> Department:
    dept = db.scalar(
        select(Department).where(
            Department.id == dept_id, Department.company_id == company_id, Department.deleted_at.is_(None)
        )
    )
    if not dept:
        raise AppException("Department not found", status_code=status.HTTP_404_NOT_FOUND)
    dept.code = payload.code.strip().upper()
    dept.name = payload.name.strip()
    dept.manager_employee_id = payload.manager_employee_id
    dept.description = payload.description
    dept.is_active = payload.is_active
    db.commit()
    db.refresh(dept)
    return dept


def create_designation(db: Session, *, company_id: int, payload: DesignationCreateRequest) -> Designation:
    title = payload.title.strip()
    dup = db.scalar(
        select(Designation).where(Designation.company_id == company_id, Designation.title == title)
    )
    if dup:
        raise AppException("Designation title already exists", status_code=status.HTTP_409_CONFLICT)
    if payload.department_id:
        dept = db.scalar(
            select(Department).where(
                Department.id == payload.department_id,
                Department.company_id == company_id,
                Department.deleted_at.is_(None),
            )
        )
        if not dept:
            raise AppException("Department not found", status_code=status.HTTP_404_NOT_FOUND)
    desig = Designation(
        company_id=company_id,
        department_id=payload.department_id,
        title=title,
        grade=payload.grade,
        is_active=payload.is_active,
    )
    db.add(desig)
    db.commit()
    db.refresh(desig)
    return desig


def update_designation(
    db: Session, *, company_id: int, desig_id: int, payload: DesignationUpdateRequest
) -> Designation:
    desig = db.scalar(
        select(Designation).where(
            Designation.id == desig_id, Designation.company_id == company_id, Designation.deleted_at.is_(None)
        )
    )
    if not desig:
        raise AppException("Designation not found", status_code=status.HTTP_404_NOT_FOUND)
    desig.department_id = payload.department_id
    desig.title = payload.title.strip()
    desig.grade = payload.grade
    desig.is_active = payload.is_active
    db.commit()
    db.refresh(desig)
    return desig


def create_shift(db: Session, *, company_id: int, payload: ShiftCreateRequest) -> Shift:
    name = payload.name.strip()
    dup = db.scalar(select(Shift).where(Shift.company_id == company_id, Shift.name == name))
    if dup:
        raise AppException("Shift name already exists", status_code=status.HTTP_409_CONFLICT)
    shift = Shift(
        company_id=company_id,
        name=name,
        start_time=payload.start_time,
        end_time=payload.end_time,
        grace_minutes=payload.grace_minutes,
        working_hours=payload.working_hours,
        is_active=payload.is_active,
    )
    db.add(shift)
    db.commit()
    db.refresh(shift)
    return shift


def update_shift(db: Session, *, company_id: int, shift_id: int, payload: ShiftUpdateRequest) -> Shift:
    shift = db.scalar(select(Shift).where(Shift.id == shift_id, Shift.company_id == company_id))
    if not shift:
        raise AppException("Shift not found", status_code=status.HTTP_404_NOT_FOUND)
    shift.name = payload.name.strip()
    shift.start_time = payload.start_time
    shift.end_time = payload.end_time
    shift.grace_minutes = payload.grace_minutes
    shift.working_hours = payload.working_hours
    shift.is_active = payload.is_active
    db.commit()
    db.refresh(shift)
    return shift


def _validate_employee_links(
    db: Session, *, company_id: int, department_id: Optional[int], designation_id: Optional[int], shift_id: Optional[int]
) -> None:
    if department_id:
        dept = db.scalar(
            select(Department).where(
                Department.id == department_id, Department.company_id == company_id, Department.deleted_at.is_(None)
            )
        )
        if not dept:
            raise AppException("Department not found", status_code=status.HTTP_404_NOT_FOUND)
    if designation_id:
        desig = db.scalar(
            select(Designation).where(
                Designation.id == designation_id, Designation.company_id == company_id, Designation.deleted_at.is_(None)
            )
        )
        if not desig:
            raise AppException("Designation not found", status_code=status.HTTP_404_NOT_FOUND)
    if shift_id:
        shift = db.scalar(select(Shift).where(Shift.id == shift_id, Shift.company_id == company_id))
        if not shift:
            raise AppException("Shift not found", status_code=status.HTTP_404_NOT_FOUND)


def create_employee(
    db: Session, *, company_id: int, user_id: int, payload: EmployeeCreateRequest
) -> Employee:
    _validate_employee_links(
        db,
        company_id=company_id,
        department_id=payload.department_id,
        designation_id=payload.designation_id,
        shift_id=payload.shift_id,
    )
    emp_code = (
        payload.employee_code.strip().upper()
        if payload.employee_code and payload.employee_code.strip()
        else next_document_number(db, company_id=company_id, doc_type="EMPLOYEE", prefix="EMP")
    )
    dup = db.scalar(
        select(Employee).where(Employee.company_id == company_id, Employee.employee_code == emp_code)
    )
    if dup:
        raise AppException("Employee code already exists", status_code=status.HTTP_409_CONFLICT)

    emp = Employee(
        company_id=company_id,
        user_id=payload.user_id,
        employee_code=emp_code,
        full_name=payload.full_name.strip(),
        email=payload.email,
        contact_number=payload.contact_number,
        department_id=payload.department_id,
        designation_id=payload.designation_id,
        shift_id=payload.shift_id,
        joining_date=payload.joining_date,
        salary=payload.salary,
        employment_status=payload.employment_status,
        address=payload.address,
        bank_account_no=payload.bank_account_no,
        ifsc_code=payload.ifsc_code,
        pan_number=payload.pan_number.upper() if payload.pan_number else None,
    )
    db.add(emp)
    db.flush()
    record_audit_log(
        db,
        action="CREATE",
        module="employees",
        user_id=user_id,
        company_id=company_id,
        record_id=emp.id,
        new_values={"employee_code": emp.employee_code, "full_name": emp.full_name},
    )
    db.commit()
    db.refresh(emp)
    return emp


def update_employee(
    db: Session, *, company_id: int, user_id: int, employee_id: int, payload: EmployeeUpdateRequest
) -> Employee:
    emp = db.scalar(
        select(Employee).where(
            Employee.id == employee_id, Employee.company_id == company_id, Employee.deleted_at.is_(None)
        )
    )
    if not emp:
        raise AppException("Employee not found", status_code=status.HTTP_404_NOT_FOUND)
    _validate_employee_links(
        db,
        company_id=company_id,
        department_id=payload.department_id,
        designation_id=payload.designation_id,
        shift_id=payload.shift_id,
    )

    if payload.employee_code and payload.employee_code.strip().upper() != emp.employee_code:
        new_code = payload.employee_code.strip().upper()
        dup = db.scalar(
            select(Employee).where(
                Employee.company_id == company_id, Employee.employee_code == new_code, Employee.id != emp.id
            )
        )
        if dup:
            raise AppException("Employee code already exists", status_code=status.HTTP_409_CONFLICT)
        emp.employee_code = new_code

    emp.user_id = payload.user_id
    emp.full_name = payload.full_name.strip()
    emp.email = payload.email
    emp.contact_number = payload.contact_number
    emp.department_id = payload.department_id
    emp.designation_id = payload.designation_id
    emp.shift_id = payload.shift_id
    emp.joining_date = payload.joining_date
    emp.salary = payload.salary
    emp.employment_status = payload.employment_status
    emp.address = payload.address
    emp.bank_account_no = payload.bank_account_no
    emp.ifsc_code = payload.ifsc_code
    emp.pan_number = payload.pan_number.upper() if payload.pan_number else None

    record_audit_log(
        db,
        action="UPDATE",
        module="employees",
        user_id=user_id,
        company_id=company_id,
        record_id=emp.id,
        new_values={"employee_code": emp.employee_code, "employment_status": emp.employment_status},
    )
    db.commit()
    db.refresh(emp)
    return emp


def upsert_attendance(
    db: Session, *, company_id: int, records: list[AttendanceMarkRequest]
) -> list[Attendance]:
    saved: list[Attendance] = []
    for rec in records:
        emp = db.scalar(
            select(Employee).where(
                Employee.id == rec.employee_id, Employee.company_id == company_id, Employee.deleted_at.is_(None)
            )
        )
        if not emp:
            raise AppException(f"Employee {rec.employee_id} not found", status_code=status.HTTP_404_NOT_FOUND)
        if rec.check_in and rec.check_out and rec.check_out < rec.check_in:
            raise AppException("check_out cannot precede check_in", status_code=status.HTTP_400_BAD_REQUEST)

        existing = db.scalar(
            select(Attendance).where(
                Attendance.employee_id == rec.employee_id,
                Attendance.attendance_date == rec.attendance_date,
            )
        )
        shift_id = rec.shift_id or emp.shift_id
        if existing:
            existing.shift_id = shift_id
            existing.check_in = rec.check_in
            existing.check_out = rec.check_out
            existing.status = rec.status
            existing.overtime_hours = rec.overtime_hours
            existing.notes = rec.notes
            saved.append(existing)
        else:
            row = Attendance(
                company_id=company_id,
                employee_id=rec.employee_id,
                attendance_date=rec.attendance_date,
                shift_id=shift_id,
                check_in=rec.check_in,
                check_out=rec.check_out,
                status=rec.status,
                overtime_hours=rec.overtime_hours,
                notes=rec.notes,
            )
            db.add(row)
            saved.append(row)

    db.commit()
    for s in saved:
        db.refresh(s)
    return saved


def create_leave_request(
    db: Session, *, company_id: int, user_id: int, payload: LeaveRequestCreateRequest
) -> LeaveRequest:
    emp = db.scalar(
        select(Employee).where(
            Employee.id == payload.employee_id, Employee.company_id == company_id, Employee.deleted_at.is_(None)
        )
    )
    if not emp:
        raise AppException("Employee not found", status_code=status.HTTP_404_NOT_FOUND)
    if payload.end_date < payload.start_date:
        raise AppException("end_date cannot be earlier than start_date", status_code=status.HTTP_400_BAD_REQUEST)

    days_count = payload.days_count or Decimal(str((payload.end_date - payload.start_date).days + 1))
    leave = LeaveRequest(
        company_id=company_id,
        employee_id=emp.id,
        leave_type=payload.leave_type,
        start_date=payload.start_date,
        end_date=payload.end_date,
        days_count=days_count,
        reason=payload.reason,
        status="PENDING",
    )
    db.add(leave)
    db.flush()

    db.add(
        Notification(
            company_id=company_id,
            category="LEAVE",
            title=f"Leave Request: {emp.full_name}",
            message=f"{payload.leave_type} leave ({days_count} day(s)) from {payload.start_date} to {payload.end_date}.",
            reference_type="LEAVE_REQUEST",
            reference_id=leave.id,
        )
    )
    record_audit_log(
        db,
        action="CREATE",
        module="employees",
        user_id=user_id,
        company_id=company_id,
        record_id=leave.id,
        new_values={"employee_id": emp.id, "leave_type": payload.leave_type, "days_count": str(days_count)},
    )
    db.commit()
    db.refresh(leave)
    return leave


def decide_leave_request(
    db: Session, *, company_id: int, user_id: int, leave_id: int, payload: LeaveDecisionRequest
) -> LeaveRequest:
    leave = db.scalar(
        select(LeaveRequest)
        .where(LeaveRequest.id == leave_id, LeaveRequest.company_id == company_id)
        .with_for_update()
    )
    if not leave:
        raise AppException("Leave request not found", status_code=status.HTTP_404_NOT_FOUND)
    if leave.status != "PENDING":
        raise AppException(f"Leave request already {leave.status}", status_code=status.HTTP_400_BAD_REQUEST)

    leave.status = "APPROVED" if payload.approve else "REJECTED"
    leave.approved_by = user_id
    leave.approved_at = utcnow_naive()
    leave.rejection_reason = None if payload.approve else payload.rejection_reason

    if payload.approve:
        cur = leave.start_date
        while cur <= leave.end_date:
            att = db.scalar(
                select(Attendance).where(
                    Attendance.employee_id == leave.employee_id,
                    Attendance.attendance_date == cur,
                )
            )
            if not att:
                db.add(
                    Attendance(
                        company_id=company_id,
                        employee_id=leave.employee_id,
                        attendance_date=cur,
                        status="ON_LEAVE",
                        overtime_hours=Decimal("0.00"),
                        notes=f"Approved {leave.leave_type} leave",
                    )
                )
            cur += timedelta(days=1)

    record_audit_log(
        db,
        action="APPROVE" if payload.approve else "REJECT",
        module="employees",
        user_id=user_id,
        company_id=company_id,
        record_id=leave.id,
        new_values={"status": leave.status},
    )
    db.commit()
    db.refresh(leave)
    return leave


def create_performance_review(
    db: Session, *, company_id: int, user_id: int, payload: EmployeePerformanceCreateRequest
) -> EmployeePerformance:
    emp = db.scalar(
        select(Employee).where(
            Employee.id == payload.employee_id, Employee.company_id == company_id, Employee.deleted_at.is_(None)
        )
    )
    if not emp:
        raise AppException("Employee not found", status_code=status.HTTP_404_NOT_FOUND)

    perf = EmployeePerformance(
        company_id=company_id,
        employee_id=emp.id,
        review_period=payload.review_period.strip(),
        reviewer_id=user_id,
        rating=payload.rating,
        kpi_score=payload.kpi_score,
        comments=payload.comments,
    )
    db.add(perf)
    db.flush()
    record_audit_log(
        db,
        action="CREATE",
        module="employees",
        user_id=user_id,
        company_id=company_id,
        record_id=perf.id,
        new_values={"employee_id": emp.id, "rating": str(payload.rating), "kpi_score": str(payload.kpi_score)},
    )
    db.commit()
    db.refresh(perf)
    return perf


def get_hr_reports(db: Session, *, company_id: int, month: int, year: int) -> dict:
    dept_rows = db.execute(
        select(func.coalesce(Department.name, "Unassigned"), func.count(Employee.id))
        .select_from(Employee)
        .outerjoin(Department, Department.id == Employee.department_id)
        .where(Employee.company_id == company_id, Employee.deleted_at.is_(None))
        .group_by(Department.name)
    ).all()

    status_rows = db.execute(
        select(Employee.employment_status, func.count(Employee.id))
        .where(Employee.company_id == company_id, Employee.deleted_at.is_(None))
        .group_by(Employee.employment_status)
    ).all()

    att_rows = db.execute(
        select(
            Attendance.status,
            func.count(Attendance.id),
            func.coalesce(func.sum(Attendance.overtime_hours), 0),
        )
        .where(
            Attendance.company_id == company_id,
            func.year(Attendance.attendance_date) == year,
            func.month(Attendance.attendance_date) == month,
        )
        .group_by(Attendance.status)
    ).all()

    leave_rows = db.execute(
        select(LeaveRequest.status, func.count(LeaveRequest.id), func.coalesce(func.sum(LeaveRequest.days_count), 0))
        .where(LeaveRequest.company_id == company_id)
        .group_by(LeaveRequest.status)
    ).all()

    perf_rows = db.execute(
        select(
            func.coalesce(Department.name, "Unassigned"),
            func.avg(EmployeePerformance.rating),
            func.avg(EmployeePerformance.kpi_score),
        )
        .select_from(EmployeePerformance)
        .join(Employee, Employee.id == EmployeePerformance.employee_id)
        .outerjoin(Department, Department.id == Employee.department_id)
        .where(EmployeePerformance.company_id == company_id)
        .group_by(Department.name)
    ).all()

    return {
        "month": month,
        "year": year,
        "headcount_by_department": [{"department": d, "count": int(c)} for d, c in dept_rows],
        "headcount_by_status": [{"status": s, "count": int(c)} for s, c in status_rows],
        "attendance_summary": [
            {
                "status": s,
                "days": int(c),
                "overtime_hours": str(Decimal(str(ot)).quantize(Decimal("0.01"))),
            }
            for s, c, ot in att_rows
        ],
        "leave_summary": [
            {"status": s, "requests": int(c), "days": str(Decimal(str(d)).quantize(Decimal("0.01")))}
            for s, c, d in leave_rows
        ],
        "performance_by_department": [
            {
                "department": d,
                "avg_rating": str(Decimal(str(r or 0)).quantize(Decimal("0.01"))),
                "avg_kpi": str(Decimal(str(k or 0)).quantize(Decimal("0.01"))),
            }
            for d, r, k in perf_rows
        ],
    }
