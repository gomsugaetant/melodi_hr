from __future__ import annotations

from typing import Any

from core.module import ApplicationModule, Permission
from modules.melodi_hr.config import HRTables
from modules.melodi_hr.controllers.api import HRAPIController
from modules.melodi_hr.controllers.web import HRWebController
from modules.melodi_hr.services import HRService


class HRModule(ApplicationModule):
    """Module de base autonome de Gestion des Ressources Humaines (RH & Paie)."""

    def __init__(self) -> None:
        super().__init__(name="melodi_hr", router_name="melodi_hr")
        self.hr_service: HRService | None = None

    def _get_permissions(self) -> list[Permission]:
        return [
            Permission(self, "hr:read", description="Consulter les employés, organigramme, contrats, congés et pointages"),
            Permission(self, "hr:write", description="Créer et modifier les employés, départements, postes, contrats et pointages"),
            Permission(self, "hr:leave_approve", description="Approuver/rejeter les demandes de congés et gérer les soldes"),
            Permission(self, "hr:payroll_read", description="Consulter les cycles de paie et bulletins de salaire"),
            Permission(self, "hr:payroll_manage", description="Générer, valider et marquer payés les cycles et bulletins de paie"),
        ]

    async def run_dev_migrations(self) -> None:
        from modules.melodi_hr.models import (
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

        await self.app.db.create_all(
            [
                HRDepartmentModel,
                HRJobPositionModel,
                HREmployeeModel,
                HRContractModel,
                HRLeaveTypeModel,
                HRLeaveAllocationModel,
                HRLeaveRequestModel,
                HRAttendanceModel,
                HRPayrollRunModel,
                HRPayslipModel,
            ]
        )

    def _register_actions(self) -> None:
        self.add_action("hr.employees.list", self.action_list_employees)
        self.add_action("hr.employees.get", self.action_get_employee)
        self.add_action("hr.employees.save", self.action_save_employee)
        self.add_action("hr.employees.resolve", self.action_resolve_employees)
        self.add_action("hr.departments.list", self.action_list_departments)
        self.add_action("hr.orgchart.get", self.action_get_orgchart)
        self.add_action("hr.leaves.request", self.action_request_leave)
        self.add_action("hr.leaves.decide", self.action_decide_leave)
        self.add_action("hr.attendance.checkin", self.action_checkin)
        self.add_action("hr.attendance.checkout", self.action_checkout)
        self.add_action("hr.payroll.generate", self.action_generate_payroll)

    def _register_routes(self) -> None:
        for router in (self.api_router, self.api_admin_router):
            router.add_route("/stats", HRAPIController.stats, methods=["GET"])
            router.add_route("/orgchart", HRAPIController.orgchart, methods=["GET"])

            router.add_route("/departments", HRAPIController.list_departments, methods=["GET"])
            router.add_route("/departments", HRAPIController.save_department, methods=["POST"])
            router.add_route("/departments/<department_id>", HRAPIController.save_department, methods=["PUT"])
            router.add_route("/departments/<department_id>", HRAPIController.delete_department, methods=["DELETE"])

            router.add_route("/positions", HRAPIController.list_positions, methods=["GET"])
            router.add_route("/positions", HRAPIController.save_position, methods=["POST"])
            router.add_route("/positions/<position_id>", HRAPIController.save_position, methods=["PUT"])
            router.add_route("/positions/<position_id>", HRAPIController.delete_position, methods=["DELETE"])

            router.add_route("/employees", HRAPIController.list_employees, methods=["GET"])
            router.add_route("/employees", HRAPIController.save_employee, methods=["POST"])
            router.add_route("/employees/resolve", HRAPIController.resolve_employees, methods=["POST"])
            router.add_route("/employees/<employee_id>", HRAPIController.get_employee, methods=["GET"])
            router.add_route("/employees/<employee_id>", HRAPIController.save_employee, methods=["PUT"])
            router.add_route("/employees/<employee_id>", HRAPIController.delete_employee, methods=["DELETE"])

            router.add_route("/contracts", HRAPIController.list_contracts, methods=["GET"])
            router.add_route("/contracts", HRAPIController.save_contract, methods=["POST"])
            router.add_route("/contracts/<contract_id>", HRAPIController.save_contract, methods=["PUT"])
            router.add_route("/contracts/<contract_id>", HRAPIController.delete_contract, methods=["DELETE"])

            router.add_route("/leave-types", HRAPIController.list_leave_types, methods=["GET"])
            router.add_route("/leave-types", HRAPIController.save_leave_type, methods=["POST"])
            router.add_route("/leave-types/seed", HRAPIController.seed_leave_types, methods=["POST"])
            router.add_route("/leave-types/<type_id>", HRAPIController.save_leave_type, methods=["PUT"])

            router.add_route("/leave-allocations", HRAPIController.list_leave_allocations, methods=["GET"])
            router.add_route("/leave-allocations", HRAPIController.upsert_leave_allocation, methods=["POST"])

            router.add_route("/leave-requests", HRAPIController.list_leave_requests, methods=["GET"])
            router.add_route("/leave-requests", HRAPIController.create_leave_request, methods=["POST"])
            router.add_route("/leave-requests/decide", HRAPIController.decide_leave_request, methods=["POST"])

            router.add_route("/attendances", HRAPIController.list_attendances, methods=["GET"])
            router.add_route("/attendances", HRAPIController.save_attendance, methods=["POST"])
            router.add_route("/attendances/check-in", HRAPIController.check_in, methods=["POST"])
            router.add_route("/attendances/check-out", HRAPIController.check_out, methods=["POST"])
            router.add_route("/attendances/<attendance_id>", HRAPIController.save_attendance, methods=["PUT"])
            router.add_route("/attendances/<attendance_id>", HRAPIController.delete_attendance, methods=["DELETE"])

            router.add_route("/payroll/runs", HRAPIController.list_payroll_runs, methods=["GET"])
            router.add_route("/payroll/runs", HRAPIController.create_payroll_run, methods=["POST"])
            router.add_route("/payroll/runs/generate", HRAPIController.generate_payroll_run, methods=["POST"])
            router.add_route("/payroll/runs/status", HRAPIController.set_payroll_run_status, methods=["POST"])
            router.add_route("/payroll/runs/<run_id>", HRAPIController.delete_payroll_run, methods=["DELETE"])

            router.add_route("/payroll/payslips", HRAPIController.list_payslips, methods=["GET"])
            router.add_route("/payroll/payslips/status", HRAPIController.set_payslip_status, methods=["POST"])
            router.add_route("/payroll/payslips/<payslip_id>", HRAPIController.delete_payslip, methods=["DELETE"])

        self.admin_router.add_route("", HRWebController.index, methods=["GET"])
        self.admin_router.add_route("/", HRWebController.index, methods=["GET"])

    def _register_navigation(self) -> None:
        perm_read = "melodi_hr.hr:read"
        perm_pay = "melodi_hr.hr:payroll_read"
        self.register_navigation(
            id="melodi_hr_root",
            label="Ressources Humaines",
            icon="name=badge&fill=white",
            url="/admin/melodi_hr/#/employees",
            priority=42,
            required_permission=perm_read,
            children=[
                {
                    "id": "melodi_hr_employees",
                    "label": "Employés",
                    "icon": "name=groups&fill=white",
                    "url": "/admin/melodi_hr/#/employees",
                    "required_permission": perm_read,
                },
                {
                    "id": "melodi_hr_orgchart",
                    "label": "Organigramme & Postes",
                    "icon": "name=account_tree&fill=white",
                    "url": "/admin/melodi_hr/#/orgchart",
                    "required_permission": perm_read,
                },
                {
                    "id": "melodi_hr_contracts",
                    "label": "Contrats",
                    "icon": "name=description&fill=white",
                    "url": "/admin/melodi_hr/#/contracts",
                    "required_permission": perm_read,
                },
                {
                    "id": "melodi_hr_leaves",
                    "label": "Congés & Absences",
                    "icon": "name=event_available&fill=white",
                    "url": "/admin/melodi_hr/#/leaves",
                    "required_permission": perm_read,
                },
                {
                    "id": "melodi_hr_attendance",
                    "label": "Pointage & Présences",
                    "icon": "name=schedule&fill=white",
                    "url": "/admin/melodi_hr/#/attendance",
                    "required_permission": perm_read,
                },
                {
                    "id": "melodi_hr_payroll",
                    "label": "Paie & Bulletins",
                    "icon": "name=payments&fill=white",
                    "url": "/admin/melodi_hr/#/payroll",
                    "required_permission": perm_pay,
                },
            ],
        )

    # ─── Intégrations optionnelles via integration_with_module ─────────────────

    async def _integrate_with_base(self) -> None:
        await self.register_virtual_fk(
            target_module="base",
            hook_name="user.before_delete",
            source_table=HRTables.EMPLOYEES,
            source_column="user_id",
            target_table="ml_base_users",
            target_column="id",
            on_delete="SET_NULL",
            description="Détache user_id d'un employé si l'utilisateur est supprimé.",
        )
        await self.register_virtual_fk(
            target_module="base",
            hook_name="user.before_delete",
            source_table=HRTables.LEAVE_REQUESTS,
            source_column="approver_user_id",
            target_table="ml_base_users",
            target_column="id",
            on_delete="SET_NULL",
            description="Détache approver_user_id d'une demande de congé si l'utilisateur est supprimé.",
        )
        await self.register_virtual_fk(
            target_module="base",
            hook_name="user.before_delete",
            source_table=HRTables.PAYROLL_RUNS,
            source_column="created_by",
            target_table="ml_base_users",
            target_column="id",
            on_delete="SET_NULL",
            description="Détache created_by d'un cycle de paie si l'utilisateur est supprimé.",
        )

    async def _integrate_with_branches(self) -> None:
        await self.register_virtual_fk(
            target_module="melodi_branches",
            hook_name="branch.before_delete",
            source_table=HRTables.EMPLOYEES,
            source_column="branch_id",
            target_table="ml_melodi_branches_branches",
            target_column="id",
            on_delete="SET_NULL",
            description="Détache branch_id d'un employé si l'agence est supprimée.",
        )
        await self.register_virtual_fk(
            target_module="melodi_branches",
            hook_name="branch.before_delete",
            source_table=HRTables.DEPARTMENTS,
            source_column="branch_id",
            target_table="ml_melodi_branches_branches",
            target_column="id",
            on_delete="SET_NULL",
            description="Détache branch_id d'un département si l'agence est supprimée.",
        )

    async def _integrate_with_contacts(self) -> None:
        await self.register_virtual_fk(
            target_module="melodi_contacts",
            hook_name="contact.before_delete",
            source_table=HRTables.EMPLOYEES,
            source_column="contact_id",
            target_table="ml_melodi_contacts_contacts",
            target_column="id",
            on_delete="SET_NULL",
            description="Détache contact_id d'un employé si le contact est supprimé.",
        )

    async def _integrate_with_currency(self) -> None:
        await self.register_virtual_fk(
            target_module="melodi_currency",
            hook_name="currency.before_delete",
            source_table=HRTables.CONTRACTS,
            source_column="currency_code",
            target_table="ml_melodi_currency_currencies",
            target_column="code",
            on_delete="SET_NULL",
            description="Détache currency_code d'un contrat si la devise est supprimée.",
        )

    async def _integrate_with_media(self) -> None:
        await self.register_virtual_fk(
            target_module="melodi_media",
            hook_name="media.before_delete",
            source_table=HRTables.EMPLOYEES,
            source_column="avatar_media_id",
            target_table="ml_melodi_media_media",
            target_column="id",
            on_delete="SET_NULL",
            description="Détache avatar_media_id d'un employé si le média est supprimé.",
        )
        await self.register_virtual_fk(
            target_module="melodi_media",
            hook_name="media.before_delete",
            source_table=HRTables.CONTRACTS,
            source_column="document_media_id",
            target_table="ml_melodi_media_media",
            target_column="id",
            on_delete="SET_NULL",
            description="Détache document_media_id d'un contrat si le média est supprimé.",
        )

    async def _integrate_with_search(self, search_module: Any = None) -> None:
        try:
            hm = getattr(self.app, "hook_manager", None)
            if hm and getattr(hm, "action", None):
                await hm.action.execute(
                    "melodi_search",
                    "register_source",
                    {
                        "source": "melodi_hr_employees",
                        "module": "melodi_hr",
                        "label": "Employés RH",
                        "icon": "badge",
                        "required_permission": "melodi_hr.hr:read",
                    },
                )
        except Exception:
            pass

    async def _integrate_with_notifications(self, notif_module: Any = None) -> None:
        return None

    async def load(self) -> None:
        self.permissions = self._get_permissions()
        self.hr_service = HRService(self)

        if getattr(getattr(self.app, "server", None), "app", None) and self.app.server.app.debug:
            await self.run_dev_migrations()

        self._register_actions()
        self._register_routes()
        self._register_navigation()

        await self.integration_with_module("base", self._integrate_with_base)
        await self.integration_with_module("melodi_branches", self._integrate_with_branches)
        await self.integration_with_module("melodi_contacts", self._integrate_with_contacts)
        await self.integration_with_module("melodi_currency", self._integrate_with_currency)
        await self.integration_with_module("melodi_media", self._integrate_with_media)
        await self.integration_with_module("melodi_search", self._integrate_with_search)
        await self.integration_with_module("melodi_notifications", self._integrate_with_notifications)

    # ─── Handlers d'Actions Inter-Modules ──────────────────────────────────────

    async def action_list_employees(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        p = payload or {}
        assert self.hr_service is not None
        return await self.hr_service.list_employees(
            search=p.get("search"),
            department_id=p.get("department_id"),
            status=p.get("status"),
            branch_id=p.get("branch_id"),
            ids=p.get("ids"),
            limit=p.get("limit"),
            offset=p.get("offset"),
        )

    async def action_get_employee(self, payload: dict[str, Any] | None = None) -> dict[str, Any] | None:
        p = payload or {}
        assert self.hr_service is not None
        try:
            return await self.hr_service.get_employee(str(p.get("employee_id") or p.get("id") or ""))
        except Exception:
            return None

    async def action_save_employee(self, payload: dict[str, Any]) -> dict[str, Any]:
        assert self.hr_service is not None
        return await self.hr_service.save_employee(payload or {})

    async def action_resolve_employees(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        p = payload or {}
        assert self.hr_service is not None
        return await self.hr_service.resolve_employees(p.get("employee_ids") or [])

    async def action_list_departments(self, payload: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        assert self.hr_service is not None
        return await self.hr_service.list_departments()

    async def action_get_orgchart(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        assert self.hr_service is not None
        return await self.hr_service.get_orgchart()

    async def action_request_leave(self, payload: dict[str, Any]) -> dict[str, Any]:
        assert self.hr_service is not None
        return await self.hr_service.create_leave_request(payload or {})

    async def action_decide_leave(self, payload: dict[str, Any]) -> dict[str, Any]:
        p = payload or {}
        assert self.hr_service is not None
        return await self.hr_service.decide_leave_request(
            str(p.get("request_id") or p.get("id") or ""),
            str(p.get("decision") or p.get("status") or ""),
            approver_user_id=p.get("approver_user_id"),
            note=p.get("note"),
        )

    async def action_checkin(self, payload: dict[str, Any]) -> dict[str, Any]:
        assert self.hr_service is not None
        return await self.hr_service.check_in(payload or {})

    async def action_checkout(self, payload: dict[str, Any]) -> dict[str, Any]:
        assert self.hr_service is not None
        return await self.hr_service.check_out(payload or {})

    async def action_generate_payroll(self, payload: dict[str, Any]) -> dict[str, Any]:
        p = payload or {}
        assert self.hr_service is not None
        return await self.hr_service.generate_payroll_run(
            str(p.get("run_id") or p.get("id") or ""),
            extra_lines=p.get("extra_lines"),
        )


module = HRModule()
