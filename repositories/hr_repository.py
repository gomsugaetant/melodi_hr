from __future__ import annotations

from datetime import date
from typing import Any, Sequence

from sqlalchemy import func, or_, select

from modules.melodi_hr.config import HRConfig
from modules.melodi_hr.models.hr_model import (
    HRAttendanceModel,
    HRContractModel,
    HRDepartmentModel,
    HREmployeeModel,
    HRJobPositionModel,
    HRLeaveAllocationModel,
    HRLeaveRequestModel,
    HRLeaveTypeModel,
    HRPayrollRunModel,
    HRPayslipModel,
)


class HRRepository:
    def __init__(self, module: Any) -> None:
        self.module = module

    def _clamp_pagination(self, limit: int | None, offset: int | None) -> tuple[int, int]:
        lim = HRConfig.DEFAULT_LIMIT if limit is None else max(1, min(int(limit), HRConfig.MAX_LIMIT))
        off = 0 if offset is None else max(0, int(offset))
        return lim, off

    async def get_stats(self) -> dict[str, Any]:
        today = date.today()
        async with self.module.app.db.get_session() as session:
            total_employees = int((await session.execute(select(func.count(HREmployeeModel.id)))).scalar() or 0)
            active_employees = int(
                (await session.execute(select(func.count(HREmployeeModel.id)).where(HREmployeeModel.status.in_(("active", "probation"))))).scalar()
                or 0
            )
            departments = int((await session.execute(select(func.count(HRDepartmentModel.id)))).scalar() or 0)
            active_contracts = int(
                (await session.execute(select(func.count(HRContractModel.id)).where(HRContractModel.status == "active"))).scalar()
                or 0
            )
            pending_leaves = int(
                (await session.execute(select(func.count(HRLeaveRequestModel.id)).where(HRLeaveRequestModel.status == "pending"))).scalar()
                or 0
            )
            present_today = int(
                (
                    await session.execute(
                        select(func.count(HRAttendanceModel.id)).where(
                            HRAttendanceModel.work_date == today,
                            HRAttendanceModel.status != "absent",
                        )
                    )
                ).scalar()
                or 0
            )
            payroll_runs = int((await session.execute(select(func.count(HRPayrollRunModel.id)))).scalar() or 0)
            return {
                "total_employees": total_employees,
                "active_employees": active_employees,
                "departments": departments,
                "active_contracts": active_contracts,
                "pending_leaves": pending_leaves,
                "present_today": present_today,
                "payroll_runs": payroll_runs,
            }

    # ─── Departments & Positions ───────────────────────────────────────────────

    async def list_departments(self, *, active_only: bool = False) -> list[HRDepartmentModel]:
        async with self.module.app.db.get_session() as session:
            stmt = select(HRDepartmentModel)
            if active_only:
                stmt = stmt.where(HRDepartmentModel.is_active.is_(True))
            stmt = stmt.order_by(HRDepartmentModel.name.asc())
            return list((await session.execute(stmt)).scalars().all())

    async def get_department(self, department_id: str, *, session: Any | None = None) -> HRDepartmentModel | None:
        if session is not None:
            return (await session.execute(select(HRDepartmentModel).where(HRDepartmentModel.id == department_id))).scalar_one_or_none()
        async with self.module.app.db.get_session() as s:
            return (await s.execute(select(HRDepartmentModel).where(HRDepartmentModel.id == department_id))).scalar_one_or_none()

    async def list_positions(self, *, department_id: str | None = None, active_only: bool = False) -> list[HRJobPositionModel]:
        async with self.module.app.db.get_session() as session:
            stmt = select(HRJobPositionModel)
            if department_id:
                stmt = stmt.where(HRJobPositionModel.department_id == department_id)
            if active_only:
                stmt = stmt.where(HRJobPositionModel.is_active.is_(True))
            stmt = stmt.order_by(HRJobPositionModel.title.asc())
            return list((await session.execute(stmt)).scalars().all())

    async def get_position(self, position_id: str, *, session: Any | None = None) -> HRJobPositionModel | None:
        if session is not None:
            return (await session.execute(select(HRJobPositionModel).where(HRJobPositionModel.id == position_id))).scalar_one_or_none()
        async with self.module.app.db.get_session() as s:
            return (await s.execute(select(HRJobPositionModel).where(HRJobPositionModel.id == position_id))).scalar_one_or_none()

    # ─── Employees ─────────────────────────────────────────────────────────────

    async def list_employees(
        self,
        *,
        search: str | None = None,
        department_id: str | None = None,
        status: str | None = None,
        branch_id: str | None = None,
        ids: Sequence[str] | None = None,
        limit: int | None = None,
        offset: int | None = None,
    ) -> tuple[list[HREmployeeModel], int]:
        lim, off = self._clamp_pagination(limit, offset)
        async with self.module.app.db.get_session() as session:
            stmt = select(HREmployeeModel)
            if department_id:
                stmt = stmt.where(HREmployeeModel.department_id == department_id.strip())
            if status in HRConfig.VALID_EMPLOYEE_STATUSES:
                stmt = stmt.where(HREmployeeModel.status == status)
            if branch_id:
                stmt = stmt.where(HREmployeeModel.branch_id == branch_id.strip())
            if ids:
                clean = [str(i).strip() for i in ids if i]
                if clean:
                    stmt = stmt.where(HREmployeeModel.id.in_(clean))
            if search:
                like = f"%{search.strip()}%"
                stmt = stmt.where(
                    or_(
                        HREmployeeModel.display_name.ilike(like),
                        HREmployeeModel.employee_number.ilike(like),
                        HREmployeeModel.email.ilike(like),
                        HREmployeeModel.phone.ilike(like),
                    )
                )
            total = int((await session.execute(select(func.count()).select_from(stmt.subquery()))).scalar() or 0)
            stmt = stmt.order_by(HREmployeeModel.display_name.asc()).limit(lim).offset(off)
            return list((await session.execute(stmt)).scalars().all()), total

    async def get_employee(self, employee_id: str, *, session: Any | None = None) -> HREmployeeModel | None:
        if session is not None:
            return (await session.execute(select(HREmployeeModel).where(HREmployeeModel.id == employee_id))).scalar_one_or_none()
        async with self.module.app.db.get_session() as s:
            return (await s.execute(select(HREmployeeModel).where(HREmployeeModel.id == employee_id))).scalar_one_or_none()

    async def next_employee_number(self, session: Any) -> str:
        cnt = int((await session.execute(select(func.count(HREmployeeModel.id)))).scalar() or 0) + 1
        while True:
            code = f"EMP-{cnt:04d}"
            exists = (await session.execute(select(HREmployeeModel.id).where(HREmployeeModel.employee_number == code))).scalar_one_or_none()
            if not exists:
                return code
            cnt += 1

    async def get_lookup_maps(self) -> tuple[dict[str, str], dict[str, str], dict[str, str]]:
        async with self.module.app.db.get_session() as session:
            depts = {d.id: d.name for d in (await session.execute(select(HRDepartmentModel))).scalars().all()}
            pos = {p.id: p.title for p in (await session.execute(select(HRJobPositionModel))).scalars().all()}
            emps = {e.id: e.display_name for e in (await session.execute(select(HREmployeeModel))).scalars().all()}
            return depts, pos, emps

    # ─── Contracts ─────────────────────────────────────────────────────────────

    async def list_contracts(
        self,
        *,
        employee_id: str | None = None,
        status: str | None = None,
        limit: int | None = None,
        offset: int | None = None,
    ) -> tuple[list[tuple[HRContractModel, str | None]], int]:
        lim, off = self._clamp_pagination(limit, offset)
        async with self.module.app.db.get_session() as session:
            stmt = select(HRContractModel, HREmployeeModel.display_name).outerjoin(
                HREmployeeModel, HREmployeeModel.id == HRContractModel.employee_id
            )
            if employee_id:
                stmt = stmt.where(HRContractModel.employee_id == employee_id.strip())
            if status in HRConfig.VALID_CONTRACT_STATUSES:
                stmt = stmt.where(HRContractModel.status == status)
            total = int((await session.execute(select(func.count()).select_from(stmt.subquery()))).scalar() or 0)
            stmt = stmt.order_by(HRContractModel.start_date.desc()).limit(lim).offset(off)
            return list((await session.execute(stmt)).all()), total

    async def get_contract(self, contract_id: str, *, session: Any | None = None) -> HRContractModel | None:
        if session is not None:
            return (await session.execute(select(HRContractModel).where(HRContractModel.id == contract_id))).scalar_one_or_none()
        async with self.module.app.db.get_session() as s:
            return (await s.execute(select(HRContractModel).where(HRContractModel.id == contract_id))).scalar_one_or_none()

    # ─── Leaves ────────────────────────────────────────────────────────────────

    async def list_leave_types(self, *, active_only: bool = False) -> list[HRLeaveTypeModel]:
        async with self.module.app.db.get_session() as session:
            stmt = select(HRLeaveTypeModel)
            if active_only:
                stmt = stmt.where(HRLeaveTypeModel.is_active.is_(True))
            return list((await session.execute(stmt.order_by(HRLeaveTypeModel.name.asc()))).scalars().all())

    async def get_leave_type(self, type_id: str, *, session: Any | None = None) -> HRLeaveTypeModel | None:
        if session is not None:
            return (await session.execute(select(HRLeaveTypeModel).where(HRLeaveTypeModel.id == type_id))).scalar_one_or_none()
        async with self.module.app.db.get_session() as s:
            return (await s.execute(select(HRLeaveTypeModel).where(HRLeaveTypeModel.id == type_id))).scalar_one_or_none()

    async def list_leave_allocations(
        self, *, employee_id: str | None = None, year: int | None = None
    ) -> list[tuple[HRLeaveAllocationModel, str | None, str | None]]:
        async with self.module.app.db.get_session() as session:
            stmt = (
                select(HRLeaveAllocationModel, HREmployeeModel.display_name, HRLeaveTypeModel.name)
                .outerjoin(HREmployeeModel, HREmployeeModel.id == HRLeaveAllocationModel.employee_id)
                .outerjoin(HRLeaveTypeModel, HRLeaveTypeModel.id == HRLeaveAllocationModel.leave_type_id)
            )
            if employee_id:
                stmt = stmt.where(HRLeaveAllocationModel.employee_id == employee_id.strip())
            if year is not None:
                stmt = stmt.where(HRLeaveAllocationModel.year == int(year))
            stmt = stmt.order_by(HRLeaveAllocationModel.year.desc())
            return list((await session.execute(stmt)).all())

    async def list_leave_requests(
        self,
        *,
        employee_id: str | None = None,
        status: str | None = None,
        limit: int | None = None,
        offset: int | None = None,
    ) -> tuple[list[tuple[HRLeaveRequestModel, str | None, str | None]], int]:
        lim, off = self._clamp_pagination(limit, offset)
        async with self.module.app.db.get_session() as session:
            stmt = (
                select(HRLeaveRequestModel, HREmployeeModel.display_name, HRLeaveTypeModel.name)
                .outerjoin(HREmployeeModel, HREmployeeModel.id == HRLeaveRequestModel.employee_id)
                .outerjoin(HRLeaveTypeModel, HRLeaveTypeModel.id == HRLeaveRequestModel.leave_type_id)
            )
            if employee_id:
                stmt = stmt.where(HRLeaveRequestModel.employee_id == employee_id.strip())
            if status in HRConfig.VALID_LEAVE_STATUSES:
                stmt = stmt.where(HRLeaveRequestModel.status == status)
            total = int((await session.execute(select(func.count()).select_from(stmt.subquery()))).scalar() or 0)
            stmt = stmt.order_by(HRLeaveRequestModel.created_at.desc()).limit(lim).offset(off)
            return list((await session.execute(stmt)).all()), total

    async def get_leave_request(self, request_id: str, *, session: Any | None = None) -> HRLeaveRequestModel | None:
        if session is not None:
            return (await session.execute(select(HRLeaveRequestModel).where(HRLeaveRequestModel.id == request_id))).scalar_one_or_none()
        async with self.module.app.db.get_session() as s:
            return (await s.execute(select(HRLeaveRequestModel).where(HRLeaveRequestModel.id == request_id))).scalar_one_or_none()

    # ─── Attendance ────────────────────────────────────────────────────────────

    async def list_attendances(
        self,
        *,
        employee_id: str | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        limit: int | None = None,
        offset: int | None = None,
    ) -> tuple[list[tuple[HRAttendanceModel, str | None]], int]:
        lim, off = self._clamp_pagination(limit, offset)
        async with self.module.app.db.get_session() as session:
            stmt = select(HRAttendanceModel, HREmployeeModel.display_name).outerjoin(
                HREmployeeModel, HREmployeeModel.id == HRAttendanceModel.employee_id
            )
            if employee_id:
                stmt = stmt.where(HRAttendanceModel.employee_id == employee_id.strip())
            if date_from:
                stmt = stmt.where(HRAttendanceModel.work_date >= date_from)
            if date_to:
                stmt = stmt.where(HRAttendanceModel.work_date <= date_to)
            total = int((await session.execute(select(func.count()).select_from(stmt.subquery()))).scalar() or 0)
            stmt = stmt.order_by(HRAttendanceModel.work_date.desc(), HRAttendanceModel.created_at.desc()).limit(lim).offset(off)
            return list((await session.execute(stmt)).all()), total

    async def get_attendance(self, attendance_id: str, *, session: Any | None = None) -> HRAttendanceModel | None:
        if session is not None:
            return (await session.execute(select(HRAttendanceModel).where(HRAttendanceModel.id == attendance_id))).scalar_one_or_none()
        async with self.module.app.db.get_session() as s:
            return (await s.execute(select(HRAttendanceModel).where(HRAttendanceModel.id == attendance_id))).scalar_one_or_none()

    # ─── Payroll ───────────────────────────────────────────────────────────────

    async def list_payroll_runs(self, *, status: str | None = None) -> list[HRPayrollRunModel]:
        async with self.module.app.db.get_session() as session:
            stmt = select(HRPayrollRunModel)
            if status in HRConfig.VALID_PAYROLL_RUN_STATUSES:
                stmt = stmt.where(HRPayrollRunModel.status == status)
            return list((await session.execute(stmt.order_by(HRPayrollRunModel.period_start.desc()))).scalars().all())

    async def get_payroll_run(self, run_id: str, *, session: Any | None = None) -> HRPayrollRunModel | None:
        if session is not None:
            return (await session.execute(select(HRPayrollRunModel).where(HRPayrollRunModel.id == run_id))).scalar_one_or_none()
        async with self.module.app.db.get_session() as s:
            return (await s.execute(select(HRPayrollRunModel).where(HRPayrollRunModel.id == run_id))).scalar_one_or_none()

    async def list_payslips(
        self,
        *,
        payroll_run_id: str | None = None,
        employee_id: str | None = None,
        status: str | None = None,
        limit: int | None = None,
        offset: int | None = None,
    ) -> tuple[list[tuple[HRPayslipModel, str | None, str | None]], int]:
        lim, off = self._clamp_pagination(limit, offset)
        async with self.module.app.db.get_session() as session:
            stmt = select(HRPayslipModel, HREmployeeModel.display_name, HREmployeeModel.employee_number).outerjoin(
                HREmployeeModel, HREmployeeModel.id == HRPayslipModel.employee_id
            )
            if payroll_run_id:
                stmt = stmt.where(HRPayslipModel.payroll_run_id == payroll_run_id.strip())
            if employee_id:
                stmt = stmt.where(HRPayslipModel.employee_id == employee_id.strip())
            if status in HRConfig.VALID_PAYSLIP_STATUSES:
                stmt = stmt.where(HRPayslipModel.status == status)
            total = int((await session.execute(select(func.count()).select_from(stmt.subquery()))).scalar() or 0)
            stmt = stmt.order_by(HRPayslipModel.period_start.desc(), HRPayslipModel.created_at.desc()).limit(lim).offset(off)
            return list((await session.execute(stmt)).all()), total

    async def get_payslip(self, payslip_id: str, *, session: Any | None = None) -> HRPayslipModel | None:
        if session is not None:
            return (await session.execute(select(HRPayslipModel).where(HRPayslipModel.id == payslip_id))).scalar_one_or_none()
        async with self.module.app.db.get_session() as s:
            return (await s.execute(select(HRPayslipModel).where(HRPayslipModel.id == payslip_id))).scalar_one_or_none()
