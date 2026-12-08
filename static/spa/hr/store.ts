// @ts-nocheck
import { MelodiStore } from '/static/base/melodiJS/index.js';

const API_BASE = '/api/melodi_hr';

function unwrapData(res: any, fallback: any = []): any {
  if (!res) return fallback;
  if (typeof res === 'object' && 'data' in res && res.data !== undefined) return res.data;
  return res;
}

function extractError(err: any, fallback: string): string {
  return err?.data?.error?.message || err?.response?.error?.message || err?.message || fallback;
}

export const store = new MelodiStore({
  state: {
    activeTab: 'employees', // employees | orgchart | contracts | leaves | attendance | payroll
    stats: {
      total_employees: 0,
      active_employees: 0,
      departments: 0,
      active_contracts: 0,
      pending_leaves: 0,
      present_today: 0,
      payroll_runs: 0,
    },
    employees: [] as any[],
    departments: [] as any[],
    positions: [] as any[],
    orgchart: { departments: [], unassigned_employees: [], total_employees: 0 },
    contracts: [] as any[],
    leaveTypes: [] as any[],
    leaveRequests: [] as any[],
    attendances: [] as any[],
    payrollRuns: [] as any[],
    payslips: [] as any[],
    search: '',
    departmentFilter: '',
    statusFilter: '',
    loading: false,
    saving: false,
    error: null as string | null,
  },

  mutations: {
    SET_TAB(state, tab: string) {
      const valid = ['employees', 'orgchart', 'contracts', 'leaves', 'attendance', 'payroll'];
      state.activeTab = valid.includes(tab) ? tab : 'employees';
    },
    SET_STATS(state, stats: any) {
      state.stats = { ...state.stats, ...(stats || {}) };
    },
    SET_EMPLOYEES(state, items: any[]) {
      state.employees = Array.isArray(items) ? items : [];
    },
    SET_DEPARTMENTS(state, items: any[]) {
      state.departments = Array.isArray(items) ? items : [];
    },
    SET_POSITIONS(state, items: any[]) {
      state.positions = Array.isArray(items) ? items : [];
    },
    SET_ORGCHART(state, data: any) {
      state.orgchart = data || { departments: [], unassigned_employees: [], total_employees: 0 };
    },
    SET_CONTRACTS(state, items: any[]) {
      state.contracts = Array.isArray(items) ? items : [];
    },
    SET_LEAVE_TYPES(state, items: any[]) {
      state.leaveTypes = Array.isArray(items) ? items : [];
    },
    SET_LEAVE_REQUESTS(state, items: any[]) {
      state.leaveRequests = Array.isArray(items) ? items : [];
    },
    SET_ATTENDANCES(state, items: any[]) {
      state.attendances = Array.isArray(items) ? items : [];
    },
    SET_PAYROLL_RUNS(state, items: any[]) {
      state.payrollRuns = Array.isArray(items) ? items : [];
    },
    SET_PAYSLIPS(state, items: any[]) {
      state.payslips = Array.isArray(items) ? items : [];
    },
    SET_SEARCH(state, val: string) {
      state.search = val || '';
    },
    SET_DEPARTMENT_FILTER(state, val: string) {
      state.departmentFilter = val || '';
    },
    SET_STATUS_FILTER(state, val: string) {
      state.statusFilter = val || '';
    },
    SET_LOADING(state, flag: boolean) {
      state.loading = Boolean(flag);
    },
    SET_SAVING(state, flag: boolean) {
      state.saving = Boolean(flag);
    },
    SET_ERROR(state, err: string | null) {
      state.error = err;
    },
  },

  actions: {
    async fetchAll({ state, commit }: any) {
      const api = (window as any).melodi?.api;
      if (!api) return;
      commit('SET_LOADING', true);
      commit('SET_ERROR', null);
      try {
        const empParams = new URLSearchParams({ limit: '200' });
        if (state.search.trim()) empParams.set('search', state.search.trim());
        if (state.departmentFilter) empParams.set('department_id', state.departmentFilter);
        if (state.statusFilter) empParams.set('status', state.statusFilter);

        const [statsRes, empRes, deptRes, posRes] = await Promise.all([
          api.get(`${API_BASE}/stats`, { notifyOnError: false }),
          api.get(`${API_BASE}/employees?${empParams.toString()}`, { notifyOnError: false }),
          api.get(`${API_BASE}/departments`, { notifyOnError: false }),
          api.get(`${API_BASE}/positions`, { notifyOnError: false }),
        ]);

        commit('SET_STATS', unwrapData(statsRes, {}));
        commit('SET_EMPLOYEES', unwrapData(empRes, []));
        commit('SET_DEPARTMENTS', unwrapData(deptRes, []));
        commit('SET_POSITIONS', unwrapData(posRes, []));

        if (state.activeTab === 'orgchart') {
          const orgRes = await api.get(`${API_BASE}/orgchart`, { notifyOnError: false });
          commit('SET_ORGCHART', unwrapData(orgRes, {}));
        } else if (state.activeTab === 'contracts') {
          const cRes = await api.get(`${API_BASE}/contracts?limit=200`, { notifyOnError: false });
          commit('SET_CONTRACTS', unwrapData(cRes, []));
        } else if (state.activeTab === 'leaves') {
          const [ltRes, lrRes] = await Promise.all([
            api.get(`${API_BASE}/leave-types`, { notifyOnError: false }),
            api.get(`${API_BASE}/leave-requests?limit=200`, { notifyOnError: false }),
          ]);
          commit('SET_LEAVE_TYPES', unwrapData(ltRes, []));
          commit('SET_LEAVE_REQUESTS', unwrapData(lrRes, []));
        } else if (state.activeTab === 'attendance') {
          const aRes = await api.get(`${API_BASE}/attendances?limit=200`, { notifyOnError: false });
          commit('SET_ATTENDANCES', unwrapData(aRes, []));
        } else if (state.activeTab === 'payroll') {
          const [runsRes, slipsRes] = await Promise.all([
            api.get(`${API_BASE}/payroll/runs`, { notifyOnError: false }),
            api.get(`${API_BASE}/payroll/payslips?limit=200`, { notifyOnError: false }),
          ]);
          commit('SET_PAYROLL_RUNS', unwrapData(runsRes, []));
          commit('SET_PAYSLIPS', unwrapData(slipsRes, []));
        }
      } catch (err: any) {
        commit('SET_ERROR', extractError(err, 'Erreur lors du chargement RH.'));
      } finally {
        commit('SET_LOADING', false);
      }
    },

    async mutate({ commit, dispatch }: any, { method, path, body, successMessage }: any) {
      const api = (window as any).melodi?.api;
      if (!api) return null;
      commit('SET_SAVING', true);
      commit('SET_ERROR', null);
      try {
        const opts = successMessage ? { notifyOnSuccess: successMessage } : {};
        let res: any;
        if (method === 'DELETE') {
          res = await api.delete(`${API_BASE}${path}`, opts);
        } else if (method === 'PUT') {
          res = await api.put(`${API_BASE}${path}`, body || {}, opts);
        } else {
          res = await api.post(`${API_BASE}${path}`, body || {}, opts);
        }
        await dispatch('fetchAll');
        return unwrapData(res, true);
      } catch (err: any) {
        commit('SET_ERROR', extractError(err, 'Opération impossible.'));
        return null;
      } finally {
        commit('SET_SAVING', false);
      }
    },
  },
});
