from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.permissions import AuthContext, require_permission
from app.core.security import utcnow_naive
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
    BulkAttendanceMarkRequest,
    DepartmentCreateRequest,
    DepartmentResponse,
    DepartmentUpdateRequest,
    DesignationCreateRequest,
    DesignationResponse,
    DesignationUpdateRequest,
    EmployeeCreateRequest,
    EmployeePerformanceCreateRequest,
    EmployeeUpdateRequest,
    LeaveDecisionRequest,
    LeaveRequestCreateRequest,
    ShiftCreateRequest,
    ShiftResponse,
    ShiftUpdateRequest,
)
from app.services.hr_service import (
    create_department,
    create_designation,
    create_employee,
    create_leave_request,
    create_performance_review,
    create_shift,
    decide_leave_request,
    get_hr_reports,
    update_department,
    update_designation,
    update_employee,
    update_shift,
    upsert_attendance,
)
from app.utils.excel import build_excel_response

router = APIRouter(prefix="/employees", tags=["HR & Employees"])


# --- Departments ---


@router.get("/departments", response_model=list[DepartmentResponse])
def list_departments(
    ctx: AuthContext = Depends(require_permission("employees", "view")),
    db: Session = Depends(get_db),
):
    return list(
        db.scalars(
            select(Department)
            .where(Department.company_id == ctx.company_id, Department.deleted_at.is_(None))
            .order_by(Department.name.asc())
        ).all()
    )


@router.post("/departments", response_model=DepartmentResponse, status_code=status.HTTP_201_CREATED)
def add_department(
    payload: DepartmentCreateRequest,
    ctx: AuthContext = Depends(require_permission("employees", "create")),
    db: Session = Depends(get_db),
):
    return create_department(db, company_id=ctx.company_id, payload=payload)


@router.put("/departments/{dept_id}", response_model=DepartmentResponse)
def edit_department(
    dept_id: int,
    payload: DepartmentUpdateRequest,
    ctx: AuthContext = Depends(require_permission("employees", "edit")),
    db: Session = Depends(get_db),
):
    return update_department(db, company_id=ctx.company_id, dept_id=dept_id, payload=payload)


@router.delete("/departments/{dept_id}")
def delete_department(
    dept_id: int,
    ctx: AuthContext = Depends(require_permission("employees", "delete")),
    db: Session = Depends(get_db),
):
    dept = db.scalar(
        select(Department).where(
            Department.id == dept_id, Department.company_id == ctx.company_id, Department.deleted_at.is_(None)
        )
    )
    if not dept:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Department not found")
    dept.deleted_at = utcnow_naive()
    db.commit()
    return {"success": True}


# --- Designations ---


@router.get("/designations", response_model=list[DesignationResponse])
def list_designations(
    ctx: AuthContext = Depends(require_permission("employees", "view")),
    db: Session = Depends(get_db),
):
    return list(
        db.scalars(
            select(Designation)
            .where(Designation.company_id == ctx.company_id, Designation.deleted_at.is_(None))
            .order_by(Designation.title.asc())
        ).all()
    )


@router.post("/designations", response_model=DesignationResponse, status_code=status.HTTP_201_CREATED)
def add_designation(
    payload: DesignationCreateRequest,
    ctx: AuthContext = Depends(require_permission("employees", "create")),
    db: Session = Depends(get_db),
):
    return create_designation(db, company_id=ctx.company_id, payload=payload)


@router.put("/designations/{desig_id}", response_model=DesignationResponse)
def edit_designation(
    desig_id: int,
    payload: DesignationUpdateRequest,
    ctx: AuthContext = Depends(require_permission("employees", "edit")),
    db: Session = Depends(get_db),
):
    return update_designation(db, company_id=ctx.company_id, desig_id=desig_id, payload=payload)


@router.delete("/designations/{desig_id}")
def delete_designation(
    desig_id: int,
    ctx: AuthContext = Depends(require_permission("employees", "delete")),
    db: Session = Depends(get_db),
):
    desig = db.scalar(
        select(Designation).where(
            Designation.id == desig_id, Designation.company_id == ctx.company_id, Designation.deleted_at.is_(None)
        )
    )
    if not desig:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Designation not found")
    desig.deleted_at = utcnow_naive()
    db.commit()
    return {"success": True}


