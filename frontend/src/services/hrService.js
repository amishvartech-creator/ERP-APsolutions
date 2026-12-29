import apiClient from './apiClient';
import { downloadAuthenticatedBlob } from './masterService';

export const hrService = {
  listDepartments: async () => (await apiClient.get('/employees/departments')).data,
  createDepartment: async (payload) => (await apiClient.post('/employees/departments', payload)).data,
  updateDepartment: async (id, payload) =>
    (await apiClient.put(`/employees/departments/${id}`, payload)).data,
  deleteDepartment: async (id) => (await apiClient.delete(`/employees/departments/${id}`)).data,

  listDesignations: async () => (await apiClient.get('/employees/designations')).data,
  createDesignation: async (payload) => (await apiClient.post('/employees/designations', payload)).data,
  updateDesignation: async (id, payload) =>
    (await apiClient.put(`/employees/designations/${id}`, payload)).data,
  deleteDesignation: async (id) => (await apiClient.delete(`/employees/designations/${id}`)).data,

  listShifts: async () => (await apiClient.get('/employees/shifts')).data,
  createShift: async (payload) => (await apiClient.post('/employees/shifts', payload)).data,
  updateShift: async (id, payload) => (await apiClient.put(`/employees/shifts/${id}`, payload)).data,

  listEmployees: async (params) => (await apiClient.get('/employees', { params })).data,
  createEmployee: async (payload) => (await apiClient.post('/employees', payload)).data,
  updateEmployee: async (id, payload) => (await apiClient.put(`/employees/${id}`, payload)).data,
  deleteEmployee: async (id) => (await apiClient.delete(`/employees/${id}`)).data,
  exportEmployeesExcel: () => downloadAuthenticatedBlob('/employees/export', 'employees.xlsx'),

  listAttendance: async (params) => (await apiClient.get('/employees/attendance', { params })).data,
  markAttendance: async (payload) => (await apiClient.post('/employees/attendance', payload)).data,
  markBulkAttendance: async (records) =>
    (await apiClient.post('/employees/attendance/bulk', { records })).data,

  listLeaves: async (params) => (await apiClient.get('/employees/leaves', { params })).data,
  createLeave: async (payload) => (await apiClient.post('/employees/leaves', payload)).data,
  decideLeave: async (id, approve, rejection_reason = null) =>
    (await apiClient.post(`/employees/leaves/${id}/decision`, { approve, rejection_reason })).data,

  listPerformance: async (params) => (await apiClient.get('/employees/performance', { params })).data,
  createPerformance: async (payload) => (await apiClient.post('/employees/performance', payload)).data,

  getHrReports: async (month, year) =>
    (await apiClient.get('/employees/reports', { params: { month, year } })).data,
};

export const payrollService = {
  listStructures: async (params) => (await apiClient.get('/payroll/structures', { params })).data,
  saveStructure: async (payload) => (await apiClient.post('/payroll/structures', payload)).data,

  listPayroll: async (params) => (await apiClient.get('/payroll', { params })).data,
  processPayroll: async (payload) => (await apiClient.post('/payroll/process', payload)).data,
  approvePayroll: async (id) => (await apiClient.post(`/payroll/${id}/approve`)).data,
  payPayroll: async (id, payload = {}) => (await apiClient.post(`/payroll/${id}/pay`, payload)).data,
  deletePayroll: async (id) => (await apiClient.delete(`/payroll/${id}`)).data,

  downloadPayslipPdf: (id, payrollNumber) =>
    downloadAuthenticatedBlob(`/payroll/${id}/payslip`, `${payrollNumber || `payslip-${id}`}.pdf`),
  getReports: async (params) => (await apiClient.get('/payroll/reports', { params })).data,
  exportExcel: (params) => {
    const q = new URLSearchParams(
      Object.entries(params || {}).filter(([, v]) => v !== undefined && v !== null && v !== '')
    ).toString();
    return downloadAuthenticatedBlob(`/payroll/export${q ? `?${q}` : ''}`, 'payroll_register.xlsx');
  },
};
