from datetime import date
from decimal import Decimal
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.seed import seed_initial_data
from app.main import app
from app.models.accounting import Account, ExpenseCategory, JournalEntry, JournalEntryLine
from app.models.core import AuditLog, Company, DocumentSequence, FinancialYear, Notification
from app.models.hr import (
    Attendance,
    Department,
    Designation,
    Employee,
    EmployeePerformance,
    LeaveRequest,
    Payroll,
    SalaryStructure,
    Shift,
)
from app.models.inventory import Unit, Warehouse

client = TestClient(app)


def _superadmin_headers() -> dict[str, str]:
    settings = get_settings()
    app.state.limiter.enabled = False
    res = client.post(
        "/api/v1/auth/login",
        json={
            "email": settings.FIRST_SUPERADMIN_EMAIL,
            "password": settings.FIRST_SUPERADMIN_PASSWORD,
        },
    )
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_hrm_and_attendance_based_payroll_workflow_with_gl_and_payslip():
    with SessionLocal() as db:
        seed_initial_data(db)

    base_headers = _superadmin_headers()
    code = f"HRM{uuid4().hex[:4].upper()}"
    today = date.today()
    company_id = None

    try:
        co = client.post("/api/v1/companies", headers=base_headers, json={"code": code, "name": f"HR Co {code}"})
        assert co.status_code == 201
        company_id = co.json()["id"]
        headers = {**base_headers, "X-Company-ID": str(company_id)}

        # 1. Department, Designation, Shift
        dept = client.post(
            "/api/v1/employees/departments",
            headers=headers,
            json={"code": "ENG", "name": "Engineering"},
        )
        assert dept.status_code == 201
        dept_id = dept.json()["id"]

        desig = client.post(
            "/api/v1/employees/designations",
            headers=headers,
            json={"department_id": dept_id, "title": "Senior Engineer", "grade": "L4"},
        )
        assert desig.status_code == 201
        desig_id = desig.json()["id"]

        shift = client.post(
            "/api/v1/employees/shifts",
            headers=headers,
            json={"name": "Day Shift", "start_time": "09:30:00", "end_time": "18:30:00", "working_hours": "8.00"},
        )
        assert shift.status_code == 201
        shift_id = shift.json()["id"]

        # 2. Employee & Salary Structure
        emp_res = client.post(
            "/api/v1/employees",
            headers=headers,
            json={
                "full_name": "Aarav Sharma",
                "email": "aarav@example.com",
                "contact_number": "9876543210",
                "department_id": dept_id,
                "designation_id": desig_id,
                "shift_id": shift_id,
                "joining_date": date(today.year, today.month, 1).isoformat(),
                "salary": "50000.00",
                "employment_status": "ACTIVE",
                "bank_account_no": "1234567890",
                "ifsc_code": "HDFC0001234",
                "pan_number": "ABCDE1234F",
            },
        )
        assert emp_res.status_code == 201
        emp_id = emp_res.json()["id"]
        assert emp_res.json()["employee_code"].startswith("EMP-")

        struct = client.post(
            "/api/v1/payroll/structures",
            headers=headers,
            json={
                "employee_id": emp_id,
                "basic_salary": "30000.00",
                "hra": "12000.00",
                "conveyance_allowance": "2000.00",
                "special_allowance": "6000.00",
                "pf_deduction": "3600.00",
                "tax_deduction": "2400.00",
                "professional_tax": "200.00",
                "overtime_rate_per_hour": "250.00",
                "effective_from": date(today.year, today.month, 1).isoformat(),
            },
        )
        assert struct.status_code == 201

        # 3. Attendance (1 PRESENT + 4 OT hrs, 2 ABSENT days) & Leaves (1 CASUAL approved, 1 UNPAID approved)
        att_bulk = client.post(
            "/api/v1/employees/attendance/bulk",
            headers=headers,
            json={
                "records": [
                    {
                        "employee_id": emp_id,
                        "attendance_date": date(today.year, today.month, 2).isoformat(),
                        "status": "PRESENT",
                        "overtime_hours": "4.00",
                    },
                    {
                        "employee_id": emp_id,
                        "attendance_date": date(today.year, today.month, 3).isoformat(),
                        "status": "ABSENT",
                    },
                    {
                        "employee_id": emp_id,
                        "attendance_date": date(today.year, today.month, 4).isoformat(),
                        "status": "ABSENT",
                    },
                ]
            },
        )
        assert att_bulk.status_code == 201
        assert att_bulk.json()["saved_count"] == 3

        lv_paid = client.post(
            "/api/v1/employees/leaves",
            headers=headers,
            json={
                "employee_id": emp_id,
                "leave_type": "CASUAL",
                "start_date": date(today.year, today.month, 5).isoformat(),
                "end_date": date(today.year, today.month, 5).isoformat(),
                "reason": "Personal",
            },
        )
        assert lv_paid.status_code == 201
        assert (
            client.post(
                f"/api/v1/employees/leaves/{lv_paid.json()['id']}/decision",
                headers=headers,
                json={"approve": True},
            ).status_code
            == 200
        )

        lv_unpaid = client.post(
            "/api/v1/employees/leaves",
            headers=headers,
            json={
                "employee_id": emp_id,
                "leave_type": "UNPAID",
                "start_date": date(today.year, today.month, 6).isoformat(),
                "end_date": date(today.year, today.month, 6).isoformat(),
                "reason": "Extended break",
            },
        )
        assert lv_unpaid.status_code == 201
        assert (
            client.post(
                f"/api/v1/employees/leaves/{lv_unpaid.json()['id']}/decision",
                headers=headers,
                json={"approve": True},
            ).status_code
            == 200
        )

        # 4. Performance review
        perf = client.post(
            "/api/v1/employees/performance",
            headers=headers,
            json={
                "employee_id": emp_id,
                "review_period": "Q4 2026",
                "rating": "4.50",
                "kpi_score": "92.00",
                "comments": "Delivered ahead of schedule",
            },
        )
        assert perf.status_code == 201

        # 5. Process monthly payroll (26 working days -> 3 LOP = 23 payable, + 4 OT hrs * 250 + 1000 bonus)
        proc = client.post(
            "/api/v1/payroll/process",
            headers=headers,
            json={
                "pay_month": today.month,
                "pay_year": today.year,
                "working_days": "26.00",
                "bonus_map": {str(emp_id): "1000.00"},
            },
        )
        assert proc.status_code == 201
        assert proc.json()["processed_count"] == 1
        payroll_id = proc.json()["payroll_ids"][0]

        # Duplicate payroll period is safely skipped
        dup_proc = client.post(
            "/api/v1/payroll/process",
            headers=headers,
            json={"pay_month": today.month, "pay_year": today.year, "working_days": "26.00"},
        )
        assert dup_proc.status_code == 201
        assert dup_proc.json()["processed_count"] == 0
        assert dup_proc.json()["skipped_count"] == 1

        pr_detail = client.get(f"/api/v1/payroll/{payroll_id}", headers=headers).json()
        assert Decimal(str(pr_detail["lop_days"])) == Decimal("3.00")
        assert Decimal(str(pr_detail["leave_days"])) == Decimal("1.00")
        assert Decimal(str(pr_detail["present_days"])) == Decimal("22.00")
        assert Decimal(str(pr_detail["overtime_amount"])) == Decimal("1000.00")
        assert Decimal(str(pr_detail["bonus_amount"])) == Decimal("1000.00")
        assert Decimal(str(pr_detail["deductions_total"])) == Decimal("6200.00")
        expected_gross = Decimal("26538.46") + Decimal("17692.31") + Decimal("1000.00") + Decimal("1000.00")
        assert Decimal(str(pr_detail["gross_salary"])) == expected_gross
        assert Decimal(str(pr_detail["net_salary"])) == expected_gross - Decimal("6200.00")

        # Cannot pay before approval
        assert client.post(f"/api/v1/payroll/{payroll_id}/pay", headers=headers, json={}).status_code == 400

        # 6. Approve payroll -> posts balanced GL accrual
        app_res = client.post(f"/api/v1/payroll/{payroll_id}/approve", headers=headers)
        assert app_res.status_code == 200
        assert app_res.json()["status"] == "APPROVED"
        accrual_je_id = app_res.json()["journal_entry_id"]

        # 7. Pay payroll -> posts balanced bank disbursement JE
        pay_res = client.post(
            f"/api/v1/payroll/{payroll_id}/pay",
            headers=headers,
            json={"payment_method": "BANK_TRANSFER"},
        )
        assert pay_res.status_code == 200
        assert pay_res.json()["status"] == "PAID"
        pay_je_id = pay_res.json()["payment_journal_entry_id"]

        with SessionLocal() as db:
            accrual_je = db.scalar(select(JournalEntry).where(JournalEntry.id == accrual_je_id))
            pay_je = db.scalar(select(JournalEntry).where(JournalEntry.id == pay_je_id))
            assert accrual_je.total_debit == accrual_je.total_credit == expected_gross
            assert pay_je.total_debit == pay_je.total_credit == expected_gross - Decimal("6200.00")

        # 8. PDF Payslip, HR/Payroll Reports & Excel Exports, Dashboard sync
        pdf = client.get(f"/api/v1/payroll/{payroll_id}/payslip", headers=headers)
        assert pdf.status_code == 200
        assert pdf.content[:4] == b"%PDF"

        hr_rep = client.get(f"/api/v1/employees/reports?month={today.month}&year={today.year}", headers=headers).json()
        assert hr_rep["headcount_by_department"][0]["department"] == "Engineering"
        assert hr_rep["headcount_by_department"][0]["count"] == 1

        pay_rep = client.get(f"/api/v1/payroll/reports?pay_month={today.month}&pay_year={today.year}", headers=headers).json()
        assert pay_rep["total_runs"] == 1
        assert Decimal(pay_rep["total_gross"]) == expected_gross

        assert client.get("/api/v1/employees/export", headers=headers).content[:2] == b"PK"
        assert client.get("/api/v1/payroll/export", headers=headers).content[:2] == b"PK"

        dash = client.get("/api/v1/dashboard?range_preset=this_month", headers=headers).json()
        assert dash["kpis"]["total_employees"] == 1
    finally:
        if company_id:
            with SessionLocal() as db:
                db.execute(delete(Payroll).where(Payroll.company_id == company_id))
                db.execute(delete(SalaryStructure).where(SalaryStructure.company_id == company_id))
                db.execute(delete(EmployeePerformance).where(EmployeePerformance.company_id == company_id))
                db.execute(delete(LeaveRequest).where(LeaveRequest.company_id == company_id))
                db.execute(delete(Attendance).where(Attendance.company_id == company_id))
                db.execute(delete(Employee).where(Employee.company_id == company_id))
                db.execute(delete(Designation).where(Designation.company_id == company_id))
                db.execute(delete(Shift).where(Shift.company_id == company_id))
                db.execute(delete(Department).where(Department.company_id == company_id))
                je_ids = db.scalars(select(JournalEntry.id).where(JournalEntry.company_id == company_id)).all()
                if je_ids:
                    db.execute(delete(JournalEntryLine).where(JournalEntryLine.journal_entry_id.in_(je_ids)))
                db.execute(delete(JournalEntry).where(JournalEntry.company_id == company_id))
                db.execute(delete(Notification).where(Notification.company_id == company_id))
                db.execute(delete(DocumentSequence).where(DocumentSequence.company_id == company_id))
                db.execute(delete(AuditLog).where(AuditLog.company_id == company_id))
                db.execute(delete(ExpenseCategory).where(ExpenseCategory.company_id == company_id))
                db.execute(delete(Account).where(Account.company_id == company_id))
                db.execute(delete(Warehouse).where(Warehouse.company_id == company_id))
                db.execute(delete(Unit).where(Unit.company_id == company_id))
                db.execute(delete(FinancialYear).where(FinancialYear.company_id == company_id))
                co = db.scalar(select(Company).where(Company.id == company_id))
                if co:
                    db.delete(co)
                db.commit()
