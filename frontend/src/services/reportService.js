import apiClient from './apiClient';
import { downloadAuthenticatedBlob } from './masterService';

function toQuery(params) {
  const sp = new URLSearchParams();
  Object.entries(params || {}).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== '') {
      sp.set(k, String(v));
    }
  });
  return sp.toString();
}

export const reportService = {
  getMetadata: async () => (await apiClient.get('/reports/meta')).data,
  getReport: async (reportType, params) =>
    (await apiClient.get(`/reports/${reportType}`, { params })).data,
  exportReport: (reportType, format, params) => {
    const qs = toQuery({ ...params, format });
    return downloadAuthenticatedBlob(
      `/reports/${reportType}/export?${qs}`,
      `${reportType}_report.${format}`
    );
  },
};
