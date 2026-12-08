"""
modules/melodi_hr/models/hr_model.py
====================================
Modèles SQLAlchemy async autonomes pour `melodi_hr` :
- Départements, Postes, Employés (organigramme)
- Contrats de travail
- Congés & Absences (types, allocations/soldes, demandes)
- Pointage & Feuilles de présence
- Paie de base (cycles de paie, bulletins)

Toutes les contraintes/index sont préfixés dynamiquement via `HRTables`.
Zéro FK SQL physique vers d'autres modules (`user_id`, `contact_id`, `branch_id`, `currency_code`, `*_media_id` sont logiques).
"""
from __future__ import annotations

import json
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import Date, ForeignKey, Index, Numeric, UniqueConstraint
from core.orm.model import (
    BaseModel,
    Boolean,
    DateTime,
    Integer,
    Mapped,
    String,
    Text,
    mapped_column,
)
from modules.melodi_hr.config import HRConfig, HRTables


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _loads_json(raw: str | None, fallback: Any) -> Any:
    if not raw:
        return fallback
    try:
        return json.loads(raw)
    except Exception:
        return fallback


def _dec(val: Any) -> float:
    if val is None:
        return 0.0
    if isinstance(val, Decimal):
        return float(val)
    try:
        return float(val)
    except Exception:
        return 0.0


