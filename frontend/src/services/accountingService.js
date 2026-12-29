import apiClient from './apiClient';
import { downloadAuthenticatedBlob } from './masterService';

export const accountingService = {
  listAccounts: async (params) => (await apiClient.get('/accounting/accounts', { params })).data,
  createAccount: async (payload) => (await apiClient.post('/accounting/accounts', payload)).data,
  updateAccount: async (id, payload) =>
    (await apiClient.put(`/accounting/accounts/${id}`, payload)).data,

  listJournals: async (params) => (await apiClient.get('/accounting/journals', { params })).data,
  createVoucher: async (payload) => (await apiClient.post('/accounting/journals', payload)).data,
  reverseJournal: async (id) => (await apiClient.post(`/accounting/journals/${id}/reverse`)).data,

  getGeneralLedger: async (params) =>
    (await apiClient.get('/accounting/general-ledger', { params })).data,
  getCashBook: async (params) => (await apiClient.get('/accounting/cash-book', { params })).data,
  getBankBook: async (params) => (await apiClient.get('/accounting/bank-book', { params })).data,
  getArAp: async () => (await apiClient.get('/accounting/receivables-payables')).data,

  getBankReconciliation: async () =>
    (await apiClient.get('/accounting/bank-reconciliation')).data,
  submitBankReconciliation: async (payload) =>
    (await apiClient.post('/accounting/bank-reconciliation', payload)).data,

  getTrialBalance: async (as_of_date) =>
    (await apiClient.get('/accounting/reports/trial-balance', { params: { as_of_date } })).data,
  exportTrialBalanceExcel: (as_of_date) =>
    downloadAuthenticatedBlob(
      `/accounting/reports/trial-balance/export?as_of_date=${as_of_date}`,
      `trial_balance_${as_of_date}.xlsx`
    ),
  getProfitLoss: async (start_date, end_date) =>
    (await apiClient.get('/accounting/reports/profit-loss', { params: { start_date, end_date } })).data,
  getBalanceSheet: async (as_of_date) =>
    (await apiClient.get('/accounting/reports/balance-sheet', { params: { as_of_date } })).data,
  getCashFlow: async (start_date, end_date) =>
    (await apiClient.get('/accounting/reports/cash-flow', { params: { start_date, end_date } })).data,
};
