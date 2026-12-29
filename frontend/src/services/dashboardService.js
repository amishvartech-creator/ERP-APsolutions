import apiClient from './apiClient';

export const dashboardService = {
  async getDashboard({ range = 'this_month', start_date, end_date } = {}) {
    const params = { range };
    if (range === 'custom' && start_date && end_date) {
      params.start_date = start_date;
      params.end_date = end_date;
    }
    const { data } = await apiClient.get('/dashboard', { params });
    return data;
  },
  async globalSearch(q) {
    const { data } = await apiClient.get('/dashboard/search', { params: { q } });
    return data;
  },
};