class HRDepartmentModel(BaseModel):
    __tablename__ = HRTables.DEPARTMENTS
    __table_args__ = (
        UniqueConstraint("code", name=f"uq_{HRTables.DEPARTMENTS}_code"),
        Index(f"ix_{HRTables.DEPARTMENTS}_parent_active", "parent_department_id", "is_active"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    parent_department_id: Mapped[Optional[str]] = mapped_column(
        String(64),
        ForeignKey(
            f"{HRTables.DEPARTMENTS}.id",
            name=f"fk_{HRTables.DEPARTMENTS}_parent_department_id",
            ondelete="SET NULL",
        ),
        nullable=True,
    )
    # Référence logique intra-module vers HREmployeeModel.id (évite dépendance circulaire de DDL)
    manager_employee_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    # Identifiant logique inter-module vers melodi_branches
    branch_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)

    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow, nullable=False)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "code": self.code,
            "name": self.name,
            "description": self.description,
            "parent_department_id": self.parent_department_id,
            "manager_employee_id": self.manager_employee_id,
            "branch_id": self.branch_id,
            "is_active": self.is_active,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class HRJobPositionModel(BaseModel):
    __tablename__ = HRTables.JOB_POSITIONS
    __table_args__ = (
        UniqueConstraint("code", name=f"uq_{HRTables.JOB_POSITIONS}_code"),
        Index(f"ix_{HRTables.JOB_POSITIONS}_dept_active", "department_id", "is_active"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    department_id: Mapped[Optional[str]] = mapped_column(
        String(64),
        ForeignKey(
            f"{HRTables.DEPARTMENTS}.id",
            name=f"fk_{HRTables.JOB_POSITIONS}_department_id",
            ondelete="SET NULL",
        ),
        nullable=True,
    )
    min_salary: Mapped[Optional[Decimal]] = mapped_column(Numeric(15, 2), nullable=True)
    max_salary: Mapped[Optional[Decimal]] = mapped_column(Numeric(15, 2), nullable=True)
    currency_code: Mapped[Optional[str]] = mapped_column(String(10), default=HRConfig.DEFAULT_CURRENCY, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow, nullable=False)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "code": self.code,
            "title": self.title,
            "description": self.description,
            "department_id": self.department_id,
            "min_salary": _dec(self.min_salary) if self.min_salary is not None else None,
            "max_salary": _dec(self.max_salary) if self.max_salary is not None else None,
            "currency_code": self.currency_code,
            "is_active": self.is_active,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class HREmployeeModel(BaseModel):
    __tablename__ = HRTables.EMPLOYEES
    __table_args__ = (
        UniqueConstraint("employee_number", name=f"uq_{HRTables.EMPLOYEES}_employee_number"),
        Index(f"ix_{HRTables.EMPLOYEES}_status_dept", "status", "department_id"),
        Index(f"ix_{HRTables.EMPLOYEES}_manager_id", "manager_id"),
        Index(f"ix_{HRTables.EMPLOYEES}_user_id", "user_id"),
        Index(f"ix_{HRTables.EMPLOYEES}_email", "email"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    employee_number: Mapped[str] = mapped_column(String(40), nullable=False)
    first_name: Mapped[str] = mapped_column(String(100), nullable=False)
    last_name: Mapped[str] = mapped_column(String(100), nullable=False)
    display_name: Mapped[str] = mapped_column(String(200), nullable=False)

    email: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    phone: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    birth_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    gender: Mapped[Optional[str]] = mapped_column(String(24), nullable=True)

    hire_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    termination_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="active", nullable=False)
    employment_type: Mapped[str] = mapped_column(String(24), default="full_time", nullable=False)

    department_id: Mapped[Optional[str]] = mapped_column(
        String(64),
        ForeignKey(
            f"{HRTables.DEPARTMENTS}.id",
            name=f"fk_{HRTables.EMPLOYEES}_department_id",
            ondelete="SET NULL",
        ),
        nullable=True,
    )
    job_position_id: Mapped[Optional[str]] = mapped_column(
        String(64),
        ForeignKey(
            f"{HRTables.JOB_POSITIONS}.id",
            name=f"fk_{HRTables.EMPLOYEES}_job_position_id",
            ondelete="SET NULL",
        ),
        nullable=True,
    )
    manager_id: Mapped[Optional[str]] = mapped_column(
        String(64),
        ForeignKey(
            f"{HRTables.EMPLOYEES}.id",
            name=f"fk_{HRTables.EMPLOYEES}_manager_id",
            ondelete="SET NULL",
        ),
        nullable=True,
    )

    # Identifiants logiques inter-modules (zéro FK SQL physique)
    user_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    contact_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    branch_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    avatar_media_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)

    work_location: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    emergency_contact_name: Mapped[Optional[str]] = mapped_column(String(140), nullable=True)
    emergency_contact_phone: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    metadata_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow, nullable=False)

    def to_dict(
        self,
        *,
        department_name: str | None = None,
        job_title: str | None = None,
        manager_name: str | None = None,
    ) -> dict[str, Any]:
        data: dict[str, Any] = {
            "id": self.id,
            "employee_number": self.employee_number,
            "first_name": self.first_name,
            "last_name": self.last_name,
            "display_name": self.display_name,
            "email": self.email,
            "phone": self.phone,
            "birth_date": self.birth_date.isoformat() if self.birth_date else None,
            "gender": self.gender,
            "hire_date": self.hire_date.isoformat() if self.hire_date else None,
            "termination_date": self.termination_date.isoformat() if self.termination_date else None,
            "status": self.status,
            "employment_type": self.employment_type,
            "department_id": self.department_id,
            "job_position_id": self.job_position_id,
            "manager_id": self.manager_id,
            "user_id": self.user_id,
            "contact_id": self.contact_id,
            "branch_id": self.branch_id,
            "avatar_media_id": self.avatar_media_id,
            "work_location": self.work_location,
            "emergency_contact_name": self.emergency_contact_name,
            "emergency_contact_phone": self.emergency_contact_phone,
            "notes": self.notes,
            "metadata": _loads_json(self.metadata_json, {}),
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
        if department_name is not None:
            data["department_name"] = department_name
        if job_title is not None:
            data["job_title"] = job_title
        if manager_name is not None:
            data["manager_name"] = manager_name
        return data


class HRContractModel(BaseModel):
    __tablename__ = HRTables.CONTRACTS
    __table_args__ = (
        UniqueConstraint("reference", name=f"uq_{HRTables.CONTRACTS}_reference"),
        Index(f"ix_{HRTables.CONTRACTS}_employee_status", "employee_id", "status"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    reference: Mapped[str] = mapped_column(String(60), nullable=False)
    employee_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey(
            f"{HRTables.EMPLOYEES}.id",
            name=f"fk_{HRTables.CONTRACTS}_employee_id",
            ondelete="CASCADE",
        ),
        nullable=False,
    )
    contract_type: Mapped[str] = mapped_column(String(24), default="cdi", nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="active", nullable=False)

    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    probation_end_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    base_salary: Mapped[Decimal] = mapped_column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    currency_code: Mapped[Optional[str]] = mapped_column(String(10), default=HRConfig.DEFAULT_CURRENCY, nullable=True)
    pay_frequency: Mapped[str] = mapped_column(String(20), default="monthly", nullable=False)
    weekly_hours: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("40.00"), nullable=False)

    department_id: Mapped[Optional[str]] = mapped_column(
        String(64),
        ForeignKey(
            f"{HRTables.DEPARTMENTS}.id",
            name=f"fk_{HRTables.CONTRACTS}_department_id",
            ondelete="SET NULL",
        ),
        nullable=True,
    )
    job_position_id: Mapped[Optional[str]] = mapped_column(
        String(64),
        ForeignKey(
            f"{HRTables.JOB_POSITIONS}.id",
            name=f"fk_{HRTables.CONTRACTS}_job_position_id",
            ondelete="SET NULL",
        ),
        nullable=True,
    )
    # Identifiant logique vers melodi_media
    document_media_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow, nullable=False)

    def to_dict(self, *, employee_name: str | None = None) -> dict[str, Any]:
        data = {
            "id": self.id,
            "reference": self.reference,
            "employee_id": self.employee_id,
            "contract_type": self.contract_type,
            "status": self.status,
            "start_date": self.start_date.isoformat() if self.start_date else None,
            "end_date": self.end_date.isoformat() if self.end_date else None,
            "probation_end_date": self.probation_end_date.isoformat() if self.probation_end_date else None,
            "base_salary": _dec(self.base_salary),
            "currency_code": self.currency_code or HRConfig.DEFAULT_CURRENCY,
            "pay_frequency": self.pay_frequency,
            "weekly_hours": _dec(self.weekly_hours),
            "department_id": self.department_id,
            "job_position_id": self.job_position_id,
            "document_media_id": self.document_media_id,
            "notes": self.notes,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
        if employee_name is not None:
            data["employee_name"] = employee_name
        return data


class HRLeaveTypeModel(BaseModel):
    __tablename__ = HRTables.LEAVE_TYPES
    __table_args__ = (
        UniqueConstraint("code", name=f"uq_{HRTables.LEAVE_TYPES}_code"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    default_days_per_year: Mapped[Decimal] = mapped_column(Numeric(6, 2), default=Decimal("0.00"), nullable=False)
    is_paid: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    requires_approval: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    color: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, nullable=False)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "code": self.code,
            "name": self.name,
            "description": self.description,
            "default_days_per_year": _dec(self.default_days_per_year),
            "is_paid": self.is_paid,
            "requires_approval": self.requires_approval,
            "color": self.color,
            "is_active": self.is_active,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class HRLeaveAllocationModel(BaseModel):
    __tablename__ = HRTables.LEAVE_ALLOCATIONS
    __table_args__ = (
        UniqueConstraint("employee_id", "leave_type_id", "year", name=f"uq_{HRTables.LEAVE_ALLOCATIONS}_emp_type_year"),
        Index(f"ix_{HRTables.LEAVE_ALLOCATIONS}_emp_year", "employee_id", "year"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    employee_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey(
            f"{HRTables.EMPLOYEES}.id",
            name=f"fk_{HRTables.LEAVE_ALLOCATIONS}_employee_id",
            ondelete="CASCADE",
        ),
        nullable=False,
    )
    leave_type_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey(
            f"{HRTables.LEAVE_TYPES}.id",
            name=f"fk_{HRTables.LEAVE_ALLOCATIONS}_leave_type_id",
            ondelete="CASCADE",
        ),
        nullable=False,
    )
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    allocated_days: Mapped[Decimal] = mapped_column(Numeric(6, 2), default=Decimal("0.00"), nullable=False)
    used_days: Mapped[Decimal] = mapped_column(Numeric(6, 2), default=Decimal("0.00"), nullable=False)
    remaining_days: Mapped[Decimal] = mapped_column(Numeric(6, 2), default=Decimal("0.00"), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow, nullable=False)

    def to_dict(self, *, employee_name: str | None = None, leave_type_name: str | None = None) -> dict[str, Any]:
        data = {
            "id": self.id,
            "employee_id": self.employee_id,
            "leave_type_id": self.leave_type_id,
            "year": self.year,
            "allocated_days": _dec(self.allocated_days),
            "used_days": _dec(self.used_days),
            "remaining_days": _dec(self.remaining_days),
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
        if employee_name is not None:
            data["employee_name"] = employee_name
        if leave_type_name is not None:
            data["leave_type_name"] = leave_type_name
        return data


class HRLeaveRequestModel(BaseModel):
    __tablename__ = HRTables.LEAVE_REQUESTS
    __table_args__ = (
        Index(f"ix_{HRTables.LEAVE_REQUESTS}_emp_status", "employee_id", "status"),
        Index(f"ix_{HRTables.LEAVE_REQUESTS}_dates", "start_date", "end_date"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    employee_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey(
            f"{HRTables.EMPLOYEES}.id",
            name=f"fk_{HRTables.LEAVE_REQUESTS}_employee_id",
            ondelete="CASCADE",
        ),
        nullable=False,
    )
    leave_type_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey(
            f"{HRTables.LEAVE_TYPES}.id",
            name=f"fk_{HRTables.LEAVE_REQUESTS}_leave_type_id",
            ondelete="CASCADE",
        ),
        nullable=False,
    )
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    days_count: Mapped[Decimal] = mapped_column(Numeric(6, 2), default=Decimal("1.00"), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="pending", nullable=False)
    reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    approver_employee_id: Mapped[Optional[str]] = mapped_column(
        String(64),
        ForeignKey(
            f"{HRTables.EMPLOYEES}.id",
            name=f"fk_{HRTables.LEAVE_REQUESTS}_approver_employee_id",
            ondelete="SET NULL",
        ),
        nullable=True,
    )
    # Identifiant logique vers base.user
    approver_user_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    decision_note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    decided_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow, nullable=False)

    def to_dict(self, *, employee_name: str | None = None, leave_type_name: str | None = None) -> dict[str, Any]:
        data = {
            "id": self.id,
            "employee_id": self.employee_id,
            "leave_type_id": self.leave_type_id,
            "start_date": self.start_date.isoformat() if self.start_date else None,
            "end_date": self.end_date.isoformat() if self.end_date else None,
            "days_count": _dec(self.days_count),
            "status": self.status,
            "reason": self.reason,
            "approver_employee_id": self.approver_employee_id,
            "approver_user_id": self.approver_user_id,
            "decision_note": self.decision_note,
            "decided_at": self.decided_at.isoformat() if self.decided_at else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
        if employee_name is not None:
            data["employee_name"] = employee_name
        if leave_type_name is not None:
            data["leave_type_name"] = leave_type_name
        return data


class HRAttendanceModel(BaseModel):
    __tablename__ = HRTables.ATTENDANCES
    __table_args__ = (
        Index(f"ix_{HRTables.ATTENDANCES}_emp_date", "employee_id", "work_date"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    employee_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey(
            f"{HRTables.EMPLOYEES}.id",
            name=f"fk_{HRTables.ATTENDANCES}_employee_id",
            ondelete="CASCADE",
        ),
        nullable=False,
    )
    work_date: Mapped[date] = mapped_column(Date, nullable=False)
    check_in: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    check_out: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    worked_hours: Mapped[Decimal] = mapped_column(Numeric(6, 2), default=Decimal("0.00"), nullable=False)
    overtime_hours: Mapped[Decimal] = mapped_column(Numeric(6, 2), default=Decimal("0.00"), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="present", nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow, nullable=False)

    def to_dict(self, *, employee_name: str | None = None) -> dict[str, Any]:
        data = {
            "id": self.id,
            "employee_id": self.employee_id,
            "work_date": self.work_date.isoformat() if self.work_date else None,
            "check_in": self.check_in.isoformat() if self.check_in else None,
            "check_out": self.check_out.isoformat() if self.check_out else None,
            "worked_hours": _dec(self.worked_hours),
            "overtime_hours": _dec(self.overtime_hours),
            "status": self.status,
            "notes": self.notes,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
        if employee_name is not None:
            data["employee_name"] = employee_name
        return data


class HRPayrollRunModel(BaseModel):
    __tablename__ = HRTables.PAYROLL_RUNS
    __table_args__ = (
        UniqueConstraint("code", name=f"uq_{HRTables.PAYROLL_RUNS}_code"),
        Index(f"ix_{HRTables.PAYROLL_RUNS}_status_period", "status", "period_start"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="draft", nullable=False)
    currency_code: Mapped[Optional[str]] = mapped_column(String(10), default=HRConfig.DEFAULT_CURRENCY, nullable=True)

    total_gross: Mapped[Decimal] = mapped_column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    total_deductions: Mapped[Decimal] = mapped_column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    total_net: Mapped[Decimal] = mapped_column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    payslip_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # Identifiant logique vers base.user
    created_by: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow, nullable=False)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "code": self.code,
            "name": self.name,
            "period_start": self.period_start.isoformat() if self.period_start else None,
            "period_end": self.period_end.isoformat() if self.period_end else None,
            "status": self.status,
            "currency_code": self.currency_code or HRConfig.DEFAULT_CURRENCY,
            "total_gross": _dec(self.total_gross),
            "total_deductions": _dec(self.total_deductions),
            "total_net": _dec(self.total_net),
            "payslip_count": self.payslip_count,
            "notes": self.notes,
            "created_by": self.created_by,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class HRPayslipModel(BaseModel):
    __tablename__ = HRTables.PAYSLIPS
    __table_args__ = (
        UniqueConstraint("reference", name=f"uq_{HRTables.PAYSLIPS}_reference"),
        Index(f"ix_{HRTables.PAYSLIPS}_run_status", "payroll_run_id", "status"),
        Index(f"ix_{HRTables.PAYSLIPS}_emp_period", "employee_id", "period_start"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    reference: Mapped[str] = mapped_column(String(60), nullable=False)
    payroll_run_id: Mapped[Optional[str]] = mapped_column(
        String(64),
        ForeignKey(
            f"{HRTables.PAYROLL_RUNS}.id",
            name=f"fk_{HRTables.PAYSLIPS}_payroll_run_id",
            ondelete="SET NULL",
        ),
        nullable=True,
    )
    employee_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey(
            f"{HRTables.EMPLOYEES}.id",
            name=f"fk_{HRTables.PAYSLIPS}_employee_id",
            ondelete="CASCADE",
        ),
        nullable=False,
    )
    contract_id: Mapped[Optional[str]] = mapped_column(
        String(64),
        ForeignKey(
            f"{HRTables.CONTRACTS}.id",
            name=f"fk_{HRTables.PAYSLIPS}_contract_id",
            ondelete="SET NULL",
        ),
        nullable=True,
    )
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="draft", nullable=False)
    currency_code: Mapped[Optional[str]] = mapped_column(String(10), default=HRConfig.DEFAULT_CURRENCY, nullable=True)

    base_salary: Mapped[Decimal] = mapped_column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    total_allowances: Mapped[Decimal] = mapped_column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    total_deductions: Mapped[Decimal] = mapped_column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    gross_salary: Mapped[Decimal] = mapped_column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    net_salary: Mapped[Decimal] = mapped_column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)

    worked_days: Mapped[Decimal] = mapped_column(Numeric(6, 2), default=Decimal("0.00"), nullable=False)
    leave_days: Mapped[Decimal] = mapped_column(Numeric(6, 2), default=Decimal("0.00"), nullable=False)
    lines_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    paid_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow, nullable=False)

    def to_dict(self, *, employee_name: str | None = None, employee_number: str | None = None) -> dict[str, Any]:
        data = {
            "id": self.id,
            "reference": self.reference,
            "payroll_run_id": self.payroll_run_id,
            "employee_id": self.employee_id,
            "contract_id": self.contract_id,
            "period_start": self.period_start.isoformat() if self.period_start else None,
            "period_end": self.period_end.isoformat() if self.period_end else None,
            "status": self.status,
            "currency_code": self.currency_code or HRConfig.DEFAULT_CURRENCY,
            "base_salary": _dec(self.base_salary),
            "total_allowances": _dec(self.total_allowances),
            "total_deductions": _dec(self.total_deductions),
            "gross_salary": _dec(self.gross_salary),
            "net_salary": _dec(self.net_salary),
            "worked_days": _dec(self.worked_days),
            "leave_days": _dec(self.leave_days),
            "lines": _loads_json(self.lines_json, []),
            "paid_at": self.paid_at.isoformat() if self.paid_at else None,
            "notes": self.notes,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
        if employee_name is not None:
            data["employee_name"] = employee_name
        if employee_number is not None:
            data["employee_number"] = employee_number
        return data
