import apiClient from './apiClient';

export const purchaseService = {
  listRequisitions: async () => (await apiClient.get('/purchases/requisitions')).data,
  createRequisition: async (payload) =>
    (await apiClient.post('/purchases/requisitions', payload)).data,
  approveRequisition: async (id) =>
    (await apiClient.post(`/purchases/requisitions/${id}/approve`)).data,

  listOrders: async (params) => (await apiClient.get('/purchases/orders', { params })).data,
  createOrder: async (payload) => (await apiClient.post('/purchases/orders', payload)).data,
  approveOrder: async (id) => (await apiClient.post(`/purchases/orders/${id}/approve`)).data,

  listGrns: async () => (await apiClient.get('/purchases/grns')).data,
  createGrn: async (payload) => (await apiClient.post('/purchases/grns', payload)).data,

  listInvoices: async () => (await apiClient.get('/purchases/invoices')).data,
  createInvoice: async (payload) => (await apiClient.post('/purchases/invoices', payload)).data,

  listReturns: async () => (await apiClient.get('/purchases/returns')).data,
  createReturn: async (payload) => (await apiClient.post('/purchases/returns', payload)).data,

  listPayments: async () => (await apiClient.get('/purchases/payments')).data,
  createPayment: async (payload) => (await apiClient.post('/purchases/payments', payload)).data,
};

export const salesService = {
  listQuotations: async () => (await apiClient.get('/sales/quotations')).data,
  createQuotation: async (payload) => (await apiClient.post('/sales/quotations', payload)).data,

  listOrders: async () => (await apiClient.get('/sales/orders')).data,
  createOrder: async (payload) => (await apiClient.post('/sales/orders', payload)).data,
  confirmOrder: async (id) => (await apiClient.post(`/sales/orders/${id}/confirm`)).data,

  listChallans: async () => (await apiClient.get('/sales/challans')).data,
  createChallan: async (payload) => (await apiClient.post('/sales/challans', payload)).data,

  listInvoices: async () => (await apiClient.get('/sales/invoices')).data,
  createInvoice: async (payload) => (await apiClient.post('/sales/invoices', payload)).data,
  openInvoicePdf: async (id, invoiceNumber) => {
    const res = await apiClient.get(`/sales/invoices/${id}/pdf`, { responseType: 'blob' });
    const url = window.URL.createObjectURL(new Blob([res.data], { type: 'application/pdf' }));
    const link = document.createElement('a');
    link.href = url;
    link.setAttribute('download', `${invoiceNumber}.pdf`);
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.URL.revokeObjectURL(url);
  },
  emailInvoice: async (id) => (await apiClient.post(`/sales/invoices/${id}/email`)).data,

  listReturns: async () => (await apiClient.get('/sales/returns')).data,
  createReturn: async (payload) => (await apiClient.post('/sales/returns', payload)).data,

  listPayments: async () => (await apiClient.get('/sales/payments')).data,
  createPayment: async (payload) => (await apiClient.post('/sales/payments', payload)).data,

  listCreditNotes: async () => (await apiClient.get('/sales/credit-notes')).data,
  createCreditNote: async (payload) => (await apiClient.post('/sales/credit-notes', payload)).data,
  listDebitNotes: async () => (await apiClient.get('/sales/debit-notes')).data,
  createDebitNote: async (payload) => (await apiClient.post('/sales/debit-notes', payload)).data,
};
