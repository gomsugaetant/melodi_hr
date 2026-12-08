// @ts-nocheck
import { MelodiRouter } from '/static/base/melodiJS/index.js';

const EmptyView = { template: '<div></div>' };

export const router = new MelodiRouter({
  mode: 'hash',
  routes: [
    { path: '/', name: 'hr-root', component: EmptyView },
    { path: '/employees', name: 'hr-employees', component: EmptyView },
    { path: '/orgchart', name: 'hr-orgchart', component: EmptyView },
    { path: '/contracts', name: 'hr-contracts', component: EmptyView },
    { path: '/leaves', name: 'hr-leaves', component: EmptyView },
    { path: '/attendance', name: 'hr-attendance', component: EmptyView },
    { path: '/payroll', name: 'hr-payroll', component: EmptyView },
    { path: '*', name: 'hr-fallback', component: EmptyView },
  ],
});
