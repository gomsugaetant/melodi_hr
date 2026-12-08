export interface HRStats {
  total_employees: number;
  active_employees: number;
  departments: number;
  active_contracts: number;
  pending_leaves: number;
  present_today: number;
  payroll_runs: number;
}

export interface HRDepartment {
  id: string;
  code: string;
  name: string;
  description?: string | null;
  parent_department_id?: string | null;
  manager_employee_id?: string | null;
  is_active: boolean;
}

export interface HRJobPosition {
  id: string;
  code: string;
  title: string;
  department_id?: string | null;
  department_name?: string | null;
  min_salary?: number | null;
  max_salary?: number | null;
  currency_code?: string | null;
}

export interface HREmployee {
  id: string;
  employee_number: string;
  first_name: string;
  last_name: string;
  display_name: string;
  email?: string | null;
  phone?: string | null;
  hire_date?: string | null;
  status: string;
  employment_type: string;
  department_id?: string | null;
  department_name?: string | null;
  job_position_id?: string | null;
  job_title?: string | null;
  manager_id?: string | null;
  manager_name?: string | null;
}

export interface HRContract {
  id: string;
  reference: string;
  employee_id: string;
  employee_name?: string | null;
  contract_type: string;
  status: string;
  start_date: string;
  end_date?: string | null;
  base_salary: number;
  currency_code: string;
  pay_frequency: string;
}

export interface HRLeaveRequest {
  id: string;
  employee_id: string;
  employee_name?: string | null;
  leave_type_id: string;
  leave_type_name?: string | null;
  start_date: string;
  end_date: string;
  days_count: number;
  status: string;
  reason?: string | null;
}

export interface HRAttendance {
  id: string;
  employee_id: string;
  employee_name?: string | null;
  work_date: string;
  check_in?: string | null;
  check_out?: string | null;
  worked_hours: number;
  overtime_hours: number;
  status: string;
}

export interface HRPayrollRun {
  id: string;
  code: string;
  name: string;
  period_start: string;
  period_end: string;
  status: string;
  currency_code: string;
  total_gross: number;
  total_deductions: number;
  total_net: number;
  payslip_count: number;
}

export interface HRPayslip {
  id: string;
  reference: string;
  payroll_run_id?: string | null;
  employee_id: string;
  employee_name?: string | null;
  employee_number?: string | null;
  period_start: string;
  period_end: string;
  status: string;
  currency_code: string;
  base_salary: number;
  gross_salary: number;
  total_deductions: number;
  net_salary: number;
  worked_days: number;
  leave_days: number;
}
