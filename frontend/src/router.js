import { createRouter, createWebHistory } from 'vue-router'

const routes = [
  { path: '/', redirect: '/dashboard' },
  { path: '/dashboard', name: 'Dashboard', component: () => import('./pages/Dashboard.vue') },
  { path: '/properties', name: 'Properties', component: () => import('./pages/Properties.vue') },
  { path: '/properties/:name', name: 'Property', component: () => import('./pages/Property.vue'), props: true },
  { path: '/inbox', name: 'Inbox', component: () => import('./pages/Inbox.vue') },
  { path: '/groups', name: 'Groups', component: () => import('./pages/Groups.vue') },
  { path: '/runs', name: 'Runs', component: () => import('./pages/Runs.vue') },
  { path: '/report-types', name: 'ReportTypes', component: () => import('./pages/ReportTypes.vue') },
  { path: '/settings', name: 'Settings', component: () => import('./pages/Settings.vue') },
  { path: '/help', name: 'Help', component: () => import('./pages/Help.vue') },
]

export default createRouter({ history: createWebHistory('/lens'), routes })
