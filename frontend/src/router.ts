import { createRouter, createWebHistory } from 'vue-router'

export default createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'workbench', component: () => import('./views/WorkbenchView.vue') },
    { path: '/organization', name: 'organization-consultation', component: () => import('./views/OrganizationConsultationView.vue') },
    { path: '/process', name: 'process-consultation', component: () => import('./views/ProcessConsultationView.vue') },
    { path: '/swimlanes', name: 'swimlane-search', component: () => import('./views/SwimlaneSearchView.vue') },
    { path: '/graph', name: 'graph', component: () => import('./views/EvidenceGraphView.vue') },
    { path: '/mappings', name: 'mappings', component: () => import('./views/MappingReviewView.vue') },
    { path: '/imports', name: 'imports', component: () => import('./views/ImportView.vue') },
  ],
})
