from __future__ import annotations

from datetime import date
from typing import Any

from core.routing import Request, Response
from core.routing.decorator import require_permission
from modules.melodi_hr.config import HRConfig
from modules.melodi_hr.services import HRError, HRService


class HRAPIController:
    """Contrôleur API REST JSON autonome pour `melodi_hr`."""

    @staticmethod
    def _get_service(request: Request) -> HRService:
        module = getattr(request, "module", None) or request.app.module_manager.modules.get("melodi_hr")
        if module and getattr(module, "hr_service", None):
            return module.hr_service
        return HRService(module)

    @staticmethod
    async def _read_json(request: Request) -> dict[str, Any]:
        if hasattr(request, "get_json"):
            data = request.get_json()
            if hasattr(data, "__await__"):
                data = await data
            return data if isinstance(data, dict) else {}
        data = getattr(request, "json", None)
        return data if isinstance(data, dict) else {}

    @staticmethod
    def _query(request: Request) -> dict[str, Any]:
        return getattr(request, "args", None) or getattr(request, "query", None) or {}

    @staticmethod
    def _parse_pagination(q: dict[str, Any]) -> tuple[int, int]:
        try:
            limit = int(q.get("limit", HRConfig.DEFAULT_LIMIT))
        except (TypeError, ValueError):
            limit = HRConfig.DEFAULT_LIMIT
        try:
            offset = int(q.get("offset", 0))
        except (TypeError, ValueError):
            offset = 0
        return limit, offset

    @staticmethod
    def _current_user_id(request: Request) -> str | None:
        user = getattr(request, "user", None)
        if not user:
            return None
        uid = getattr(user, "id", None) or (user.get("id") if isinstance(user, dict) else None)
        return str(uid) if uid else None

    @staticmethod
    def _error(response: Response, exc: Exception):
        if isinstance(exc, HRError):
            return response.render_json(
                {"success": False, "error": {"code": exc.code, "message": exc.message, "details": exc.details}},
                status_code=exc.status_code,
            )
        return response.render_json(
            {"success": False, "error": {"code": "INTERNAL_ERROR", "message": str(exc)}},
            status_code=500,
        )

    # ─── Stats & Orgchart ──────────────────────────────────────────────────────

    @staticmethod
    @require_permission("melodi_hr.hr:read")
    async def stats(request: Request, response: Response):
        try:
            return response.render_json({"success": True, "data": await HRAPIController._get_service(request).get_stats()})
        except Exception as exc:
            return HRAPIController._error(response, exc)

    @staticmethod
    @require_permission("melodi_hr.hr:read")
    async def orgchart(request: Request, response: Response):
        try:
            return response.render_json({"success": True, "data": await HRAPIController._get_service(request).get_orgchart()})
        except Exception as exc:
            return HRAPIController._error(response, exc)

    # ─── Departments ───────────────────────────────────────────────────────────

    @staticmethod
    @require_permission("melodi_hr.hr:read")
    async def list_departments(request: Request, response: Response):
        try:
            data = await HRAPIController._get_service(request).list_departments()
            return response.render_json({"success": True, "data": data})
        except Exception as exc:
            return HRAPIController._error(response, exc)

    @staticmethod
    @require_permission("melodi_hr.hr:write")
    async def save_department(request: Request, response: Response):
        try:
            body = await HRAPIController._read_json(request)
            override = request.params.get("department_id")
            data = await HRAPIController._get_service(request).save_department(body, department_id_override=override)
            return response.render_json({"success": True, "data": data}, status_code=200 if override else 201)
        except Exception as exc:
            return HRAPIController._error(response, exc)

    @staticmethod
    @require_permission("melodi_hr.hr:write")
    async def delete_department(request: Request, response: Response):
        try:
            did = request.params.get("department_id") or HRAPIController._query(request).get("id")
            data = await HRAPIController._get_service(request).delete_department(str(did or ""))
            return response.render_json({"success": True, "data": data})
        except Exception as exc:
            return HRAPIController._error(response, exc)

    # ─── Positions ─────────────────────────────────────────────────────────────

    @staticmethod
    @require_permission("melodi_hr.hr:read")
    async def list_positions(request: Request, response: Response):
        try:
            q = HRAPIController._query(request)
            data = await HRAPIController._get_service(request).list_positions(department_id=q.get("department_id") or None)
            return response.render_json({"success": True, "data": data})
        except Exception as exc:
            return HRAPIController._error(response, exc)

    @staticmethod
    @require_permission("melodi_hr.hr:write")
    async def save_position(request: Request, response: Response):
        try:
            body = await HRAPIController._read_json(request)
            override = request.params.get("position_id")
            data = await HRAPIController._get_service(request).save_position(body, position_id_override=override)
            return response.render_json({"success": True, "data": data}, status_code=200 if override else 201)
        except Exception as exc:
            return HRAPIController._error(response, exc)

    @staticmethod
    @require_permission("melodi_hr.hr:write")
    async def delete_position(request: Request, response: Response):
        try:
            pid = request.params.get("position_id") or HRAPIController._query(request).get("id")
            data = await HRAPIController._get_service(request).delete_position(str(pid or ""))
            return response.render_json({"success": True, "data": data})
        except Exception as exc:
            return HRAPIController._error(response, exc)

    # ─── Employees ─────────────────────────────────────────────────────────────

    @staticmethod
    @require_permission("melodi_hr.hr:read")
    async def list_employees(request: Request, response: Response):
        try:
            q = HRAPIController._query(request)
            limit, offset = HRAPIController._parse_pagination(q)
            res = await HRAPIController._get_service(request).list_employees(
                search=q.get("search") or q.get("q") or None,
                department_id=q.get("department_id") or None,
                status=q.get("status") or None,
                branch_id=q.get("branch_id") or None,
                limit=limit,
                offset=offset,
            )
            return response.render_json(
                {"success": True, "data": res["items"], "meta": {"total": res["total"], "limit": limit, "offset": offset}}
            )
        except Exception as exc:
            return HRAPIController._error(response, exc)

    @staticmethod
    @require_permission("melodi_hr.hr:read")
    async def get_employee(request: Request, response: Response):
        try:
            eid = request.params.get("employee_id") or HRAPIController._query(request).get("id")
            data = await HRAPIController._get_service(request).get_employee(str(eid or ""))
            return response.render_json({"success": True, "data": data})
        except Exception as exc:
            return HRAPIController._error(response, exc)

    @staticmethod
    @require_permission("melodi_hr.hr:write")
    async def save_employee(request: Request, response: Response):
        try:
            body = await HRAPIController._read_json(request)
            override = request.params.get("employee_id")
            data = await HRAPIController._get_service(request).save_employee(body, employee_id_override=override)
            return response.render_json({"success": True, "data": data}, status_code=200 if override else 201)
        except Exception as exc:
            return HRAPIController._error(response, exc)

    @staticmethod
    @require_permission("melodi_hr.hr:write")
    async def delete_employee(request: Request, response: Response):
        try:
            eid = request.params.get("employee_id") or HRAPIController._query(request).get("id")
            data = await HRAPIController._get_service(request).delete_employee(str(eid or ""))
            return response.render_json({"success": True, "data": data})
        except Exception as exc:
            return HRAPIController._error(response, exc)

    @staticmethod
    @require_permission("melodi_hr.hr:read")
    async def resolve_employees(request: Request, response: Response):
        try:
            body = await HRAPIController._read_json(request)
            ids = body.get("employee_ids") or body.get("ids") or []
            data = await HRAPIController._get_service(request).resolve_employees(ids)
            return response.render_json({"success": True, "data": data})
        except Exception as exc:
            return HRAPIController._error(response, exc)

    # ─── Contracts ─────────────────────────────────────────────────────────────

    @staticmethod
    @require_permission("melodi_hr.hr:read")
    async def list_contracts(request: Request, response: Response):
        try:
            q = HRAPIController._query(request)
            limit, offset = HRAPIController._parse_pagination(q)
            res = await HRAPIController._get_service(request).list_contracts(
                employee_id=q.get("employee_id") or None,
                status=q.get("status") or None,
                limit=limit,
                offset=offset,
            )
            return response.render_json(
                {"success": True, "data": res["items"], "meta": {"total": res["total"], "limit": limit, "offset": offset}}
            )
        except Exception as exc:
            return HRAPIController._error(response, exc)

    @staticmethod
    @require_permission("melodi_hr.hr:write")
    async def save_contract(request: Request, response: Response):
        try:
            body = await HRAPIController._read_json(request)
            override = request.params.get("contract_id")
            data = await HRAPIController._get_service(request).save_contract(body, contract_id_override=override)
            return response.render_json({"success": True, "data": data}, status_code=200 if override else 201)
        except Exception as exc:
            return HRAPIController._error(response, exc)

    @staticmethod
    @require_permission("melodi_hr.hr:write")
    async def delete_contract(request: Request, response: Response):
        try:
            cid = request.params.get("contract_id") or HRAPIController._query(request).get("id")
            data = await HRAPIController._get_service(request).delete_contract(str(cid or ""))
            return response.render_json({"success": True, "data": data})
        except Exception as exc:
            return HRAPIController._error(response, exc)

    # ─── Leaves ────────────────────────────────────────────────────────────────

    @staticmethod
    @require_permission("melodi_hr.hr:read")
    async def list_leave_types(request: Request, response: Response):
        try:
            data = await HRAPIController._get_service(request).list_leave_types()
            return response.render_json({"success": True, "data": data})
        except Exception as exc:
            return HRAPIController._error(response, exc)

    @staticmethod
    @require_permission("melodi_hr.hr:write")
    async def save_leave_type(request: Request, response: Response):
        try:
            body = await HRAPIController._read_json(request)
            override = request.params.get("type_id")
            data = await HRAPIController._get_service(request).save_leave_type(body, type_id_override=override)
            return response.render_json({"success": True, "data": data}, status_code=200 if override else 201)
        except Exception as exc:
            return HRAPIController._error(response, exc)

    @staticmethod
    @require_permission("melodi_hr.hr:write")
    async def seed_leave_types(request: Request, response: Response):
        try:
            data = await HRAPIController._get_service(request).seed_leave_types()
            return response.render_json({"success": True, "data": data})
        except Exception as exc:
            return HRAPIController._error(response, exc)

    @staticmethod
    @require_permission("melodi_hr.hr:read")
    async def list_leave_allocations(request: Request, response: Response):
        try:
            q = HRAPIController._query(request)
            year = int(q["year"]) if q.get("year") else None
            data = await HRAPIController._get_service(request).list_leave_allocations(
                employee_id=q.get("employee_id") or None, year=year
            )
            return response.render_json({"success": True, "data": data})
        except Exception as exc:
            return HRAPIController._error(response, exc)

    @staticmethod
    @require_permission("melodi_hr.hr:leave_approve")
    async def upsert_leave_allocation(request: Request, response: Response):
        try:
            body = await HRAPIController._read_json(request)
            data = await HRAPIController._get_service(request).upsert_leave_allocation(body)
            return response.render_json({"success": True, "data": data}, status_code=201)
        except Exception as exc:
            return HRAPIController._error(response, exc)

    @staticmethod
    @require_permission("melodi_hr.hr:read")
    async def list_leave_requests(request: Request, response: Response):
        try:
            q = HRAPIController._query(request)
            limit, offset = HRAPIController._parse_pagination(q)
            res = await HRAPIController._get_service(request).list_leave_requests(
                employee_id=q.get("employee_id") or None,
                status=q.get("status") or None,
                limit=limit,
                offset=offset,
            )
            return response.render_json(
                {"success": True, "data": res["items"], "meta": {"total": res["total"], "limit": limit, "offset": offset}}
            )
        except Exception as exc:
            return HRAPIController._error(response, exc)

    @staticmethod
    @require_permission("melodi_hr.hr:write")
    async def create_leave_request(request: Request, response: Response):
        try:
            body = await HRAPIController._read_json(request)
            data = await HRAPIController._get_service(request).create_leave_request(body)
            return response.render_json({"success": True, "data": data}, status_code=201)
        except Exception as exc:
            return HRAPIController._error(response, exc)

    @staticmethod
    @require_permission("melodi_hr.hr:leave_approve")
    async def decide_leave_request(request: Request, response: Response):
        try:
            body = await HRAPIController._read_json(request)
            rid = body.get("request_id") or body.get("id")
            decision = body.get("decision") or body.get("status")
            data = await HRAPIController._get_service(request).decide_leave_request(
                str(rid or ""),
                str(decision or ""),
                approver_user_id=HRAPIController._current_user_id(request),
                note=body.get("note") or body.get("decision_note"),
            )
            return response.render_json({"success": True, "data": data})
        except Exception as exc:
            return HRAPIController._error(response, exc)

    # ─── Attendance ────────────────────────────────────────────────────────────

    @staticmethod
    @require_permission("melodi_hr.hr:read")
    async def list_attendances(request: Request, response: Response):
        try:
            q = HRAPIController._query(request)
            limit, offset = HRAPIController._parse_pagination(q)
            d_from = date.fromisoformat(q["date_from"][:10]) if q.get("date_from") else None
            d_to = date.fromisoformat(q["date_to"][:10]) if q.get("date_to") else None
            res = await HRAPIController._get_service(request).list_attendances(
                employee_id=q.get("employee_id") or None,
                date_from=d_from,
                date_to=d_to,
                limit=limit,
                offset=offset,
            )
            return response.render_json(
                {"success": True, "data": res["items"], "meta": {"total": res["total"], "limit": limit, "offset": offset}}
            )
        except Exception as exc:
            return HRAPIController._error(response, exc)

    @staticmethod
    @require_permission("melodi_hr.hr:write")
    async def check_in(request: Request, response: Response):
        try:
            body = await HRAPIController._read_json(request)
            data = await HRAPIController._get_service(request).check_in(body)
            return response.render_json({"success": True, "data": data}, status_code=201)
        except Exception as exc:
            return HRAPIController._error(response, exc)

    @staticmethod
    @require_permission("melodi_hr.hr:write")
    async def check_out(request: Request, response: Response):
        try:
            body = await HRAPIController._read_json(request)
            data = await HRAPIController._get_service(request).check_out(body)
            return response.render_json({"success": True, "data": data})
        except Exception as exc:
            return HRAPIController._error(response, exc)

    @staticmethod
    @require_permission("melodi_hr.hr:write")
    async def save_attendance(request: Request, response: Response):
        try:
            body = await HRAPIController._read_json(request)
            override = request.params.get("attendance_id")
            data = await HRAPIController._get_service(request).save_attendance(body, attendance_id_override=override)
            return response.render_json({"success": True, "data": data}, status_code=200 if override else 201)
        except Exception as exc:
            return HRAPIController._error(response, exc)

    @staticmethod
    @require_permission("melodi_hr.hr:write")
    async def delete_attendance(request: Request, response: Response):
        try:
            aid = request.params.get("attendance_id") or HRAPIController._query(request).get("id")
            data = await HRAPIController._get_service(request).delete_attendance(str(aid or ""))
            return response.render_json({"success": True, "data": data})
        except Exception as exc:
            return HRAPIController._error(response, exc)

    # ─── Payroll ───────────────────────────────────────────────────────────────

    @staticmethod
    @require_permission("melodi_hr.hr:payroll_read")
    async def list_payroll_runs(request: Request, response: Response):
        try:
            q = HRAPIController._query(request)
            data = await HRAPIController._get_service(request).list_payroll_runs(status=q.get("status") or None)
            return response.render_json({"success": True, "data": data})
        except Exception as exc:
            return HRAPIController._error(response, exc)

    @staticmethod
    @require_permission("melodi_hr.hr:payroll_manage")
    async def create_payroll_run(request: Request, response: Response):
        try:
            body = await HRAPIController._read_json(request)
            data = await HRAPIController._get_service(request).create_payroll_run(
                body, current_user_id=HRAPIController._current_user_id(request)
            )
            return response.render_json({"success": True, "data": data}, status_code=201)
        except Exception as exc:
            return HRAPIController._error(response, exc)

    @staticmethod
    @require_permission("melodi_hr.hr:payroll_manage")
    async def generate_payroll_run(request: Request, response: Response):
        try:
            body = await HRAPIController._read_json(request)
            rid = body.get("run_id") or body.get("id")
            data = await HRAPIController._get_service(request).generate_payroll_run(
                str(rid or ""), extra_lines=body.get("extra_lines")
            )
            return response.render_json({"success": True, "data": data})
        except Exception as exc:
            return HRAPIController._error(response, exc)

    @staticmethod
    @require_permission("melodi_hr.hr:payroll_manage")
    async def set_payroll_run_status(request: Request, response: Response):
        try:
            body = await HRAPIController._read_json(request)
            rid = body.get("run_id") or body.get("id")
            st = body.get("status")
            data = await HRAPIController._get_service(request).set_payroll_run_status(str(rid or ""), str(st or ""))
            return response.render_json({"success": True, "data": data})
        except Exception as exc:
            return HRAPIController._error(response, exc)

    @staticmethod
    @require_permission("melodi_hr.hr:payroll_manage")
    async def delete_payroll_run(request: Request, response: Response):
        try:
            rid = request.params.get("run_id") or HRAPIController._query(request).get("id")
            data = await HRAPIController._get_service(request).delete_payroll_run(str(rid or ""))
            return response.render_json({"success": True, "data": data})
        except Exception as exc:
            return HRAPIController._error(response, exc)

    @staticmethod
    @require_permission("melodi_hr.hr:payroll_read")
    async def list_payslips(request: Request, response: Response):
        try:
            q = HRAPIController._query(request)
            limit, offset = HRAPIController._parse_pagination(q)
            res = await HRAPIController._get_service(request).list_payslips(
                payroll_run_id=q.get("payroll_run_id") or None,
                employee_id=q.get("employee_id") or None,
                status=q.get("status") or None,
                limit=limit,
                offset=offset,
            )
            return response.render_json(
                {"success": True, "data": res["items"], "meta": {"total": res["total"], "limit": limit, "offset": offset}}
            )
        except Exception as exc:
            return HRAPIController._error(response, exc)

    @staticmethod
    @require_permission("melodi_hr.hr:payroll_manage")
    async def set_payslip_status(request: Request, response: Response):
        try:
            body = await HRAPIController._read_json(request)
            sid = body.get("payslip_id") or body.get("id")
            st = body.get("status")
            data = await HRAPIController._get_service(request).set_payslip_status(str(sid or ""), str(st or ""))
            return response.render_json({"success": True, "data": data})
        except Exception as exc:
            return HRAPIController._error(response, exc)

    @staticmethod
    @require_permission("melodi_hr.hr:payroll_manage")
    async def delete_payslip(request: Request, response: Response):
        try:
            sid = request.params.get("payslip_id") or HRAPIController._query(request).get("id")
            data = await HRAPIController._get_service(request).delete_payslip(str(sid or ""))
            return response.render_json({"success": True, "data": data})
        except Exception as exc:
            return HRAPIController._error(response, exc)
