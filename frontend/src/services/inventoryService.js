import apiClient from './apiClient';
import { downloadAuthenticatedBlob } from './masterService';

export const inventoryService = {
  listWarehouses: async () => (await apiClient.get('/inventory/warehouses')).data,
  createWarehouse: async (payload) => (await apiClient.post('/inventory/warehouses', payload)).data,
  updateWarehouse: async (id, payload) =>
    (await apiClient.put(`/inventory/warehouses/${id}`, payload)).data,
  deleteWarehouse: async (id) => (await apiClient.delete(`/inventory/warehouses/${id}`)).data,

  listStocks: async (params) => (await apiClient.get('/inventory/stocks', { params })).data,
  getValuation: async (params) => (await apiClient.get('/inventory/valuation', { params })).data,
  exportValuationExcel: () =>
    downloadAuthenticatedBlob('/inventory/valuation/export', 'inventory_valuation.xlsx'),
  getLowStock: async () => (await apiClient.get('/inventory/low-stock')).data,

  stockIn: async (payload) => (await apiClient.post('/inventory/stock-in', payload)).data,
  stockOut: async (payload) => (await apiClient.post('/inventory/stock-out', payload)).data,

  listTransfers: async () => (await apiClient.get('/inventory/transfers')).data,
  createTransfer: async (payload) => (await apiClient.post('/inventory/transfers', payload)).data,

  listAdjustments: async () => (await apiClient.get('/inventory/adjustments')).data,
  createAdjustment: async (payload) => (await apiClient.post('/inventory/adjustments', payload)).data,

  listBatches: async (params) => (await apiClient.get('/inventory/batches', { params })).data,
  listHistory: async (params) => (await apiClient.get('/inventory/history', { params })).data,
  exportHistoryExcel: () =>
    downloadAuthenticatedBlob('/inventory/history/export', 'inventory_history.xlsx'),
};
