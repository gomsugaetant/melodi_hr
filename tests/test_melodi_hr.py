import json
import unittest
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from core.module.module_manager import ModuleManager
from modules.melodi_hr.config import HRTables, MODULE_NAME, PREFIX_TABLE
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
from modules.melodi_hr.module import HRModule
from modules.melodi_hr.services import HRService, HRValidationError, HRVetoError


class _InMemoryDB:
    def __init__(self) -> None:
        self.engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
        self.session_factory = async_sessionmaker(self.engine, class_=AsyncSession, expire_on_commit=False)

    async def create_tables(self) -> None:
        tables = [
            HRDepartmentModel.__table__,
            HRJobPositionModel.__table__,
            HREmployeeModel.__table__,
            HRContractModel.__table__,
            HRLeaveTypeModel.__table__,
            HRLeaveAllocationModel.__table__,
            HRLeaveRequestModel.__table__,
            HRAttendanceModel.__table__,
            HRPayrollRunModel.__table__,
            HRPayslipModel.__table__,
        ]
        async with self.engine.begin() as conn:
            await conn.run_sync(lambda sc: HREmployeeModel.metadata.create_all(sc, tables=tables))

    @asynccontextmanager
    async def get_session(self):
        async with self.session_factory() as session:
            yield session

    async def close(self) -> None:
        await self.engine.dispose()


