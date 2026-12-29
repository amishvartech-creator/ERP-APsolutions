import apiClient from './apiClient';
import { downloadAuthenticatedBlob } from './masterService';

export const reportService = {
  getMetadata: async () => (await apiClient.get('/reports/meta')).data,
  getReport: async (reportType, params) =>
    (await apiClient.get(`/reports/${reportType}`, { params })).data,
  exportReport: (reportType, format, params) => {
    const clean = Object.fromEntries(
      Object.entries({ ...params, format }).filter(
        ([, v]) => v !== undefined && v !== null && v !== ''
      )
    );
    return downloadAuthenticatedBlob(
      `/reports/${reportType}/export`,
      `${reportType}_report.${format}`,
      clean
    );
  },
};
