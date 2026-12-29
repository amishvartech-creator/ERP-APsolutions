from datetime import date, datetime, time
from decimal import Decimal
from typing import Literal, Optional
from pydantic import BaseModel, ConfigDict, EmailStr, Field


EmploymentStatus = Literal["ACTIVE", "PROBATION", "ON_LEAVE", "RESIGNED", "TERMINATED"]
AttendanceStatus = Literal["PRESENT", "ABSENT", "HALF_DAY", "ON_LEAVE", "HOLIDAY", "WEEK_OFF"]
LeaveType = Literal["CASUAL", "SICK", "EARNED", "UNPAID", "MATERNITY", "PATERNITY"]


class DepartmentCreateRequest(BaseModel):
    code: str = Field(min_length=2, max_length=32)
    name: str = Field(min_length=2, max_length=128)
    manager_employee_id: Optional[int] = None
    description: Optional[str] = Field(default=None, max_length=255)
    is_active: bool = True


class DepartmentUpdateRequest(DepartmentCreateRequest):
    pass


class DepartmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    company_id: int
    code: str
    name: str
    manager_employee_id: Optional[int] = None
    description: Optional[str] = None
    is_active: bool


class DesignationCreateRequest(BaseModel):
    department_id: Optional[int] = None
    title: str = Field(min_length=2, max_length=128)
    grade: Optional[str] = Field(default=None, max_length=32)
    is_active: bool = True


class DesignationUpdateRequest(DesignationCreateRequest):
    pass


class DesignationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    company_id: int
    department_id: Optional[int] = None
    title: str
    grade: Optional[str] = None
    is_active: bool


class ShiftCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=64)
    start_time: time
    end_time: time
    grace_minutes: int = Field(default=15, ge=0, le=180)
    working_hours: Decimal = Field(default=Decimal("8.00"), gt=0, le=24)
    is_active: bool = True


class ShiftUpdateRequest(ShiftCreateRequest):
    pass


class ShiftResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    company_id: int
    name: str
    start_time: time
    end_time: time
    grace_minutes: int
    working_hours: Decimal
    is_active: bool


class EmployeeCreateRequest(BaseModel):
    employee_code: Optional[str] = Field(default=None, max_length=32)
    user_id: Optional[int] = None
    full_name: str = Field(min_length=2, max_length=150)
    email: Optional[EmailStr] = None
    contact_number: Optional[str] = Field(default=None, max_length=32)
    department_id: Optional[int] = None
    designation_id: Optional[int] = None
    shift_id: Optional[int] = None
    joining_date: date
    salary: Decimal = Field(default=Decimal("0.00"), ge=0)
    employment_status: EmploymentStatus = "ACTIVE"
    address: Optional[str] = None
    bank_account_no: Optional[str] = Field(default=None, max_length=64)
    ifsc_code: Optional[str] = Field(default=None, max_length=20)
    pan_number: Optional[str] = Field(default=None, max_length=20)


class EmployeeUpdateRequest(EmployeeCreateRequest):
    pass


class AttendanceMarkRequest(BaseModel):
    employee_id: int
    attendance_date: date
    shift_id: Optional[int] = None
    check_in: Optional[datetime] = None
    check_out: Optional[datetime] = None
    status: AttendanceStatus = "PRESENT"
    overtime_hours: Decimal = Field(default=Decimal("0.00"), ge=0, le=24)
    notes: Optional[str] = Field(default=None, max_length=255)


class BulkAttendanceMarkRequest(BaseModel):
    records: list[AttendanceMarkRequest] = Field(min_length=1)


class LeaveRequestCreateRequest(BaseModel):
    employee_id: int
    leave_type: LeaveType = "CASUAL"
    start_date: date
    end_date: date
    days_count: Optional[Decimal] = Field(default=None, gt=0)
    reason: Optional[str] = None


class LeaveDecisionRequest(BaseModel):
    approve: bool = True
    rejection_reason: Optional[str] = Field(default=None, max_length=255)


class EmployeePerformanceCreateRequest(BaseModel):
    employee_id: int
    review_period: str = Field(min_length=2, max_length=64)
    rating: Decimal = Field(ge=Decimal("1.00"), le=Decimal("5.00"))
    kpi_score: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"), le=Decimal("100.00"))
    comments: Optional[str] = None
