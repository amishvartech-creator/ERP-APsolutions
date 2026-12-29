import apiClient from './apiClient';
import { downloadAuthenticatedBlob } from './masterService';

export const expenseService = {
  listCategories: async () => (await apiClient.get('/expenses/categories')).data,
  createCategory: async (payload) => (await apiClient.post('/expenses/categories', payload)).data,

  listExpenses: async (params) => (await apiClient.get('/expenses', { params })).data,
  createExpense: async (payload) => (await apiClient.post('/expenses', payload)).data,
  approveExpense: async (id, approve = true) =>
    (await apiClient.post(`/expenses/${id}/approve`, { approve })).data,
  payExpense: async (id, payload = {}) => (await apiClient.post(`/expenses/${id}/pay`, payload)).data,
  deleteExpense: async (id) => (await apiClient.delete(`/expenses/${id}`)).data,
  uploadAttachment: async (id, file) => {
    const fd = new FormData();
    fd.append('file', file);
    return (
      await apiClient.post(`/expenses/${id}/attachment`, fd, {
        headers: { 'Content-Type': 'multipart/form-data' },
      })
    ).data;
  },
  generateRecurring: async (as_of_date) =>
    (await apiClient.post('/expenses/recurring/generate', null, { params: { as_of_date } })).data,
  getReports: async (start_date, end_date) =>
    (await apiClient.get('/expenses/reports', { params: { start_date, end_date } })).data,
  exportExcel: () => downloadAuthenticatedBlob('/expenses/export', 'expenses.xlsx'),
};
