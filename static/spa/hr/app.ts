// @ts-nocheck
import { createApp } from '/static/base/melodiJS/index.js';
import { store } from './store.js';
import { router } from './router.js';

function loadLabels(): Record<string, string> {
  const el = document.getElementById('melodi-hr-i18n');
  if (!el) return {};
  try {
    return JSON.parse(el.textContent || '{}');
  } catch (_err) {
    return {};
  }
}

function iconUrl(name: string, fill?: string): string {
  const fn = (window as any)._url;
  if (typeof fn === 'function') return fn('icons', fill ? { name, fill } : { name });
  const q = new URLSearchParams({ name });
  if (fill) q.set('fill', fill);
  return `/static_base_icons?${q.toString()}`;
}

function todayIso(): string {
  return new Date().toISOString().slice(0, 10);
}

function monthBounds(): { start: string; end: string } {
  const now = new Date();
  const y = now.getFullYear();
  const m = now.getMonth();
  const start = new Date(Date.UTC(y, m, 1)).toISOString().slice(0, 10);
  const end = new Date(Date.UTC(y, m + 1, 0)).toISOString().slice(0, 10);
  return { start, end };
}

function mountHRSpa() {
  const host = document.getElementById('melodi-hr-app');
  if (!host) return;

  const labels = loadLabels();
  const bounds = monthBounds();
  let searchTimer: any = null;

  const app = createApp({
    store,
    router,
    data() {
      return {
        labels,
        empModalOpen: false,
        empForm: {
          id: null as string | null,
          first_name: '',
          last_name: '',
          email: '',
          phone: '',
          department_id: '',
          job_position_id: '',
          manager_id: '',
          hire_date: todayIso(),
          status: 'active',
          employment_type: 'full_time',
        },
        deptForm: { id: null as string | null, code: '', name: '', parent_department_id: '' },
        posForm: { id: null as string | null, code: '', title: '', department_id: '', min_salary: '', max_salary: '' },
        contractForm: {
          employee_id: '',
          contract_type: 'cdi',
          status: 'active',
          start_date: todayIso(),
          end_date: '',
          base_salary: '0',
          currency_code: 'XAF',
          pay_frequency: 'monthly',
        },
        leaveForm: {
          employee_id: '',
          leave_type_id: '',
          start_date: todayIso(),
          end_date: todayIso(),
          reason: '',
        },
        attendanceEmpId: '',
        payrollRunForm: {
          name: `Paie ${bounds.start.slice(0, 7)}`,
          period_start: bounds.start,
          period_end: bounds.end,
          currency_code: 'XAF',
        },
      };
    },
    template: `
      <div>
        <!-- En-tête Mobile-First -->
        <div class="d-flex flex-column flex-md-row justify-content-between align-items-stretch align-items-md-center gap-3 mb-3">
          <div>
            <h1 class="h4 fw-bold mb-1">[[ labels.title ]]</h1>
            <p class="text-muted small mb-0">[[ labels.subtitle ]]</p>
          </div>
          <div class="d-flex flex-column flex-sm-row gap-2">
            <button type="button" class="ds-btn ds-btn-secondary ds-btn-sm" :disabled="$store.state.loading" @click="$store.dispatch('fetchAll')">
              <img :src="icon('refresh')" alt="" width="16" height="16">
              <span>[[ labels.refresh ]]</span>
            </button>
            <button type="button" class="ds-btn ds-btn-primary ds-btn-sm" @click="openNewEmployee">
              <img :src="icon('add', 'white')" alt="" width="16" height="16">
              <span>[[ labels.newEmployee ]]</span>
            </button>
          </div>
        </div>

        <div v-if="$store.state.error" class="ds-alert ds-alert-danger mb-3 d-flex justify-content-between align-items-center">
          <span>[[ $store.state.error ]]</span>
          <button type="button" class="ds-close-btn" @click="$store.commit('SET_ERROR', null)">✕</button>
        </div>

        <!-- KPIs RH -->
        <div class="row g-2 g-md-3 mb-3">
          <div class="col-6 col-md-3">
            <div class="hr-kpi-card">
              <div class="hr-kpi-icon"><img :src="icon('groups', '#4f46e5')" alt="" width="20" height="20"></div>
              <div>
                <div class="hr-kpi-value">[[ $store.state.stats.active_employees ]]</div>
                <div class="hr-kpi-label">[[ labels.kpiEmployees ]]</div>
              </div>
            </div>
          </div>
          <div class="col-6 col-md-3">
            <div class="hr-kpi-card">
              <div class="hr-kpi-icon"><img :src="icon('description', '#10b981')" alt="" width="20" height="20"></div>
              <div>
                <div class="hr-kpi-value">[[ $store.state.stats.active_contracts ]]</div>
                <div class="hr-kpi-label">[[ labels.kpiContracts ]]</div>
              </div>
            </div>
          </div>
          <div class="col-6 col-md-3">
            <div class="hr-kpi-card">
              <div class="hr-kpi-icon"><img :src="icon('event_available', '#f59e0b')" alt="" width="20" height="20"></div>
              <div>
                <div class="hr-kpi-value">[[ $store.state.stats.pending_leaves ]]</div>
                <div class="hr-kpi-label">[[ labels.kpiPendingLeaves ]]</div>
              </div>
            </div>
          </div>
          <div class="col-6 col-md-3">
            <div class="hr-kpi-card">
              <div class="hr-kpi-icon"><img :src="icon('schedule', '#0ea5e9')" alt="" width="20" height="20"></div>
              <div>
                <div class="hr-kpi-value">[[ $store.state.stats.present_today ]]</div>
                <div class="hr-kpi-label">[[ labels.kpiPresentToday ]]</div>
              </div>
            </div>
          </div>
        </div>

        <!-- Onglets SPA -->
        <div class="hr-tabs mb-3">
          <button type="button" class="hr-tab" :class="{ active: $store.state.activeTab === 'employees' }" @click="goTab('employees')">[[ labels.tabEmployees ]]</button>
          <button type="button" class="hr-tab" :class="{ active: $store.state.activeTab === 'orgchart' }" @click="goTab('orgchart')">[[ labels.tabOrgchart ]]</button>
          <button type="button" class="hr-tab" :class="{ active: $store.state.activeTab === 'contracts' }" @click="goTab('contracts')">[[ labels.tabContracts ]]</button>
          <button type="button" class="hr-tab" :class="{ active: $store.state.activeTab === 'leaves' }" @click="goTab('leaves')">[[ labels.tabLeaves ]]</button>
          <button type="button" class="hr-tab" :class="{ active: $store.state.activeTab === 'attendance' }" @click="goTab('attendance')">[[ labels.tabAttendance ]]</button>
          <button type="button" class="hr-tab" :class="{ active: $store.state.activeTab === 'payroll' }" @click="goTab('payroll')">[[ labels.tabPayroll ]]</button>
        </div>

        <!-- VUE 1 : EMPLOYÉS -->
        <div v-if="$store.state.activeTab === 'employees'" class="ds-card p-3 p-md-4">
          <div class="row g-2 mb-3">
            <div class="col-12 col-md-5">
              <input type="search" class="ds-input w-100" :value="$store.state.search" :placeholder="labels.searchPlaceholder" @input="onSearchInput">
            </div>
            <div class="col-6 col-md-4">
              <select class="ds-select w-100" :value="$store.state.departmentFilter" @change="onDeptFilterChange">
                <option value="">[[ labels.allDepartments ]]</option>
                <option v-for="d in $store.state.departments" :key="d.id" :value="d.id">[[ d.name ]]</option>
              </select>
            </div>
            <div class="col-6 col-md-3">
              <select class="ds-select w-100" :value="$store.state.statusFilter" @change="onStatusFilterChange">
                <option value="">[[ labels.allStatuses ]]</option>
                <option value="active">Active</option>
                <option value="probation">Probation</option>
                <option value="on_leave">On leave</option>
                <option value="suspended">Suspended</option>
                <option value="terminated">Terminated</option>
              </select>
            </div>
          </div>

          <div v-if="$store.state.employees.length === 0" class="text-center py-4 text-muted">[[ labels.emptyData ]]</div>
          <div v-else class="table-responsive">
            <table class="ds-table w-100">
              <thead>
                <tr>
                  <th>[[ labels.colEmployee ]]</th>
                  <th>[[ labels.colDepartment ]]</th>
                  <th>[[ labels.colContact ]]</th>
                  <th>[[ labels.colStatus ]]</th>
                  <th class="text-end">[[ labels.colActions ]]</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="e in $store.state.employees" :key="e.id">
                  <td>
                    <div class="fw-semibold">[[ e.display_name ]]</div>
                    <div class="small text-muted">[[ e.employee_number ]]</div>
                  </td>
                  <td>
                    <div>[[ e.department_name || '—' ]]</div>
                    <div class="small text-muted">[[ e.job_title || '—' ]]</div>
                  </td>
                  <td class="small">
                    <div>[[ e.email || '—' ]]</div>
                    <div class="text-muted">[[ e.phone || '' ]]</div>
                  </td>
                  <td><span class="ds-badge" :class="badgeClass(e.status)">[[ e.status ]]</span></td>
                  <td class="text-end">
                    <button type="button" class="ds-btn ds-btn-secondary ds-btn-xs me-1" @click="editEmployee(e)">[[ labels.btnEdit ]]</button>
                    <button type="button" class="ds-btn ds-btn-danger ds-btn-xs" @click="deleteEmployee(e.id)">[[ labels.btnDelete ]]</button>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        <!-- VUE 2 : ORGANIGRAMME, DÉPARTEMENTS & POSTES -->
        <div v-if="$store.state.activeTab === 'orgchart'" class="row g-3">
          <div class="col-12 col-lg-4">
            <div class="ds-card p-3 mb-3">
              <h2 class="h6 fw-bold mb-2">[[ labels.deptNew ]]</h2>
              <div class="mb-2"><input type="text" class="ds-input w-100" v-model="deptForm.name" :placeholder="labels.fieldName"></div>
              <div class="mb-2"><input type="text" class="ds-input w-100" v-model="deptForm.code" :placeholder="labels.fieldCode"></div>
              <div class="mb-2">
                <select class="ds-select w-100" v-model="deptForm.parent_department_id">
                  <option value="">— Parent —</option>
                  <option v-for="d in $store.state.departments" :key="d.id" :value="d.id">[[ d.name ]]</option>
                </select>
              </div>
              <button type="button" class="ds-btn ds-btn-primary ds-btn-sm w-100" @click="submitDepartment">[[ labels.btnSave ]]</button>
            </div>
            <div class="ds-card p-3">
              <h2 class="h6 fw-bold mb-2">[[ labels.posNew ]]</h2>
              <div class="mb-2"><input type="text" class="ds-input w-100" v-model="posForm.title" :placeholder="labels.fieldPosition"></div>
              <div class="mb-2">
                <select class="ds-select w-100" v-model="posForm.department_id">
                  <option value="">— [[ labels.fieldDepartment ]] —</option>
                  <option v-for="d in $store.state.departments" :key="d.id" :value="d.id">[[ d.name ]]</option>
                </select>
              </div>
              <button type="button" class="ds-btn ds-btn-primary ds-btn-sm w-100" @click="submitPosition">[[ labels.btnSave ]]</button>
            </div>
          </div>
          <div class="col-12 col-lg-8">
            <div class="ds-card p-3 p-md-4">
              <h2 class="h6 fw-bold mb-3">[[ labels.tabOrgchart ]]</h2>
              <div v-if="!$store.state.orgchart.departments || $store.state.orgchart.departments.length === 0" class="text-muted small">[[ labels.emptyData ]]</div>
              <div v-else class="d-flex flex-column gap-2">
                <div v-for="dept in $store.state.orgchart.departments" :key="dept.id" class="hr-org-node">
                  <div class="d-flex justify-content-between align-items-center mb-1">
                    <strong>[[ dept.name ]] <span class="small text-muted">([[ dept.code ]])</span></strong>
                    <span class="ds-badge ds-badge-info">[[ (dept.employees || []).length ]]</span>
                  </div>
                  <div v-if="dept.employees && dept.employees.length" class="d-flex flex-wrap gap-1 mt-1">
                    <span v-for="em in dept.employees" :key="em.id" class="ds-badge ds-badge-neutral">[[ em.display_name ]]</span>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>

        <!-- VUE 3 : CONTRATS -->
        <div v-if="$store.state.activeTab === 'contracts'" class="row g-3">
          <div class="col-12 col-lg-4">
            <div class="ds-card p-3">
              <h2 class="h6 fw-bold mb-3">[[ labels.contractNew ]]</h2>
              <div class="mb-2">
                <label class="ds-label">[[ labels.colEmployee ]]</label>
                <select class="ds-select w-100" v-model="contractForm.employee_id">
                  <option value="">—</option>
                  <option v-for="e in $store.state.employees" :key="e.id" :value="e.id">[[ e.display_name ]]</option>
                </select>
              </div>
              <div class="row g-2 mb-2">
                <div class="col-6">
                  <label class="ds-label">[[ labels.fieldContractType ]]</label>
                  <select class="ds-select w-100" v-model="contractForm.contract_type">
                    <option value="cdi">CDI</option>
                    <option value="cdd">CDD</option>
                    <option value="internship">Stage</option>
                    <option value="freelance">Freelance</option>
                  </select>
                </div>
                <div class="col-6">
                  <label class="ds-label">[[ labels.fieldBaseSalary ]]</label>
                  <input type="number" class="ds-input w-100" v-model="contractForm.base_salary">
                </div>
              </div>
              <div class="row g-2 mb-3">
                <div class="col-6">
                  <label class="ds-label">[[ labels.fieldStartDate ]]</label>
                  <input type="date" class="ds-input w-100" v-model="contractForm.start_date">
                </div>
                <div class="col-6">
                  <label class="ds-label">[[ labels.fieldCurrency ]]</label>
                  <input type="text" class="ds-input w-100" v-model="contractForm.currency_code">
                </div>
              </div>
              <button type="button" class="ds-btn ds-btn-primary ds-btn-sm w-100" @click="submitContract">[[ labels.btnSave ]]</button>
            </div>
          </div>
          <div class="col-12 col-lg-8">
            <div class="ds-card p-3">
              <div v-if="$store.state.contracts.length === 0" class="text-center py-4 text-muted">[[ labels.emptyData ]]</div>
              <div v-else class="table-responsive">
                <table class="ds-table w-100">
                  <thead>
                    <tr>
                      <th>Réf.</th>
                      <th>[[ labels.colEmployee ]]</th>
                      <th>Type</th>
                      <th>[[ labels.fieldBaseSalary ]]</th>
                      <th>[[ labels.colStatus ]]</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr v-for="c in $store.state.contracts" :key="c.id">
                      <td class="fw-semibold">[[ c.reference ]]</td>
                      <td>[[ c.employee_name || c.employee_id ]]</td>
                      <td>[[ c.contract_type.toUpperCase() ]]</td>
                      <td>[[ c.base_salary ]] [[ c.currency_code ]]</td>
                      <td><span class="ds-badge" :class="badgeClass(c.status)">[[ c.status ]]</span></td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        </div>

        <!-- VUE 4 : CONGÉS & ABSENCES -->
        <div v-if="$store.state.activeTab === 'leaves'" class="row g-3">
          <div class="col-12 col-lg-4">
            <div class="ds-card p-3">
              <div class="d-flex justify-content-between align-items-center mb-2">
                <h2 class="h6 fw-bold mb-0">[[ labels.leaveNew ]]</h2>
                <button type="button" class="ds-btn ds-btn-secondary ds-btn-xs" @click="seedLeaveTypes">[[ labels.leaveSeed ]]</button>
              </div>
              <div class="mb-2">
                <label class="ds-label">[[ labels.colEmployee ]]</label>
                <select class="ds-select w-100" v-model="leaveForm.employee_id">
                  <option value="">—</option>
                  <option v-for="e in $store.state.employees" :key="e.id" :value="e.id">[[ e.display_name ]]</option>
                </select>
              </div>
              <div class="mb-2">
                <label class="ds-label">[[ labels.fieldLeaveType ]]</label>
                <select class="ds-select w-100" v-model="leaveForm.leave_type_id">
                  <option value="">—</option>
                  <option v-for="lt in $store.state.leaveTypes" :key="lt.id" :value="lt.id">[[ lt.name ]]</option>
                </select>
              </div>
              <div class="row g-2 mb-2">
                <div class="col-6"><input type="date" class="ds-input w-100" v-model="leaveForm.start_date"></div>
                <div class="col-6"><input type="date" class="ds-input w-100" v-model="leaveForm.end_date"></div>
              </div>
              <div class="mb-3"><input type="text" class="ds-input w-100" v-model="leaveForm.reason" :placeholder="labels.fieldReason"></div>
              <button type="button" class="ds-btn ds-btn-primary ds-btn-sm w-100" @click="submitLeaveRequest">[[ labels.btnSave ]]</button>
            </div>
          </div>
          <div class="col-12 col-lg-8">
            <div class="ds-card p-3">
              <div v-if="$store.state.leaveRequests.length === 0" class="text-center py-4 text-muted">[[ labels.emptyData ]]</div>
              <div v-else class="table-responsive">
                <table class="ds-table w-100">
                  <thead>
                    <tr>
                      <th>[[ labels.colEmployee ]]</th>
                      <th>[[ labels.fieldLeaveType ]]</th>
                      <th>Période</th>
                      <th>[[ labels.colStatus ]]</th>
                      <th class="text-end">[[ labels.colActions ]]</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr v-for="lr in $store.state.leaveRequests" :key="lr.id">
                      <td class="fw-semibold">[[ lr.employee_name || lr.employee_id ]]</td>
                      <td>[[ lr.leave_type_name || lr.leave_type_id ]]</td>
                      <td class="small">[[ lr.start_date ]] → [[ lr.end_date ]] ([[ lr.days_count ]] j)</td>
                      <td><span class="ds-badge" :class="badgeClass(lr.status)">[[ lr.status ]]</span></td>
                      <td class="text-end">
                        <button v-if="lr.status === 'pending'" type="button" class="ds-btn ds-btn-primary ds-btn-xs me-1" @click="decideLeave(lr.id, 'approved')">[[ labels.btnApprove ]]</button>
                        <button v-if="lr.status === 'pending'" type="button" class="ds-btn ds-btn-danger ds-btn-xs" @click="decideLeave(lr.id, 'rejected')">[[ labels.btnReject ]]</button>
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        </div>

        <!-- VUE 5 : POINTAGE -->
        <div v-if="$store.state.activeTab === 'attendance'" class="ds-card p-3 p-md-4">
          <div class="row g-2 align-items-end mb-3">
            <div class="col-12 col-md-5">
              <label class="ds-label">[[ labels.colEmployee ]]</label>
              <select class="ds-select w-100" v-model="attendanceEmpId">
                <option value="">—</option>
                <option v-for="e in $store.state.employees" :key="e.id" :value="e.id">[[ e.display_name ]]</option>
              </select>
            </div>
            <div class="col-6 col-md-3">
              <button type="button" class="ds-btn ds-btn-primary ds-btn-sm w-100" :disabled="!attendanceEmpId" @click="doCheckIn">[[ labels.btnCheckin ]]</button>
            </div>
            <div class="col-6 col-md-3">
              <button type="button" class="ds-btn ds-btn-secondary ds-btn-sm w-100" :disabled="!attendanceEmpId" @click="doCheckOut">[[ labels.btnCheckout ]]</button>
            </div>
          </div>
          <div v-if="$store.state.attendances.length === 0" class="text-center py-4 text-muted">[[ labels.emptyData ]]</div>
          <div v-else class="table-responsive">
            <table class="ds-table w-100">
              <thead>
                <tr>
                  <th>[[ labels.colEmployee ]]</th>
                  <th>Date</th>
                  <th>Entrée</th>
                  <th>Sortie</th>
                  <th>Heures</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="a in $store.state.attendances" :key="a.id">
                  <td class="fw-semibold">[[ a.employee_name || a.employee_id ]]</td>
                  <td>[[ a.work_date ]]</td>
                  <td class="small">[[ a.check_in ? a.check_in.slice(11, 16) : '—' ]]</td>
                  <td class="small">[[ a.check_out ? a.check_out.slice(11, 16) : '—' ]]</td>
                  <td>[[ a.worked_hours ]] h <span v-if="a.overtime_hours > 0" class="small text-muted">(+[[ a.overtime_hours ]] h)</span></td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        <!-- VUE 6 : PAIE & BULLETINS -->
        <div v-if="$store.state.activeTab === 'payroll'" class="row g-3">
          <div class="col-12 col-lg-4">
            <div class="ds-card p-3">
              <h2 class="h6 fw-bold mb-3">[[ labels.payrollNewRun ]]</h2>
              <div class="mb-2"><input type="text" class="ds-input w-100" v-model="payrollRunForm.name" :placeholder="labels.fieldName"></div>
              <div class="row g-2 mb-2">
                <div class="col-6"><input type="date" class="ds-input w-100" v-model="payrollRunForm.period_start"></div>
                <div class="col-6"><input type="date" class="ds-input w-100" v-model="payrollRunForm.period_end"></div>
              </div>
              <div class="mb-3"><input type="text" class="ds-input w-100" v-model="payrollRunForm.currency_code" :placeholder="labels.fieldCurrency"></div>
              <button type="button" class="ds-btn ds-btn-primary ds-btn-sm w-100" @click="submitPayrollRun">[[ labels.btnSave ]]</button>
            </div>
          </div>
          <div class="col-12 col-lg-8">
            <div class="ds-card p-3 mb-3">
              <div v-if="$store.state.payrollRuns.length === 0" class="text-center py-3 text-muted">[[ labels.emptyData ]]</div>
              <div v-else class="table-responsive">
                <table class="ds-table w-100">
                  <thead>
                    <tr>
                      <th>Cycle</th>
                      <th>Période</th>
                      <th>Net Total</th>
                      <th>[[ labels.colStatus ]]</th>
                      <th class="text-end">[[ labels.colActions ]]</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr v-for="r in $store.state.payrollRuns" :key="r.id">
                      <td class="fw-semibold">[[ r.name ]]</td>
                      <td class="small">[[ r.period_start ]] → [[ r.period_end ]]</td>
                      <td>[[ r.total_net ]] [[ r.currency_code ]] ([[ r.payslip_count ]])</td>
                      <td><span class="ds-badge" :class="badgeClass(r.status)">[[ r.status ]]</span></td>
                      <td class="text-end">
                        <button type="button" class="ds-btn ds-btn-secondary ds-btn-xs me-1" @click="generateRun(r.id)">[[ labels.payrollGenerate ]]</button>
                        <button v-if="r.status === 'draft'" type="button" class="ds-btn ds-btn-primary ds-btn-xs" @click="setRunStatus(r.id, 'paid')">[[ labels.payrollPay ]]</button>
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>
            <div class="ds-card p-3">
              <h3 class="h6 fw-bold mb-2">Bulletins de paie</h3>
              <div v-if="$store.state.payslips.length === 0" class="text-muted small">[[ labels.emptyData ]]</div>
              <div v-else class="table-responsive">
                <table class="ds-table w-100">
                  <thead>
                    <tr>
                      <th>Réf.</th>
                      <th>[[ labels.colEmployee ]]</th>
                      <th>Brut</th>
                      <th>Net</th>
                      <th>[[ labels.colStatus ]]</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr v-for="s in $store.state.payslips" :key="s.id">
                      <td class="small fw-semibold">[[ s.reference ]]</td>
                      <td>[[ s.employee_name || s.employee_id ]]</td>
                      <td>[[ s.gross_salary ]]</td>
                      <td class="fw-semibold">[[ s.net_salary ]] [[ s.currency_code ]]</td>
                      <td><span class="ds-badge" :class="badgeClass(s.status)">[[ s.status ]]</span></td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        </div>

        <!-- MODALE EMPLOYÉ -->
        <div v-if="empModalOpen" class="hr-modal-backdrop" @click.self="empModalOpen = false">
          <div class="ds-card p-3 p-md-4 hr-modal-card">
            <h2 class="h6 fw-bold mb-3">[[ labels.newEmployee ]]</h2>
            <div class="row g-2 mb-2">
              <div class="col-12 col-sm-6">
                <label class="ds-label">[[ labels.fieldFirstName ]] *</label>
                <input type="text" class="ds-input w-100" v-model="empForm.first_name">
              </div>
              <div class="col-12 col-sm-6">
                <label class="ds-label">[[ labels.fieldLastName ]] *</label>
                <input type="text" class="ds-input w-100" v-model="empForm.last_name">
              </div>
            </div>
            <div class="row g-2 mb-2">
              <div class="col-12 col-sm-6">
                <label class="ds-label">[[ labels.fieldEmail ]]</label>
                <input type="email" class="ds-input w-100" v-model="empForm.email">
              </div>
              <div class="col-12 col-sm-6">
                <label class="ds-label">[[ labels.fieldPhone ]]</label>
                <input type="text" class="ds-input w-100" v-model="empForm.phone">
              </div>
            </div>
            <div class="row g-2 mb-3">
              <div class="col-12 col-sm-6">
                <label class="ds-label">[[ labels.fieldDepartment ]]</label>
                <select class="ds-select w-100" v-model="empForm.department_id">
                  <option value="">—</option>
                  <option v-for="d in $store.state.departments" :key="d.id" :value="d.id">[[ d.name ]]</option>
                </select>
              </div>
              <div class="col-12 col-sm-6">
                <label class="ds-label">[[ labels.fieldPosition ]]</label>
                <select class="ds-select w-100" v-model="empForm.job_position_id">
                  <option value="">—</option>
                  <option v-for="p in $store.state.positions" :key="p.id" :value="p.id">[[ p.title ]]</option>
                </select>
              </div>
            </div>
            <div class="d-flex justify-content-end gap-2">
              <button type="button" class="ds-btn ds-btn-secondary ds-btn-sm" @click="empModalOpen = false">[[ labels.btnCancel ]]</button>
              <button type="button" class="ds-btn ds-btn-primary ds-btn-sm" :disabled="$store.state.saving" @click="submitEmployee">[[ labels.btnSave ]]</button>
            </div>
          </div>
        </div>
      </div>
    `,
    methods: {
      icon(name: string, fill?: string) {
        return iconUrl(name, fill);
      },
      badgeClass(st: string) {
        if (['active', 'approved', 'paid', 'validated', 'confirmed', 'present'].includes(st)) return 'ds-badge-success';
        if (['pending', 'probation', 'draft', 'on_leave'].includes(st)) return 'ds-badge-warning';
        return 'ds-badge-danger';
      },
      goTab(tab: string) {
        this.$store.commit('SET_TAB', tab);
        this.$store.dispatch('fetchAll');
        try {
          this.$router.push(`/${tab}`);
        } catch (_e) {}
      },
      openNewEmployee() {
        this.empForm = {
          id: null,
          first_name: '',
          last_name: '',
          email: '',
          phone: '',
          department_id: '',
          job_position_id: '',
          manager_id: '',
          hire_date: todayIso(),
          status: 'active',
          employment_type: 'full_time',
        };
        this.empModalOpen = true;
      },
      editEmployee(e: any) {
        this.empForm = {
          id: e.id,
          first_name: e.first_name || '',
          last_name: e.last_name || '',
          email: e.email || '',
          phone: e.phone || '',
          department_id: e.department_id || '',
          job_position_id: e.job_position_id || '',
          manager_id: e.manager_id || '',
          hire_date: e.hire_date || todayIso(),
          status: e.status || 'active',
          employment_type: e.employment_type || 'full_time',
        };
        this.empModalOpen = true;
      },
      async submitEmployee() {
        const isEdit = Boolean(this.empForm.id);
        const ok = await this.$store.dispatch('mutate', {
          method: isEdit ? 'PUT' : 'POST',
          path: isEdit ? `/employees/${encodeURIComponent(this.empForm.id)}` : '/employees',
          body: { ...this.empForm },
          successMessage: this.labels.savedSuccess,
        });
        if (ok) this.empModalOpen = false;
      },
      async deleteEmployee(id: string) {
        if (!window.confirm(this.labels.confirmDelete)) return;
        await this.$store.dispatch('mutate', {
          method: 'DELETE',
          path: `/employees/${encodeURIComponent(id)}`,
          successMessage: this.labels.deletedSuccess,
        });
      },
      onSearchInput(e: any) {
        this.$store.commit('SET_SEARCH', e.target.value);
        clearTimeout(searchTimer);
        searchTimer = setTimeout(() => this.$store.dispatch('fetchAll'), 250);
      },
      onDeptFilterChange(e: any) {
        this.$store.commit('SET_DEPARTMENT_FILTER', e.target.value);
        this.$store.dispatch('fetchAll');
      },
      onStatusFilterChange(e: any) {
        this.$store.commit('SET_STATUS_FILTER', e.target.value);
        this.$store.dispatch('fetchAll');
      },
      async submitDepartment() {
        const ok = await this.$store.dispatch('mutate', {
          method: 'POST',
          path: '/departments',
          body: { ...this.deptForm },
          successMessage: this.labels.savedSuccess,
        });
        if (ok) this.deptForm = { id: null, code: '', name: '', parent_department_id: '' };
      },
      async submitPosition() {
        const ok = await this.$store.dispatch('mutate', {
          method: 'POST',
          path: '/positions',
          body: { ...this.posForm },
          successMessage: this.labels.savedSuccess,
        });
        if (ok) this.posForm = { id: null, code: '', title: '', department_id: '', min_salary: '', max_salary: '' };
      },
      async submitContract() {
        await this.$store.dispatch('mutate', {
          method: 'POST',
          path: '/contracts',
          body: { ...this.contractForm },
          successMessage: this.labels.savedSuccess,
        });
      },
      async seedLeaveTypes() {
        await this.$store.dispatch('mutate', {
          method: 'POST',
          path: '/leave-types/seed',
          body: {},
          successMessage: this.labels.savedSuccess,
        });
      },
      async submitLeaveRequest() {
        await this.$store.dispatch('mutate', {
          method: 'POST',
          path: '/leave-requests',
          body: { ...this.leaveForm },
          successMessage: this.labels.savedSuccess,
        });
      },
      async decideLeave(id: string, decision: string) {
        await this.$store.dispatch('mutate', {
          method: 'POST',
          path: '/leave-requests/decide',
          body: { request_id: id, decision },
          successMessage: this.labels.savedSuccess,
        });
      },
      async doCheckIn() {
        await this.$store.dispatch('mutate', {
          method: 'POST',
          path: '/attendances/check-in',
          body: { employee_id: this.attendanceEmpId },
          successMessage: this.labels.savedSuccess,
        });
      },
      async doCheckOut() {
        await this.$store.dispatch('mutate', {
          method: 'POST',
          path: '/attendances/check-out',
          body: { employee_id: this.attendanceEmpId },
          successMessage: this.labels.savedSuccess,
        });
      },
      async submitPayrollRun() {
        await this.$store.dispatch('mutate', {
          method: 'POST',
          path: '/payroll/runs',
          body: { ...this.payrollRunForm },
          successMessage: this.labels.savedSuccess,
        });
      },
      async generateRun(runId: string) {
        await this.$store.dispatch('mutate', {
          method: 'POST',
          path: '/payroll/runs/generate',
          body: { run_id: runId },
          successMessage: this.labels.savedSuccess,
        });
      },
      async setRunStatus(runId: string, status: string) {
        await this.$store.dispatch('mutate', {
          method: 'POST',
          path: '/payroll/runs/status',
          body: { run_id: runId, status },
          successMessage: this.labels.savedSuccess,
        });
      },
      syncFromHash() {
        const hash = (window.location.hash || '#/employees').replace(/^#\/?/, '');
        const tab = hash.split('/').filter(Boolean)[0] || 'employees';
        this.$store.commit('SET_TAB', tab);
        this.$store.dispatch('fetchAll');
      },
    },
    mounted() {
      this.syncFromHash();
      window.addEventListener('hashchange', () => this.syncFromHash());
    },
  });

  app.use(store);
  app.use(router);
  app.mount('#melodi-hr-app');
}

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', mountHRSpa);
} else {
  mountHRSpa();
}