class TestMelodiHRModule(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.db = _InMemoryDB()
        await self.db.create_tables()
        self.filters: dict[str, list] = {}
        self.events: list[tuple[str, dict]] = []

        self.app = MagicMock()
        self.app.db = self.db
        self.app.server = MagicMock()
        self.app.server.app = MagicMock()
        self.app.server.app.debug = False
        self.app.event_bus = None
        self.app.hook_manager = None

        self.mod = HRModule()
        self.mod.app = self.app
        self.mod.dirname = MODULE_NAME
        self.mod.t = lambda key, default=None, context=None: default or key

        async def _exec_filter(hook_name, payload=None):
            current = payload
            for fn in self.filters.get(hook_name, []):
                current = await fn(current)
            return current

        async def _notify_event(event_name, data=None):
            self.events.append((event_name, data))

        self.mod.execute_filter = _exec_filter
        self.mod.notify_event_listener = _notify_event
        self.service = HRService(self.mod)
        self.mod.hr_service = self.service

    async def asyncTearDown(self):
        await self.db.close()

    def test_01_manifest_prefixes_and_no_inter_module_fks(self):
        mm = ModuleManager.__new__(ModuleManager)
        self.assertTrue(mm.is_valid_module_name("melodi_hr"))
        self.assertIn("melodi_hr", PREFIX_TABLE)
        self.assertTrue(HRTables.EMPLOYEES.startswith(PREFIX_TABLE))

        with open("modules/melodi_hr/infos.json", encoding="utf-8") as fh:
            info = json.load(fh)
        self.assertEqual(info["depends"], ["base"])

        own_tables = {
            HRTables.DEPARTMENTS,
            HRTables.JOB_POSITIONS,
            HRTables.EMPLOYEES,
            HRTables.CONTRACTS,
            HRTables.LEAVE_TYPES,
            HRTables.LEAVE_ALLOCATIONS,
            HRTables.LEAVE_REQUESTS,
            HRTables.ATTENDANCES,
            HRTables.PAYROLL_RUNS,
            HRTables.PAYSLIPS,
        }
        models = (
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
        )
        for model in models:
            for fk in model.__table__.foreign_keys:
                self.assertIn(fk.column.table.name, own_tables)

    def test_02_i18n_fr_en_parity(self):
        with open("modules/melodi_hr/langs/fr/messages.json", encoding="utf-8") as f_fr:
            fr = json.load(f_fr)
        with open("modules/melodi_hr/langs/en/messages.json", encoding="utf-8") as f_en:
            en = json.load(f_en)
        self.assertEqual(set(fr.keys()), set(en.keys()))
        self.assertGreater(len(fr), 25)

    async def test_03_module_load_rbac_nav_and_optional_integrations(self):
        mod = HRModule()
        mod.app = self.app
        mod.api_router = MagicMock()
        mod.api_admin_router = MagicMock()
        mod.admin_router = MagicMock()
        mod.add_action = MagicMock()
        mod.register_navigation = MagicMock()
        mod.integration_with_module = AsyncMock()

        await mod.load()

        self.assertEqual(mod.integration_with_module.await_count, 7)
        nav_kwargs = mod.register_navigation.call_args.kwargs
        self.assertEqual(nav_kwargs["required_permission"], "melodi_hr.hr:read")
        for child in nav_kwargs["children"]:
            self.assertIn("required_permission", child)

    async def test_04_employees_orgchart_and_cycle_detection(self):
        dept = await self.service.save_department({"code": "TECH", "name": "Ingénierie"})
        pos = await self.service.save_position({"code": "DEV", "title": "Développeur Senior", "department_id": dept["id"]})
        mgr = await self.service.save_employee(
            {"first_name": "Claire", "last_name": "Dupont", "department_id": dept["id"], "job_position_id": pos["id"]}
        )
        emp = await self.service.save_employee(
            {"first_name": "Jean", "last_name": "Mbarga", "department_id": dept["id"], "manager_id": mgr["id"]}
        )
        self.assertTrue(mgr["employee_number"].startswith("EMP-"))
        self.assertEqual(emp["manager_name"], "Claire Dupont")

        # Détection de cycle hiérarchique
        with self.assertRaises(HRValidationError):
            await self.service.save_employee(
                {"first_name": "Claire", "last_name": "Dupont", "manager_id": emp["id"]},
                employee_id_override=mgr["id"],
            )

        org = await self.service.get_orgchart()
        self.assertEqual(org["total_employees"], 2)
        self.assertEqual(len(org["departments"][0]["employees"]), 2)

    async def test_05_contracts_leaves_attendance_and_payroll_end_to_end(self):
        emp = await self.service.save_employee({"first_name": "Paul", "last_name": "Ndiaye", "status": "active"})

        # 1. Contrat actif
        contract = await self.service.save_contract(
            {
                "employee_id": emp["id"],
                "contract_type": "cdi",
                "status": "active",
                "start_date": "2026-01-01",
                "base_salary": 450000,
                "currency_code": "XAF",
            }
        )
        self.assertEqual(contract["base_salary"], 450000.0)

        # 2. Congés : seed + allocation + demande + approbation (décrément solde)
        seeded = await self.service.seed_leave_types()
        self.assertEqual(seeded["created"], 4)
        ltypes = await self.service.list_leave_types()
        annual = next(t for t in ltypes if t["code"] == "ANNUAL")

        await self.service.upsert_leave_allocation(
            {"employee_id": emp["id"], "leave_type_id": annual["id"], "year": 2026, "allocated_days": 25}
        )
        req = await self.service.create_leave_request(
            {
                "employee_id": emp["id"],
                "leave_type_id": annual["id"],
                "start_date": "2026-12-07",
                "end_date": "2026-12-09",
                "reason": "Repos annuel",
            }
        )
        self.assertEqual(req["days_count"], 3.0)
        approved = await self.service.decide_leave_request(req["id"], "approved")
        self.assertEqual(approved["status"], "approved")

        allocs = await self.service.list_leave_allocations(employee_id=emp["id"], year=2026)
        self.assertEqual(allocs[0]["used_days"], 3.0)
        self.assertEqual(allocs[0]["remaining_days"], 22.0)

        # 3. Pointage check-in / check-out (9.5h -> 1.5h sup)
        t_in = datetime(2026, 12, 10, 8, 0, 0)
        t_out = t_in + timedelta(hours=9, minutes=30)
        cin = await self.service.check_in({"employee_id": emp["id"], "check_in": t_in.isoformat()})
        with self.assertRaises(HRValidationError):
            await self.service.check_in({"employee_id": emp["id"], "check_in": t_in.isoformat()})
        cout = await self.service.check_out({"attendance_id": cin["id"], "check_out": t_out.isoformat()})
        self.assertEqual(cout["worked_hours"], 9.5)
        self.assertEqual(cout["overtime_hours"], 1.5)

        # 4. Paie : création cycle + génération bulletins + paiement
        run = await self.service.create_payroll_run(
            {
                "name": "Paie Décembre 2026",
                "period_start": "2026-12-01",
                "period_end": "2026-12-31",
                "currency_code": "XAF",
            }
        )
        gen = await self.service.generate_payroll_run(
            run["id"],
            extra_lines=[
                {"code": "TRANS", "label": "Prime transport", "type": "earning", "amount": 50000},
                {"code": "CNPS", "label": "Cotisation sociale", "type": "deduction", "amount": 25000},
            ],
        )
        self.assertEqual(gen["generated_count"], 1)
        slip = gen["payslips"][0]
        self.assertEqual(slip["gross_salary"], 500000.0)
        self.assertEqual(slip["net_salary"], 475000.0)
        self.assertEqual(slip["worked_days"], 1.0)
        self.assertEqual(slip["leave_days"], 3.0)

        paid_run = await self.service.set_payroll_run_status(run["id"], "paid")
        self.assertEqual(paid_run["status"], "paid")

    async def test_06_before_delete_filter_veto(self):
        emp = await self.service.save_employee({"first_name": "Amina", "last_name": "Bello"})

        async def veto_hook(payload):
            payload["allowed"] = False
            payload["reason"] = "Employé lié à un projet actif."
            return payload

        self.filters["employee.before_delete"] = [veto_hook]
        with self.assertRaises(HRVetoError):
            await self.service.delete_employee(emp["id"])


if __name__ == "__main__":
    unittest.main()