# --- Shifts ---


@router.get("/shifts", response_model=list[ShiftResponse])
def list_shifts(
    ctx: AuthContext = Depends(require_permission("employees", "view")),
    db: Session = Depends(get_db),
):
    return list(
        db.scalars(select(Shift).where(Shift.company_id == ctx.company_id).order_by(Shift.name.asc())).all()
    )


@router.post("/shifts", response_model=ShiftResponse, status_code=status.HTTP_201_CREATED)
def add_shift(
    payload: ShiftCreateRequest,
    ctx: AuthContext = Depends(require_permission("employees", "create")),
    db: Session = Depends(get_db),
):
    return create_shift(db, company_id=ctx.company_id, payload=payload)


@router.put("/shifts/{shift_id}", response_model=ShiftResponse)
def edit_shift(
    shift_id: int,
    payload: ShiftUpdateRequest,
    ctx: AuthContext = Depends(require_permission("employees", "edit")),
    db: Session = Depends(get_db),
):
    return update_shift(db, company_id=ctx.company_id, shift_id=shift_id, payload=payload)


# --- Attendance ---


@router.get("/attendance")
def list_attendance(
    attendance_date: Optional[date] = Query(default=None),
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    employee_id: Optional[int] = Query(default=None),
    ctx: AuthContext = Depends(require_permission("employees", "view")),
    db: Session = Depends(get_db),
):
    stmt = (
        select(Attendance, Employee.employee_code, Employee.full_name, Shift.name)
        .join(Employee, Employee.id == Attendance.employee_id)
        .outerjoin(Shift, Shift.id == Attendance.shift_id)
        .where(Attendance.company_id == ctx.company_id)
    )
    if attendance_date:
        stmt = stmt.where(Attendance.attendance_date == attendance_date)
    if start_date:
        stmt = stmt.where(Attendance.attendance_date >= start_date)
    if end_date:
        stmt = stmt.where(Attendance.attendance_date <= end_date)
    if employee_id:
        stmt = stmt.where(Attendance.employee_id == employee_id)

    rows = db.execute(stmt.order_by(Attendance.attendance_date.desc(), Attendance.id.desc())).all()
    return [
        {
            "id": a.id,
            "employee_id": a.employee_id,
            "employee_code": ecode,
            "employee_name": ename,
            "attendance_date": a.attendance_date,
            "shift_id": a.shift_id,
            "shift_name": sname,
            "check_in": a.check_in,
            "check_out": a.check_out,
            "status": a.status,
            "overtime_hours": a.overtime_hours,
            "notes": a.notes,
        }
        for a, ecode, ename, sname in rows
    ]


@router.post("/attendance", status_code=status.HTTP_201_CREATED)
def mark_attendance(
    payload: AttendanceMarkRequest,
    ctx: AuthContext = Depends(require_permission("employees", "create")),
    db: Session = Depends(get_db),
):
    saved = upsert_attendance(db, company_id=ctx.company_id, records=[payload])
    att = saved[0]
    return {"id": att.id, "employee_id": att.employee_id, "attendance_date": att.attendance_date, "status": att.status}


@router.post("/attendance/bulk", status_code=status.HTTP_201_CREATED)
def mark_bulk_attendance(
    payload: BulkAttendanceMarkRequest,
    ctx: AuthContext = Depends(require_permission("employees", "create")),
    db: Session = Depends(get_db),
):
    saved = upsert_attendance(db, company_id=ctx.company_id, records=payload.records)
    return {"saved_count": len(saved)}


# --- Leaves ---


