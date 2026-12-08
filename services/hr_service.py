from __future__ import annotations

import json
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select, update as sqla_update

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
from modules.melodi_hr.repositories.hr_repository import HRRepository


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _parse_date(val: Any) -> date | None:
    if not val:
        return None
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val
    try:
        return date.fromisoformat(str(val).strip()[:10])
    except Exception:
        return None


def _parse_dt(val: Any) -> datetime | None:
    if not val:
        return None
    if isinstance(val, datetime):
        return val.replace(tzinfo=None)
    try:
        dt = datetime.fromisoformat(str(val).strip().replace("Z", "+00:00"))
        return dt.astimezone(timezone.utc).replace(tzinfo=None) if dt.tzinfo else dt
    except Exception:
        return None


def _to_dec(val: Any, default: str = "0.00") -> Decimal:
    if val is None or val == "":
        return Decimal(default)
    try:
        return Decimal(str(val)).quantize(Decimal("0.01"))
    except Exception:
        return Decimal(default)


def _business_days(start: date, end: date) -> Decimal:
    if end < start:
        return Decimal("0.00")
    cur = start
    days = 0
    while cur <= end:
        if cur.weekday() < 5:
            days += 1
        cur += timedelta(days=1)
    return Decimal(str(max(1, days))).quantize(Decimal("0.01"))


class HRError(Exception):
    status_code = 400
    code = "HR_ERROR"

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        status_code: int | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        if code:
            self.code = code
        if status_code:
            self.status_code = status_code
        self.details = details or {}


class HRValidationError(HRError):
    status_code = 400
    code = "VALIDATION_FAILED"


class HRNotFoundError(HRError):
    status_code = 404
    code = "NOT_FOUND"


class HRVetoError(HRError):
    status_code = 409
    code = "DELETE_RESTRICTED"


