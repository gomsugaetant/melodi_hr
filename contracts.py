from __future__ import annotations

from typing import Any, TypedDict


class HREmployeePayload(TypedDict, total=False):
    id: str
    employee_number: str
    first_name: str
    last_name: str
    display_name: str
    email: str | None
    phone: str | None
    birth_date: str | None
    gender: str | None
    hire_date: str | None
    termination_date: str | None
    status: str
    employment_type: str
    department_id: str | None
    job_position_id: str | None
    manager_id: str | None
    user_id: str | None
    contact_id: str | None
    branch_id: str | None
    avatar_media_id: str | None
    work_location: str | None
    emergency_contact_name: str | None
    emergency_contact_phone: str | None
    notes: str | None
    metadata: dict[str, Any]


class HRContractPayload(TypedDict, total=False):
    id: str
    reference: str
    employee_id: str
    contract_type: str
    status: str
    start_date: str
    end_date: str | None
    probation_end_date: str | None
    base_salary: float | str
    currency_code: str
    pay_frequency: str
    weekly_hours: float
    department_id: str | None
    job_position_id: str | None
    document_media_id: str | None
    notes: str | None


class HRLeaveRequestPayload(TypedDict, total=False):
    employee_id: str
    leave_type_id: str
    start_date: str
    end_date: str
    days_count: float | None
    reason: str | None


class HRPayrollRunPayload(TypedDict, total=False):
    id: str
    code: str
    name: str
    period_start: str
    period_end: str
    currency_code: str
    notes: str | None


class HRBeforeDeleteFilterPayload(TypedDict):
    entity: Any
    entity_id: str
    session: Any
    allowed: bool
    reason: str | None
