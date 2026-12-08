from __future__ import annotations

from core import get_prefix_table
from core.db.base_module_tables import BaseModuleTables

MODULE_NAME = "melodi_hr"
PREFIX_TABLE = get_prefix_table(MODULE_NAME)


class HRTables(BaseModuleTables):
    """Tables SQL dynamiquement préfixées pour melodi_hr."""

    DEPARTMENTS = f"{PREFIX_TABLE}departments"
    JOB_POSITIONS = f"{PREFIX_TABLE}job_positions"
    EMPLOYEES = f"{PREFIX_TABLE}employees"
    CONTRACTS = f"{PREFIX_TABLE}contracts"
    LEAVE_TYPES = f"{PREFIX_TABLE}leave_types"
    LEAVE_ALLOCATIONS = f"{PREFIX_TABLE}leave_allocations"
    LEAVE_REQUESTS = f"{PREFIX_TABLE}leave_requests"
    ATTENDANCES = f"{PREFIX_TABLE}attendances"
    PAYROLL_RUNS = f"{PREFIX_TABLE}payroll_runs"
    PAYSLIPS = f"{PREFIX_TABLE}payslips"


class HRConfig:
    DEFAULT_LIMIT = 50
    MAX_LIMIT = 500
    DEFAULT_CURRENCY = "XAF"
    STANDARD_DAILY_HOURS = 8.0
    VALID_EMPLOYEE_STATUSES = ("active", "probation", "on_leave", "suspended", "terminated")
    VALID_EMPLOYMENT_TYPES = ("full_time", "part_time", "contractor", "intern")
    VALID_CONTRACT_TYPES = ("cdi", "cdd", "internship", "freelance", "temporary")
    VALID_CONTRACT_STATUSES = ("draft", "active", "suspended", "expired", "terminated")
    VALID_PAY_FREQUENCIES = ("monthly", "biweekly", "weekly", "hourly")
    VALID_LEAVE_STATUSES = ("pending", "approved", "rejected", "cancelled")
    VALID_ATTENDANCE_STATUSES = ("present", "late", "remote", "half_day", "absent")
    VALID_PAYROLL_RUN_STATUSES = ("draft", "confirmed", "paid", "cancelled")
    VALID_PAYSLIP_STATUSES = ("draft", "validated", "paid", "cancelled")

    DEFAULT_LEAVE_TYPES = (
        {"code": "ANNUAL", "name": "Congés payés annuels", "default_days_per_year": 25.0, "is_paid": True, "color": "#10b981"},
        {"code": "SICK", "name": "Congé maladie", "default_days_per_year": 10.0, "is_paid": True, "color": "#f59e0b"},
        {"code": "UNPAID", "name": "Congé sans solde", "default_days_per_year": 30.0, "is_paid": False, "color": "#6b7280"},
        {"code": "PARENTAL", "name": "Congé maternité / paternité", "default_days_per_year": 98.0, "is_paid": True, "color": "#6366f1"},
    )