class HRService:
    def __init__(self, module: Any) -> None:
        self.module = module
        self.repo = HRRepository(module)

    async def _emit_event(self, event_name: str, payload: dict[str, Any]) -> None:
        try:
            await self.module.notify_event_listener(event_name, payload)
        except Exception:
            pass
        event_bus = getattr(getattr(self.module, "app", None), "event_bus", None)
        if event_bus and hasattr(event_bus, "publish"):
            try:
                await event_bus.publish(self.module.dirname, event_name, payload)
            except Exception:
                pass

    async def _run_before_delete(self, hook_name: str, entity: Any, entity_id: str, session: Any) -> None:
        payload = {
            "entity": entity,
            "entity_id": entity_id,
            "session": session,
            "allowed": True,
            "reason": None,
        }
        result = await self.module.execute_filter(hook_name, payload)
        if isinstance(result, dict) and result.get("allowed", True) is False:
            raise HRVetoError(result.get("reason") or "Suppression refusée par un module dépendant.")

    async def _notify_user(self, user_id: str | None, title: str, message: str, link: str = "/admin/melodi_hr/") -> None:
        if not user_id:
            return
        hm = getattr(getattr(self.module, "app", None), "hook_manager", None)
        if not hm or not getattr(hm, "action", None):
            return
        try:
            await hm.action.execute(
                "melodi_notifications",
                "notify",
                {
                    "user_id": user_id,
                    "title": title,
                    "message": message,
                    "link": link,
                    "source_module": "melodi_hr",
                },
            )
        except Exception:
            pass

    async def _sync_employee_search(self, emp_dict: dict[str, Any], *, remove: bool = False) -> None:
        hm = getattr(getattr(self.module, "app", None), "hook_manager", None)
        if not hm or not getattr(hm, "action", None):
            return
        try:
            if remove:
                await hm.action.execute(
                    "melodi_search",
                    "remove_document",
                    {"source": "melodi_hr_employees", "document_id": emp_dict["id"]},
                )
            else:
                await hm.action.execute(
                    "melodi_search",
                    "index_document",
                    {
                        "source": "melodi_hr_employees",
                        "document_id": emp_dict["id"],
                        "title": f"{emp_dict['display_name']} ({emp_dict['employee_number']})",
                        "content": " ".join(
                            filter(
                                None,
                                [
                                    emp_dict.get("email"),
                                    emp_dict.get("phone"),
                                    emp_dict.get("department_name"),
                                    emp_dict.get("job_title"),
                                ],
                            )
                        ),
                        "url": "/admin/melodi_hr/#/employees",
                    },
                )
        except Exception:
            pass

    # ─── Stats ─────────────────────────────────────────────────────────────────

    async def get_stats(self) -> dict[str, Any]:
        return await self.repo.get_stats()

    # ─── Departments, Positions & Orgchart ─────────────────────────────────────

    async def list_departments(self, *, active_only: bool = False) -> list[dict[str, Any]]:
        depts = await self.repo.list_departments(active_only=active_only)
        return [d.to_dict() for d in depts]

    async def save_department(self, payload: dict[str, Any], *, department_id_override: str | None = None) -> dict[str, Any]:
        name = str(payload.get("name") or "").strip()
        if not name:
            raise HRValidationError("Le nom du département est requis.", details={"name": ["Champ requis"]})
        code = str(payload.get("code") or "").strip().upper() or f"DEP-{uuid.uuid4().hex[:6].upper()}"
        did = str(department_id_override or payload.get("id") or "").strip() or None

        async with self.module.app.db.get_session() as session:
            obj = await self.repo.get_department(did, session=session) if did else None
            if did and not obj and department_id_override:
                raise HRNotFoundError(f"Département introuvable : {did}")
            if obj is None:
                obj = HRDepartmentModel(id=did or str(uuid.uuid4()))
                session.add(obj)

            parent_id = str(payload.get("parent_department_id") or "").strip() or None
            if parent_id == obj.id:
                raise HRValidationError("Un département ne peut pas être son propre parent.")

            obj.code = code
            obj.name = name
            obj.description = str(payload.get("description") or "").strip() or None
            obj.parent_department_id = parent_id
            obj.manager_employee_id = str(payload.get("manager_employee_id") or "").strip() or None
            obj.branch_id = str(payload.get("branch_id") or "").strip() or None
            obj.is_active = bool(payload.get("is_active", True))
            await session.commit()
            await session.refresh(obj)
            return obj.to_dict()

    async def delete_department(self, department_id: str) -> dict[str, Any]:
        did = str(department_id or "").strip()
        if not did:
            raise HRValidationError("department_id requis.")
        async with self.module.app.db.get_session() as session:
            obj = await self.repo.get_department(did, session=session)
            if not obj:
                raise HRNotFoundError(f"Département introuvable : {did}")
            await self._run_before_delete("department.before_delete", obj, did, session)
            await session.execute(sqla_update(HREmployeeModel).where(HREmployeeModel.department_id == did).values(department_id=None))
            await session.delete(obj)
            await session.commit()
        await self._emit_event("department.deleted", {"id": did})
        return {"id": did, "deleted": True}

    async def list_positions(self, *, department_id: str | None = None, active_only: bool = False) -> list[dict[str, Any]]:
        rows = await self.repo.list_positions(department_id=department_id, active_only=active_only)
        depts, _, _ = await self.repo.get_lookup_maps()
        out = []
        for p in rows:
            d = p.to_dict()
            d["department_name"] = depts.get(p.department_id) if p.department_id else None
            out.append(d)
        return out

    async def save_position(self, payload: dict[str, Any], *, position_id_override: str | None = None) -> dict[str, Any]:
        title = str(payload.get("title") or "").strip()
        if not title:
            raise HRValidationError("L'intitulé du poste est requis.", details={"title": ["Champ requis"]})
        code = str(payload.get("code") or "").strip().upper() or f"POS-{uuid.uuid4().hex[:6].upper()}"
        pid = str(position_id_override or payload.get("id") or "").strip() or None

        async with self.module.app.db.get_session() as session:
            obj = await self.repo.get_position(pid, session=session) if pid else None
            if pid and not obj and position_id_override:
                raise HRNotFoundError(f"Poste introuvable : {pid}")
            if obj is None:
                obj = HRJobPositionModel(id=pid or str(uuid.uuid4()))
                session.add(obj)

            obj.code = code
            obj.title = title
            obj.description = str(payload.get("description") or "").strip() or None
            obj.department_id = str(payload.get("department_id") or "").strip() or None
            obj.min_salary = _to_dec(payload.get("min_salary")) if payload.get("min_salary") not in (None, "") else None
            obj.max_salary = _to_dec(payload.get("max_salary")) if payload.get("max_salary") not in (None, "") else None
            obj.currency_code = str(payload.get("currency_code") or HRConfig.DEFAULT_CURRENCY).strip().upper()[:10]
            obj.is_active = bool(payload.get("is_active", True))
            await session.commit()
            await session.refresh(obj)
            return obj.to_dict()

    async def delete_position(self, position_id: str) -> dict[str, Any]:
        pid = str(position_id or "").strip()
        if not pid:
            raise HRValidationError("position_id requis.")
        async with self.module.app.db.get_session() as session:
            obj = await self.repo.get_position(pid, session=session)
            if not obj:
                raise HRNotFoundError(f"Poste introuvable : {pid}")
            await self._run_before_delete("job_position.before_delete", obj, pid, session)
            await session.execute(sqla_update(HREmployeeModel).where(HREmployeeModel.job_position_id == pid).values(job_position_id=None))
            await session.delete(obj)
            await session.commit()
        await self._emit_event("job_position.deleted", {"id": pid})
        return {"id": pid, "deleted": True}

    async def get_orgchart(self) -> dict[str, Any]:
        depts = await self.repo.list_departments(active_only=True)
        emps, _ = await self.repo.list_employees(limit=HRConfig.MAX_LIMIT, offset=0)
        depts_map, pos_map, emps_map = await self.repo.get_lookup_maps()

        dept_nodes: dict[str, dict[str, Any]] = {}
        for d in depts:
            dept_nodes[d.id] = {
                **d.to_dict(),
                "manager_name": emps_map.get(d.manager_employee_id) if d.manager_employee_id else None,
                "employees": [],
                "children": [],
            }

        unassigned: list[dict[str, Any]] = []
        for e in emps:
            ed = e.to_dict(
                department_name=depts_map.get(e.department_id) if e.department_id else None,
                job_title=pos_map.get(e.job_position_id) if e.job_position_id else None,
                manager_name=emps_map.get(e.manager_id) if e.manager_id else None,
            )
            if e.department_id and e.department_id in dept_nodes:
                dept_nodes[e.department_id]["employees"].append(ed)
            else:
                unassigned.append(ed)

        roots: list[dict[str, Any]] = []
        for node in dept_nodes.values():
            pid = node.get("parent_department_id")
            if pid and pid in dept_nodes:
                dept_nodes[pid]["children"].append(node)
            else:
                roots.append(node)

        return {"departments": roots, "unassigned_employees": unassigned, "total_employees": len(emps)}

    # ─── Employees ─────────────────────────────────────────────────────────────

    async def list_employees(self, **kwargs: Any) -> dict[str, Any]:
        items, total = await self.repo.list_employees(**kwargs)
        depts, pos, emps = await self.repo.get_lookup_maps()
        return {
            "items": [
                e.to_dict(
                    department_name=depts.get(e.department_id) if e.department_id else None,
                    job_title=pos.get(e.job_position_id) if e.job_position_id else None,
                    manager_name=emps.get(e.manager_id) if e.manager_id else None,
                )
                for e in items
            ],
            "total": total,
        }

    async def get_employee(self, employee_id: str) -> dict[str, Any]:
        eid = str(employee_id or "").strip()
        if not eid:
            raise HRValidationError("employee_id requis.")
        obj = await self.repo.get_employee(eid)
        if not obj:
            raise HRNotFoundError(f"Employé introuvable : {eid}")
        depts, pos, emps = await self.repo.get_lookup_maps()
        return obj.to_dict(
            department_name=depts.get(obj.department_id) if obj.department_id else None,
            job_title=pos.get(obj.job_position_id) if obj.job_position_id else None,
            manager_name=emps.get(obj.manager_id) if obj.manager_id else None,
        )

    async def resolve_employees(self, employee_ids: list[str]) -> dict[str, dict[str, Any]]:
        res = await self.list_employees(ids=employee_ids, limit=HRConfig.MAX_LIMIT)
        return {e["id"]: e for e in res["items"]}

    async def _check_manager_cycle(self, session: Any, emp_id: str, manager_id: str | None) -> None:
        visited = {emp_id}
        cur = manager_id
        while cur:
            if cur in visited:
                raise HRValidationError("Cycle hiérarchique détecté sur le manager.")
            visited.add(cur)
            mgr = await self.repo.get_employee(cur, session=session)
            cur = mgr.manager_id if mgr else None

    async def save_employee(self, payload: dict[str, Any], *, employee_id_override: str | None = None) -> dict[str, Any]:
        first_name = str(payload.get("first_name") or "").strip()
        last_name = str(payload.get("last_name") or "").strip()
        if not first_name or not last_name:
            raise HRValidationError("Prénom et nom sont requis.", details={"first_name": ["Requis"], "last_name": ["Requis"]})

        status = str(payload.get("status") or "active").strip().lower()
        if status not in HRConfig.VALID_EMPLOYEE_STATUSES:
            raise HRValidationError(f"Statut employé invalide : {status}")

        emp_type = str(payload.get("employment_type") or "full_time").strip().lower()
        if emp_type not in HRConfig.VALID_EMPLOYMENT_TYPES:
            raise HRValidationError(f"Type d'emploi invalide : {emp_type}")

        eid = str(employee_id_override or payload.get("id") or "").strip() or None

        async with self.module.app.db.get_session() as session:
            is_new = False
            obj = await self.repo.get_employee(eid, session=session) if eid else None
            if eid and not obj and employee_id_override:
                raise HRNotFoundError(f"Employé introuvable : {eid}")
            if obj is None:
                is_new = True
                obj = HREmployeeModel(id=eid or str(uuid.uuid4()))
                obj.employee_number = str(payload.get("employee_number") or "").strip().upper() or await self.repo.next_employee_number(session)
            elif payload.get("employee_number"):
                obj.employee_number = str(payload["employee_number"]).strip().upper()

            manager_id = str(payload.get("manager_id") or "").strip() or None
            if manager_id:
                await self._check_manager_cycle(session, obj.id, manager_id)

            obj.first_name = first_name
            obj.last_name = last_name
            obj.display_name = str(payload.get("display_name") or f"{first_name} {last_name}").strip()
            obj.email = str(payload.get("email") or "").strip() or None
            obj.phone = str(payload.get("phone") or "").strip() or None
            obj.birth_date = _parse_date(payload.get("birth_date"))
            obj.gender = str(payload.get("gender") or "").strip() or None
            obj.hire_date = _parse_date(payload.get("hire_date")) or obj.hire_date or date.today()
            obj.termination_date = _parse_date(payload.get("termination_date"))
            obj.status = status
            obj.employment_type = emp_type
            obj.department_id = str(payload.get("department_id") or "").strip() or None
            obj.job_position_id = str(payload.get("job_position_id") or "").strip() or None
            obj.manager_id = manager_id
            obj.user_id = str(payload.get("user_id") or "").strip() or None
            obj.contact_id = str(payload.get("contact_id") or "").strip() or None
            obj.branch_id = str(payload.get("branch_id") or "").strip() or None
            obj.avatar_media_id = str(payload.get("avatar_media_id") or "").strip() or None
            obj.work_location = str(payload.get("work_location") or "").strip() or None
            obj.emergency_contact_name = str(payload.get("emergency_contact_name") or "").strip() or None
            obj.emergency_contact_phone = str(payload.get("emergency_contact_phone") or "").strip() or None
            obj.notes = str(payload.get("notes") or "").strip() or None
            if isinstance(payload.get("metadata"), dict):
                obj.metadata_json = json.dumps(payload["metadata"], ensure_ascii=False)

            if is_new:
                session.add(obj)
            await session.commit()
            await session.refresh(obj)

        data = await self.get_employee(obj.id)
        await self._sync_employee_search(data)
        await self._emit_event("employee.created" if is_new else "employee.updated", data)
        return data

    async def delete_employee(self, employee_id: str) -> dict[str, Any]:
        eid = str(employee_id or "").strip()
        if not eid:
            raise HRValidationError("employee_id requis.")
        async with self.module.app.db.get_session() as session:
            obj = await self.repo.get_employee(eid, session=session)
            if not obj:
                raise HRNotFoundError(f"Employé introuvable : {eid}")
            await self._run_before_delete("employee.before_delete", obj, eid, session)
            await session.delete(obj)
            await session.commit()
        await self._sync_employee_search({"id": eid}, remove=True)
        await self._emit_event("employee.deleted", {"id": eid})
        return {"id": eid, "deleted": True}

    # ─── Contracts ─────────────────────────────────────────────────────────────

    async def list_contracts(self, **kwargs: Any) -> dict[str, Any]:
        rows, total = await self.repo.list_contracts(**kwargs)
        return {"items": [c.to_dict(employee_name=ename) for c, ename in rows], "total": total}

    async def save_contract(self, payload: dict[str, Any], *, contract_id_override: str | None = None) -> dict[str, Any]:
        employee_id = str(payload.get("employee_id") or "").strip()
        if not employee_id:
            raise HRValidationError("employee_id est requis.", details={"employee_id": ["Requis"]})

        ctype = str(payload.get("contract_type") or "cdi").strip().lower()
        if ctype not in HRConfig.VALID_CONTRACT_TYPES:
            raise HRValidationError(f"Type de contrat invalide : {ctype}")

        status = str(payload.get("status") or "active").strip().lower()
        if status not in HRConfig.VALID_CONTRACT_STATUSES:
            raise HRValidationError(f"Statut contrat invalide : {status}")

        pay_freq = str(payload.get("pay_frequency") or "monthly").strip().lower()
        if pay_freq not in HRConfig.VALID_PAY_FREQUENCIES:
            raise HRValidationError(f"Fréquence de paie invalide : {pay_freq}")

        start_d = _parse_date(payload.get("start_date")) or date.today()
        end_d = _parse_date(payload.get("end_date"))
        if end_d and end_d < start_d:
            raise HRValidationError("La date de fin de contrat ne peut pas précéder la date de début.")

        cid = str(contract_id_override or payload.get("id") or "").strip() or None

        async with self.module.app.db.get_session() as session:
            emp = await self.repo.get_employee(employee_id, session=session)
            if not emp:
                raise HRNotFoundError(f"Employé introuvable : {employee_id}")

            is_new = False
            obj = await self.repo.get_contract(cid, session=session) if cid else None
            if cid and not obj and contract_id_override:
                raise HRNotFoundError(f"Contrat introuvable : {cid}")
            if obj is None:
                is_new = True
                obj = HRContractModel(
                    id=cid or str(uuid.uuid4()),
                    reference=str(payload.get("reference") or "").strip().upper() or f"CTR-{uuid.uuid4().hex[:8].upper()}",
                )
            elif payload.get("reference"):
                obj.reference = str(payload["reference"]).strip().upper()

            if status == "active" and payload.get("close_previous_active", True):
                await session.execute(
                    sqla_update(HRContractModel)
                    .where(
                        HRContractModel.employee_id == employee_id,
                        HRContractModel.status == "active",
                        HRContractModel.id != obj.id,
                    )
                    .values(status="expired")
                )

            obj.employee_id = employee_id
            obj.contract_type = ctype
            obj.status = status
            obj.start_date = start_d
            obj.end_date = end_d
            obj.probation_end_date = _parse_date(payload.get("probation_end_date"))
            obj.base_salary = _to_dec(payload.get("base_salary"), "0.00")
            obj.currency_code = str(payload.get("currency_code") or HRConfig.DEFAULT_CURRENCY).strip().upper()[:10]
            obj.pay_frequency = pay_freq
            obj.weekly_hours = _to_dec(payload.get("weekly_hours"), "40.00")
            obj.department_id = str(payload.get("department_id") or emp.department_id or "").strip() or None
            obj.job_position_id = str(payload.get("job_position_id") or emp.job_position_id or "").strip() or None
            obj.document_media_id = str(payload.get("document_media_id") or "").strip() or None
            obj.notes = str(payload.get("notes") or "").strip() or None

            if is_new:
                session.add(obj)
            await session.commit()
            await session.refresh(obj)
            data = obj.to_dict(employee_name=emp.display_name)

        if status == "active":
            await self._emit_event("contract.activated", data)
        return data

    async def delete_contract(self, contract_id: str) -> dict[str, Any]:
        cid = str(contract_id or "").strip()
        if not cid:
            raise HRValidationError("contract_id requis.")
        async with self.module.app.db.get_session() as session:
            obj = await self.repo.get_contract(cid, session=session)
            if not obj:
                raise HRNotFoundError(f"Contrat introuvable : {cid}")
            await self._run_before_delete("contract.before_delete", obj, cid, session)
            await session.delete(obj)
            await session.commit()
        await self._emit_event("contract.deleted", {"id": cid})
        return {"id": cid, "deleted": True}

    # ─── Leaves & Absences ─────────────────────────────────────────────────────

    async def list_leave_types(self, *, active_only: bool = False) -> list[dict[str, Any]]:
        return [t.to_dict() for t in await self.repo.list_leave_types(active_only=active_only)]

    async def seed_leave_types(self) -> dict[str, int]:
        created = 0
        async with self.module.app.db.get_session() as session:
            for item in HRConfig.DEFAULT_LEAVE_TYPES:
                existing = (
                    await session.execute(select(HRLeaveTypeModel).where(HRLeaveTypeModel.code == item["code"]))
                ).scalar_one_or_none()
                if not existing:
                    session.add(
                        HRLeaveTypeModel(
                            id=str(uuid.uuid4()),
                            code=item["code"],
                            name=item["name"],
                            default_days_per_year=_to_dec(item["default_days_per_year"]),
                            is_paid=item["is_paid"],
                            color=item["color"],
                            is_active=True,
                        )
                    )
                    created += 1
            await session.commit()
        return {"created": created}

    async def save_leave_type(self, payload: dict[str, Any], *, type_id_override: str | None = None) -> dict[str, Any]:
        name = str(payload.get("name") or "").strip()
        if not name:
            raise HRValidationError("Le nom du type de congé est requis.")
        code = str(payload.get("code") or "").strip().upper() or f"LV-{uuid.uuid4().hex[:5].upper()}"
        tid = str(type_id_override or payload.get("id") or "").strip() or None

        async with self.module.app.db.get_session() as session:
            obj = await self.repo.get_leave_type(tid, session=session) if tid else None
            if obj is None:
                obj = HRLeaveTypeModel(id=tid or str(uuid.uuid4()))
                session.add(obj)
            obj.code = code
            obj.name = name
            obj.description = str(payload.get("description") or "").strip() or None
            obj.default_days_per_year = _to_dec(payload.get("default_days_per_year"), "0.00")
            obj.is_paid = bool(payload.get("is_paid", True))
            obj.requires_approval = bool(payload.get("requires_approval", True))
            obj.color = str(payload.get("color") or "#4f46e5").strip()
            obj.is_active = bool(payload.get("is_active", True))
            await session.commit()
            await session.refresh(obj)
            return obj.to_dict()

    async def list_leave_allocations(self, *, employee_id: str | None = None, year: int | None = None) -> list[dict[str, Any]]:
        rows = await self.repo.list_leave_allocations(employee_id=employee_id, year=year)
        return [a.to_dict(employee_name=en, leave_type_name=tn) for a, en, tn in rows]

    async def upsert_leave_allocation(self, payload: dict[str, Any]) -> dict[str, Any]:
        employee_id = str(payload.get("employee_id") or "").strip()
        leave_type_id = str(payload.get("leave_type_id") or "").strip()
        year = int(payload.get("year") or date.today().year)
        allocated = _to_dec(payload.get("allocated_days"), "0.00")
        if not employee_id or not leave_type_id:
            raise HRValidationError("employee_id et leave_type_id sont requis.")
        if allocated < 0:
            raise HRValidationError("Le nombre de jours alloués ne peut pas être négatif.")

        async with self.module.app.db.get_session() as session:
            existing = (
                await session.execute(
                    select(HRLeaveAllocationModel).where(
                        HRLeaveAllocationModel.employee_id == employee_id,
                        HRLeaveAllocationModel.leave_type_id == leave_type_id,
                        HRLeaveAllocationModel.year == year,
                    )
                )
            ).scalar_one_or_none()
            if existing is None:
                existing = HRLeaveAllocationModel(
                    id=str(uuid.uuid4()),
                    employee_id=employee_id,
                    leave_type_id=leave_type_id,
                    year=year,
                    allocated_days=allocated,
                    used_days=Decimal("0.00"),
                    remaining_days=allocated,
                )
                session.add(existing)
            else:
                existing.allocated_days = allocated
                existing.remaining_days = max(Decimal("0.00"), allocated - existing.used_days)
            await session.commit()
            await session.refresh(existing)
            return existing.to_dict()

    async def list_leave_requests(self, **kwargs: Any) -> dict[str, Any]:
        rows, total = await self.repo.list_leave_requests(**kwargs)
        return {"items": [r.to_dict(employee_name=en, leave_type_name=tn) for r, en, tn in rows], "total": total}

    async def create_leave_request(self, payload: dict[str, Any]) -> dict[str, Any]:
        employee_id = str(payload.get("employee_id") or "").strip()
        leave_type_id = str(payload.get("leave_type_id") or "").strip()
        start_d = _parse_date(payload.get("start_date"))
        end_d = _parse_date(payload.get("end_date"))
        if not employee_id or not leave_type_id or not start_d or not end_d:
            raise HRValidationError("employee_id, leave_type_id, start_date et end_date sont requis.")
        if end_d < start_d:
            raise HRValidationError("La date de fin doit être postérieure ou égale à la date de début.")

        days = _to_dec(payload.get("days_count")) if payload.get("days_count") not in (None, "") else _business_days(start_d, end_d)
        if days <= 0:
            raise HRValidationError("Le nombre de jours doit être supérieur à 0.")

        async with self.module.app.db.get_session() as session:
            emp = await self.repo.get_employee(employee_id, session=session)
            if not emp:
                raise HRNotFoundError(f"Employé introuvable : {employee_id}")
            ltype = await self.repo.get_leave_type(leave_type_id, session=session)
            if not ltype:
                raise HRNotFoundError(f"Type de congé introuvable : {leave_type_id}")

            # Vérifier chevauchement avec congés pending/approved
            overlap = (
                await session.execute(
                    select(HRLeaveRequestModel.id).where(
                        HRLeaveRequestModel.employee_id == employee_id,
                        HRLeaveRequestModel.status.in_(("pending", "approved")),
                        HRLeaveRequestModel.start_date <= end_d,
                        HRLeaveRequestModel.end_date >= start_d,
                    )
                )
            ).scalar_one_or_none()
            if overlap:
                raise HRValidationError("Une demande de congé existe déjà sur cette période.")

            # Vérifier le solde si une allocation existe pour cette année
            alloc = (
                await session.execute(
                    select(HRLeaveAllocationModel).where(
                        HRLeaveAllocationModel.employee_id == employee_id,
                        HRLeaveAllocationModel.leave_type_id == leave_type_id,
                        HRLeaveAllocationModel.year == start_d.year,
                    )
                )
            ).scalar_one_or_none()
            if alloc and alloc.remaining_days < days:
                raise HRValidationError(
                    f"Solde insuffisant ({float(alloc.remaining_days)} j restants pour {float(days)} j demandés)."
                )

            req = HRLeaveRequestModel(
                id=str(uuid.uuid4()),
                employee_id=employee_id,
                leave_type_id=leave_type_id,
                start_date=start_d,
                end_date=end_d,
                days_count=days,
                status="pending",
                reason=str(payload.get("reason") or "").strip() or None,
                approver_employee_id=emp.manager_id,
            )
            session.add(req)
            await session.commit()
            await session.refresh(req)
            data = req.to_dict(employee_name=emp.display_name, leave_type_name=ltype.name)

            manager_user_id = None
            if emp.manager_id:
                mgr = await self.repo.get_employee(emp.manager_id, session=session)
                manager_user_id = mgr.user_id if mgr else None

        await self._emit_event("leave.requested", data)
        await self._notify_user(
            manager_user_id,
            f"Demande de congé — {emp.display_name}",
            f"{ltype.name} du {start_d.isoformat()} au {end_d.isoformat()} ({float(days)} j).",
            "/admin/melodi_hr/#/leaves",
        )
        return data

    async def decide_leave_request(
        self,
        request_id: str,
        decision: str,
        *,
        approver_user_id: str | None = None,
        note: str | None = None,
    ) -> dict[str, Any]:
        rid = str(request_id or "").strip()
        dec = str(decision or "").strip().lower()
        if not rid or dec not in ("approved", "rejected", "cancelled"):
            raise HRValidationError("request_id et decision ('approved'|'rejected'|'cancelled') requis.")

        async with self.module.app.db.get_session() as session:
            req = await self.repo.get_leave_request(rid, session=session)
            if not req:
                raise HRNotFoundError(f"Demande de congé introuvable : {rid}")

            prev_status = req.status
            if prev_status == dec:
                return req.to_dict()

            alloc = (
                await session.execute(
                    select(HRLeaveAllocationModel).where(
                        HRLeaveAllocationModel.employee_id == req.employee_id,
                        HRLeaveAllocationModel.leave_type_id == req.leave_type_id,
                        HRLeaveAllocationModel.year == req.start_date.year,
                    )
                )
            ).scalar_one_or_none()

            if dec == "approved":
                if prev_status != "pending":
                    raise HRValidationError("Seule une demande en attente peut être approuvée.")
                if alloc:
                    if alloc.remaining_days < req.days_count:
                        raise HRValidationError("Solde de congés insuffisant pour approuver cette demande.")
                    alloc.used_days = (alloc.used_days + req.days_count).quantize(Decimal("0.01"))
                    alloc.remaining_days = max(Decimal("0.00"), alloc.allocated_days - alloc.used_days).quantize(Decimal("0.01"))
            elif dec == "cancelled" and prev_status == "approved" and alloc:
                alloc.used_days = max(Decimal("0.00"), alloc.used_days - req.days_count).quantize(Decimal("0.01"))
                alloc.remaining_days = max(Decimal("0.00"), alloc.allocated_days - alloc.used_days).quantize(Decimal("0.01"))

            req.status = dec
            req.approver_user_id = approver_user_id or req.approver_user_id
            req.decision_note = str(note or "").strip() or req.decision_note
            req.decided_at = _utcnow()
            await session.commit()
            await session.refresh(req)

            emp = await self.repo.get_employee(req.employee_id, session=session)
            ltype = await self.repo.get_leave_type(req.leave_type_id, session=session)
            data = req.to_dict(employee_name=emp.display_name if emp else None, leave_type_name=ltype.name if ltype else None)
            emp_user_id = emp.user_id if emp else None

        await self._emit_event(f"leave.{dec}", data)
        await self._notify_user(
            emp_user_id,
            f"Décision congé : {dec}",
            f"Votre demande du {req.start_date.isoformat()} au {req.end_date.isoformat()} est désormais : {dec}.",
            "/admin/melodi_hr/#/leaves",
        )
        return data

    # ─── Attendance ────────────────────────────────────────────────────────────

    async def list_attendances(self, **kwargs: Any) -> dict[str, Any]:
        rows, total = await self.repo.list_attendances(**kwargs)
        return {"items": [a.to_dict(employee_name=en) for a, en in rows], "total": total}

    async def check_in(self, payload: dict[str, Any]) -> dict[str, Any]:
        employee_id = str(payload.get("employee_id") or "").strip()
        if not employee_id:
            raise HRValidationError("employee_id est requis.")
        now = _parse_dt(payload.get("check_in")) or _utcnow()
        wdate = _parse_date(payload.get("work_date")) or now.date()
        status = str(payload.get("status") or "present").strip().lower()
        if status not in HRConfig.VALID_ATTENDANCE_STATUSES:
            status = "present"

        async with self.module.app.db.get_session() as session:
            emp = await self.repo.get_employee(employee_id, session=session)
            if not emp:
                raise HRNotFoundError(f"Employé introuvable : {employee_id}")
            open_att = (
                await session.execute(
                    select(HRAttendanceModel).where(
                        HRAttendanceModel.employee_id == employee_id,
                        HRAttendanceModel.work_date == wdate,
                        HRAttendanceModel.check_out.is_(None),
                    )
                )
            ).scalar_one_or_none()
            if open_att:
                raise HRValidationError("Cet employé a déjà un pointage d'entrée ouvert aujourd'hui.")

            att = HRAttendanceModel(
                id=str(uuid.uuid4()),
                employee_id=employee_id,
                work_date=wdate,
                check_in=now,
                status=status,
                notes=str(payload.get("notes") or "").strip() or None,
            )
            session.add(att)
            await session.commit()
            await session.refresh(att)
            data = att.to_dict(employee_name=emp.display_name)

        await self._emit_event("attendance.checked_in", data)
        return data

    async def check_out(self, payload: dict[str, Any]) -> dict[str, Any]:
        employee_id = str(payload.get("employee_id") or "").strip()
        attendance_id = str(payload.get("attendance_id") or payload.get("id") or "").strip()
        now = _parse_dt(payload.get("check_out")) or _utcnow()

        async with self.module.app.db.get_session() as session:
            att = await self.repo.get_attendance(attendance_id, session=session) if attendance_id else None
            if not att and employee_id:
                att = (
                    await session.execute(
                        select(HRAttendanceModel)
                        .where(HRAttendanceModel.employee_id == employee_id, HRAttendanceModel.check_out.is_(None))
                        .order_by(HRAttendanceModel.check_in.desc())
                    )
                ).scalars().first()
            if not att:
                raise HRNotFoundError("Aucun pointage d'entrée ouvert trouvé.")

            if att.check_in and now < att.check_in:
                raise HRValidationError("L'heure de sortie ne peut pas précéder l'heure d'entrée.")

            att.check_out = now
            if att.check_in:
                hours = max(0.0, (now - att.check_in).total_seconds() / 3600.0)
                att.worked_hours = Decimal(f"{hours:.2f}")
                overtime = max(0.0, hours - HRConfig.STANDARD_DAILY_HOURS)
                att.overtime_hours = Decimal(f"{overtime:.2f}")
            if payload.get("notes"):
                att.notes = str(payload["notes"]).strip()

            await session.commit()
            await session.refresh(att)
            emp = await self.repo.get_employee(att.employee_id, session=session)
            data = att.to_dict(employee_name=emp.display_name if emp else None)

        await self._emit_event("attendance.checked_out", data)
        return data

    async def save_attendance(self, payload: dict[str, Any], *, attendance_id_override: str | None = None) -> dict[str, Any]:
        employee_id = str(payload.get("employee_id") or "").strip()
        if not employee_id:
            raise HRValidationError("employee_id est requis.")
        aid = str(attendance_id_override or payload.get("id") or "").strip() or None
        wdate = _parse_date(payload.get("work_date")) or date.today()
        cin = _parse_dt(payload.get("check_in"))
        cout = _parse_dt(payload.get("check_out"))
        status = str(payload.get("status") or "present").strip().lower()
        if status not in HRConfig.VALID_ATTENDANCE_STATUSES:
            raise HRValidationError(f"Statut présence invalide : {status}")

        async with self.module.app.db.get_session() as session:
            emp = await self.repo.get_employee(employee_id, session=session)
            if not emp:
                raise HRNotFoundError(f"Employé introuvable : {employee_id}")
            obj = await self.repo.get_attendance(aid, session=session) if aid else None
            if obj is None:
                obj = HRAttendanceModel(id=aid or str(uuid.uuid4()))
                session.add(obj)
            obj.employee_id = employee_id
            obj.work_date = wdate
            obj.check_in = cin
            obj.check_out = cout
            if payload.get("worked_hours") not in (None, ""):
                obj.worked_hours = _to_dec(payload.get("worked_hours"))
            elif cin and cout and cout >= cin:
                hrs = (cout - cin).total_seconds() / 3600.0
                obj.worked_hours = Decimal(f"{hrs:.2f}")
                obj.overtime_hours = Decimal(f"{max(0.0, hrs - HRConfig.STANDARD_DAILY_HOURS):.2f}")
            obj.status = status
            obj.notes = str(payload.get("notes") or "").strip() or None
            await session.commit()
            await session.refresh(obj)
            return obj.to_dict(employee_name=emp.display_name)

    async def delete_attendance(self, attendance_id: str) -> dict[str, Any]:
        aid = str(attendance_id or "").strip()
        async with self.module.app.db.get_session() as session:
            obj = await self.repo.get_attendance(aid, session=session)
            if not obj:
                raise HRNotFoundError(f"Pointage introuvable : {aid}")
            await session.delete(obj)
            await session.commit()
        return {"id": aid, "deleted": True}

    # ─── Payroll ───────────────────────────────────────────────────────────────

    async def list_payroll_runs(self, *, status: str | None = None) -> list[dict[str, Any]]:
        return [r.to_dict() for r in await self.repo.list_payroll_runs(status=status)]

    async def create_payroll_run(self, payload: dict[str, Any], *, current_user_id: str | None = None) -> dict[str, Any]:
        name = str(payload.get("name") or "").strip()
        p_start = _parse_date(payload.get("period_start"))
        p_end = _parse_date(payload.get("period_end"))
        if not name or not p_start or not p_end:
            raise HRValidationError("name, period_start et period_end sont requis.")
        if p_end < p_start:
            raise HRValidationError("period_end doit être postérieur à period_start.")
        code = str(payload.get("code") or "").strip().upper() or f"PAY-{p_start.strftime('%Y%m')}-{uuid.uuid4().hex[:4].upper()}"

        async with self.module.app.db.get_session() as session:
            run = HRPayrollRunModel(
                id=str(uuid.uuid4()),
                code=code,
                name=name,
                period_start=p_start,
                period_end=p_end,
                status="draft",
                currency_code=str(payload.get("currency_code") or HRConfig.DEFAULT_CURRENCY).strip().upper()[:10],
                notes=str(payload.get("notes") or "").strip() or None,
                created_by=current_user_id,
            )
            session.add(run)
            await session.commit()
            await session.refresh(run)
            return run.to_dict()

    async def _recompute_run_totals(self, session: Any, run: HRPayrollRunModel) -> None:
        slips = (
            await session.execute(
                select(HRPayslipModel).where(HRPayslipModel.payroll_run_id == run.id, HRPayslipModel.status != "cancelled")
            )
        ).scalars().all()
        run.payslip_count = len(slips)
        run.total_gross = sum((s.gross_salary for s in slips), Decimal("0.00")).quantize(Decimal("0.01"))
        run.total_deductions = sum((s.total_deductions for s in slips), Decimal("0.00")).quantize(Decimal("0.01"))
        run.total_net = sum((s.net_salary for s in slips), Decimal("0.00")).quantize(Decimal("0.01"))

    async def generate_payroll_run(self, run_id: str, *, extra_lines: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        rid = str(run_id or "").strip()
        if not rid:
            raise HRValidationError("run_id requis.")

        created_slips: list[dict[str, Any]] = []
        async with self.module.app.db.get_session() as session:
            run = await self.repo.get_payroll_run(rid, session=session)
            if not run:
                raise HRNotFoundError(f"Cycle de paie introuvable : {rid}")

            # Récupérer tous les contrats actifs d'employés actifs/en période d'essai
            rows = (
                await session.execute(
                    select(HRContractModel, HREmployeeModel)
                    .join(HREmployeeModel, HREmployeeModel.id == HRContractModel.employee_id)
                    .where(HRContractModel.status == "active", HREmployeeModel.status.in_(("active", "probation", "on_leave")))
                )
            ).all()

            for contract, emp in rows:
                exists = (
                    await session.execute(
                        select(HRPayslipModel.id).where(
                            HRPayslipModel.payroll_run_id == run.id,
                            HRPayslipModel.employee_id == emp.id,
                        )
                    )
                ).scalar_one_or_none()
                if exists:
                    continue

                worked_days_cnt = int(
                    (
                        await session.execute(
                            select(func.count(HRAttendanceModel.id)).where(
                                HRAttendanceModel.employee_id == emp.id,
                                HRAttendanceModel.work_date >= run.period_start,
                                HRAttendanceModel.work_date <= run.period_end,
                                HRAttendanceModel.status != "absent",
                            )
                        )
                    ).scalar()
                    or 0
                )
                leave_days_sum = (
                    await session.execute(
                        select(func.coalesce(func.sum(HRLeaveRequestModel.days_count), 0)).where(
                            HRLeaveRequestModel.employee_id == emp.id,
                            HRLeaveRequestModel.status == "approved",
                            HRLeaveRequestModel.start_date <= run.period_end,
                            HRLeaveRequestModel.end_date >= run.period_start,
                        )
                    )
                ).scalar() or 0

                lines: list[dict[str, Any]] = [
                    {"code": "BASE", "label": "Salaire de base", "type": "earning", "amount": float(contract.base_salary)}
                ]
                allowances = Decimal("0.00")
                deductions = Decimal("0.00")
                for ln in (extra_lines or []):
                    amt = _to_dec(ln.get("amount"), "0.00")
                    ltype = str(ln.get("type") or "earning").lower()
                    lines.append(
                        {
                            "code": str(ln.get("code") or "LINE").upper(),
                            "label": str(ln.get("label") or "Ligne"),
                            "type": ltype,
                            "amount": float(amt),
                        }
                    )
                    if ltype == "deduction":
                        deductions += amt
                    else:
                        allowances += amt

                gross = (contract.base_salary + allowances).quantize(Decimal("0.01"))
                net = max(Decimal("0.00"), gross - deductions).quantize(Decimal("0.01"))

                slip = HRPayslipModel(
                    id=str(uuid.uuid4()),
                    reference=f"SLIP-{run.code}-{emp.employee_number}",
                    payroll_run_id=run.id,
                    employee_id=emp.id,
                    contract_id=contract.id,
                    period_start=run.period_start,
                    period_end=run.period_end,
                    status="draft",
                    currency_code=contract.currency_code or run.currency_code or HRConfig.DEFAULT_CURRENCY,
                    base_salary=contract.base_salary,
                    total_allowances=allowances,
                    total_deductions=deductions,
                    gross_salary=gross,
                    net_salary=net,
                    worked_days=Decimal(str(worked_days_cnt)).quantize(Decimal("0.01")),
                    leave_days=_to_dec(leave_days_sum),
                    lines_json=json.dumps(lines, ensure_ascii=False),
                )
                session.add(slip)
                created_slips.append(slip.to_dict(employee_name=emp.display_name, employee_number=emp.employee_number))

            await session.flush()
            await self._recompute_run_totals(session, run)
            await session.commit()
            await session.refresh(run)
            run_data = run.to_dict()

        await self._emit_event("payroll.generated", {"run": run_data, "generated_count": len(created_slips)})
        return {"run": run_data, "generated_count": len(created_slips), "payslips": created_slips}

    async def set_payroll_run_status(self, run_id: str, status: str) -> dict[str, Any]:
        rid = str(run_id or "").strip()
        st = str(status or "").strip().lower()
        if st not in HRConfig.VALID_PAYROLL_RUN_STATUSES:
            raise HRValidationError(f"Statut cycle de paie invalide : {st}")
        async with self.module.app.db.get_session() as session:
            run = await self.repo.get_payroll_run(rid, session=session)
            if not run:
                raise HRNotFoundError(f"Cycle de paie introuvable : {rid}")
            run.status = st
            if st == "paid":
                now = _utcnow()
                await session.execute(
                    sqla_update(HRPayslipModel)
                    .where(HRPayslipModel.payroll_run_id == rid, HRPayslipModel.status != "cancelled")
                    .values(status="paid", paid_at=now)
                )
            elif st == "confirmed":
                await session.execute(
                    sqla_update(HRPayslipModel)
                    .where(HRPayslipModel.payroll_run_id == rid, HRPayslipModel.status == "draft")
                    .values(status="validated")
                )
            await session.commit()
            await session.refresh(run)
            return run.to_dict()

    async def delete_payroll_run(self, run_id: str) -> dict[str, Any]:
        rid = str(run_id or "").strip()
        async with self.module.app.db.get_session() as session:
            run = await self.repo.get_payroll_run(rid, session=session)
            if not run:
                raise HRNotFoundError(f"Cycle de paie introuvable : {rid}")
            await session.delete(run)
            await session.commit()
        return {"id": rid, "deleted": True}

    async def list_payslips(self, **kwargs: Any) -> dict[str, Any]:
        rows, total = await self.repo.list_payslips(**kwargs)
        return {"items": [s.to_dict(employee_name=en, employee_number=eno) for s, en, eno in rows], "total": total}

    async def set_payslip_status(self, payslip_id: str, status: str) -> dict[str, Any]:
        sid = str(payslip_id or "").strip()
        st = str(status or "").strip().lower()
        if st not in HRConfig.VALID_PAYSLIP_STATUSES:
            raise HRValidationError(f"Statut bulletin invalide : {st}")

        async with self.module.app.db.get_session() as session:
            slip = await self.repo.get_payslip(sid, session=session)
            if not slip:
                raise HRNotFoundError(f"Bulletin introuvable : {sid}")
            slip.status = st
            if st == "paid" and not slip.paid_at:
                slip.paid_at = _utcnow()
            await session.commit()
            await session.refresh(slip)
            emp = await self.repo.get_employee(slip.employee_id, session=session)
            data = slip.to_dict(employee_name=emp.display_name if emp else None, employee_number=emp.employee_number if emp else None)
            emp_user_id = emp.user_id if emp else None

        if st == "paid":
            await self._emit_event("payslip.paid", data)
            await self._notify_user(
                emp_user_id,
                f"Bulletin de paie disponible ({slip.reference})",
                f"Votre bulletin de paie net de {data['net_salary']} {data['currency_code']} a été payé.",
                "/admin/melodi_hr/#/payroll",
            )
        return data

    async def delete_payslip(self, payslip_id: str) -> dict[str, Any]:
        sid = str(payslip_id or "").strip()
        async with self.module.app.db.get_session() as session:
            slip = await self.repo.get_payslip(sid, session=session)
            if not slip:
                raise HRNotFoundError(f"Bulletin introuvable : {sid}")
            await self._run_before_delete("payslip.before_delete", slip, sid, session)
            run_id = slip.payroll_run_id
            await session.delete(slip)
            await session.flush()
            if run_id:
                run = await self.repo.get_payroll_run(run_id, session=session)
                if run:
                    await self._recompute_run_totals(session, run)
            await session.commit()
        await self._emit_event("payslip.deleted", {"id": sid})
        return {"id": sid, "deleted": True}
