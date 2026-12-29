import apiClient from './apiClient';
import { downloadAuthenticatedBlob } from './masterService';

export const notificationService = {
  list: async (params) => (await apiClient.get('/notifications', { params })).data,
  scanLive: async () => (await apiClient.post('/notifications/scan')).data,
  createSystemAlert: async (payload) => (await apiClient.post('/notifications', payload)).data,
  toggleRead: async (id, is_read) =>
    (await apiClient.post(`/notifications/${id}/read`, { is_read })).data,
  markAllRead: async () => (await apiClient.post('/notifications/read-all')).data,
  remove: async (id) => (await apiClient.delete(`/notifications/${id}`)).data,
};

export const settingsService = {
  getAll: async () => (await apiClient.get('/settings')).data,
  saveGroup: async (group, values) =>
    (await apiClient.put(`/settings/${group}`, { values })).data,

  listFinancialYears: async () => (await apiClient.get('/settings/financial-years')).data,
  createFinancialYear: async (payload) =>
    (await apiClient.post('/settings/financial-years', payload)).data,
  activateFinancialYear: async (id) =>
    (await apiClient.post(`/settings/financial-years/${id}/activate`)).data,
  closeFinancialYear: async (id) =>
    (await apiClient.post(`/settings/financial-years/${id}/close`)).data,

  listSequences: async () => (await apiClient.get('/settings/sequences')).data,
  updateSequence: async (id, payload) =>
    (await apiClient.put(`/settings/sequences/${id}`, payload)).data,

  listBackups: async () => (await apiClient.get('/settings/backups')).data,
  createBackup: async (notes) => (await apiClient.post('/settings/backups', { notes })).data,
  downloadBackup: (id, filename) =>
    downloadAuthenticatedBlob(`/settings/backups/${id}/download`, filename || `backup-${id}.json`),

  listAuditLogs: async (params) => (await apiClient.get('/settings/audit-logs', { params })).data,
  listLoginActivities: async () => (await apiClient.get('/settings/login-activities')).data,
};