@router.get("/leaves")
def list_leaves(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    employee_id: Optional[int] = Query(default=None),
    ctx: AuthContext = Depends(require_permission("employees", "view")),
    db: Session = Depends(get_db),
):
    stmt = (
        select(LeaveRequest, Employee.employee_code, Employee.full_name)
        .join(Employee, Employee.id == LeaveRequest.employee_id)
        .where(LeaveRequest.company_id == ctx.company_id)
    )
    if status_filter:
        stmt = stmt.where(LeaveRequest.status == status_filter)
    if employee_id:
        stmt = stmt.where(LeaveRequest.employee_id == employee_id)

    rows = db.execute(stmt.order_by(LeaveRequest.id.desc())).all()
    return [
        {
            "id": lv.id,
            "employee_id": lv.employee_id,
            "employee_code": ecode,
            "employee_name": ename,
            "leave_type": lv.leave_type,
            "start_date": lv.start_date,
            "end_date": lv.end_date,
            "days_count": lv.days_count,
            "reason": lv.reason,
            "status": lv.status,
            "rejection_reason": lv.rejection_reason,
            "created_at": lv.created_at,
        }
        for lv, ecode, ename in rows
    ]


@router.post("/leaves", status_code=status.HTTP_201_CREATED)
def submit_leave_request(
    payload: LeaveRequestCreateRequest,
    ctx: AuthContext = Depends(require_permission("employees", "create")),
    db: Session = Depends(get_db),
):
    lv = create_leave_request(db, company_id=ctx.company_id, user_id=ctx.user.id, payload=payload)
    return {"id": lv.id, "status": lv.status, "days_count": lv.days_count}


@router.post("/leaves/{leave_id}/decision")
def decide_leave(
    leave_id: int,
    payload: LeaveDecisionRequest,
    ctx: AuthContext = Depends(require_permission("employees", "approve")),
    db: Session = Depends(get_db),
):
    lv = decide_leave_request(db, company_id=ctx.company_id, user_id=ctx.user.id, leave_id=leave_id, payload=payload)
    return {"id": lv.id, "status": lv.status}


# --- Performance ---


@router.get("/performance")
def list_performance_reviews(
    employee_id: Optional[int] = Query(default=None),
    ctx: AuthContext = Depends(require_permission("employees", "view")),
    db: Session = Depends(get_db),
):
    stmt = (
        select(EmployeePerformance, Employee.employee_code, Employee.full_name)
        .join(Employee, Employee.id == EmployeePerformance.employee_id)
        .where(EmployeePerformance.company_id == ctx.company_id)
    )
    if employee_id:
        stmt = stmt.where(EmployeePerformance.employee_id == employee_id)
    rows = db.execute(stmt.order_by(EmployeePerformance.id.desc())).all()
    return [
        {
            "id": p.id,
            "employee_id": p.employee_id,
            "employee_code": ecode,
            "employee_name": ename,
            "review_period": p.review_period,
            "rating": p.rating,
            "kpi_score": p.kpi_score,
            "comments": p.comments,
            "created_at": p.created_at,
        }
        for p, ecode, ename in rows
    ]


@router.post("/performance", status_code=status.HTTP_201_CREATED)
def add_performance_review(
    payload: EmployeePerformanceCreateRequest,
    ctx: AuthContext = Depends(require_permission("employees", "create")),
    db: Session = Depends(get_db),
):
    perf = create_performance_review(db, company_id=ctx.company_id, user_id=ctx.user.id, payload=payload)
    return {"id": perf.id, "rating": perf.rating, "kpi_score": perf.kpi_score}


# --- HR Reports & Excel Export ---


@router.get("/reports")
def hr_reports(
    month: int = Query(default_factory=lambda: date.today().month, ge=1, le=12),
    year: int = Query(default_factory=lambda: date.today().year, ge=2000, le=2100),
    ctx: AuthContext = Depends(require_permission("employees", "view")),
    db: Session = Depends(get_db),
):
    return get_hr_reports(db, company_id=ctx.company_id, month=month, year=year)


@router.get("/export")
def export_employees_excel(
    ctx: AuthContext = Depends(require_permission("employees", "export")),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        select(Employee, Department.name, Designation.title)
        .outerjoin(Department, Department.id == Employee.department_id)
        .outerjoin(Designation, Designation.id == Employee.designation_id)
        .where(Employee.company_id == ctx.company_id, Employee.deleted_at.is_(None))
        .order_by(Employee.employee_code.asc())
    ).all()
    return build_excel_response(
        filename="employees.xlsx",
        sheet_title="Employees",
        headers=["Code", "Full Name", "Department", "Designation", "Email", "Contact", "Joining Date", "Salary", "Status"],
        rows=[
            [
                e.employee_code,
                e.full_name,
                dname or "Unassigned",
                desig or "",
                e.email or "",
                e.contact_number or "",
                e.joining_date,
                e.salary,
                e.employment_status,
            ]
            for e, dname, desig in rows
        ],
    )


# --- Employees CRUD ---


@router.get("")
def list_employees(
    search: Optional[str] = Query(default=None),
    department_id: Optional[int] = Query(default=None),
    employment_status: Optional[str] = Query(default=None),
    ctx: AuthContext = Depends(require_permission("employees", "view")),
    db: Session = Depends(get_db),
):
    stmt = (
        select(Employee, Department.name, Designation.title, Shift.name)
        .outerjoin(Department, Department.id == Employee.department_id)
        .outerjoin(Designation, Designation.id == Employee.designation_id)
        .outerjoin(Shift, Shift.id == Employee.shift_id)
        .where(Employee.company_id == ctx.company_id, Employee.deleted_at.is_(None))
    )
    if search:
        like = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Employee.employee_code.ilike(like),
                Employee.full_name.ilike(like),
                Employee.email.ilike(like),
                Employee.contact_number.ilike(like),
            )
        )
    if department_id:
        stmt = stmt.where(Employee.department_id == department_id)
    if employment_status:
        stmt = stmt.where(Employee.employment_status == employment_status)

    rows = db.execute(stmt.order_by(Employee.id.desc())).all()
    return [
        {
            "id": e.id,
            "employee_code": e.employee_code,
            "full_name": e.full_name,
            "email": e.email,
            "contact_number": e.contact_number,
            "department_id": e.department_id,
            "department_name": dname,
            "designation_id": e.designation_id,
            "designation_title": desig,
            "shift_id": e.shift_id,
            "shift_name": sname,
            "joining_date": e.joining_date,
            "salary": e.salary,
            "employment_status": e.employment_status,
            "address": e.address,
            "bank_account_no": e.bank_account_no,
            "ifsc_code": e.ifsc_code,
            "pan_number": e.pan_number,
        }
        for e, dname, desig, sname in rows
    ]


@router.post("", status_code=status.HTTP_201_CREATED)
def add_employee(
    payload: EmployeeCreateRequest,
    ctx: AuthContext = Depends(require_permission("employees", "create")),
    db: Session = Depends(get_db),
):
    emp = create_employee(db, company_id=ctx.company_id, user_id=ctx.user.id, payload=payload)
    return {
        "id": emp.id,
        "employee_code": emp.employee_code,
        "full_name": emp.full_name,
        "employment_status": emp.employment_status,
    }


@router.put("/{employee_id}")
def edit_employee(
    employee_id: int,
    payload: EmployeeUpdateRequest,
    ctx: AuthContext = Depends(require_permission("employees", "edit")),
    db: Session = Depends(get_db),
):
    emp = update_employee(
        db, company_id=ctx.company_id, user_id=ctx.user.id, employee_id=employee_id, payload=payload
    )
    return {
        "id": emp.id,
        "employee_code": emp.employee_code,
        "full_name": emp.full_name,
        "employment_status": emp.employment_status,
    }


@router.delete("/{employee_id}")
def delete_employee(
    employee_id: int,
    ctx: AuthContext = Depends(require_permission("employees", "delete")),
    db: Session = Depends(get_db),
):
    emp = db.scalar(
        select(Employee).where(
            Employee.id == employee_id, Employee.company_id == ctx.company_id, Employee.deleted_at.is_(None)
        )
    )
    if not emp:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Employee not found")
    emp.deleted_at = utcnow_naive()
    db.commit()
    return {"success": True}
