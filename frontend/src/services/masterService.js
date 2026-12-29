import apiClient from './apiClient';

export async function downloadAuthenticatedBlob(url, filename, params) {
  const response = await apiClient.get(url, { params, responseType: 'blob' });
  const blobUrl = window.URL.createObjectURL(new Blob([response.data]));
  const link = document.createElement('a');
  link.href = blobUrl;
  link.setAttribute('download', filename);
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.URL.revokeObjectURL(blobUrl);
}

export const companyService = {
  list: async () => (await apiClient.get('/companies')).data,
  create: async (payload) => (await apiClient.post('/companies', payload)).data,
  update: async (id, payload) => (await apiClient.put(`/companies/${id}`, payload)).data,
  remove: async (id) => (await apiClient.delete(`/companies/${id}`)).data,
  uploadLogo: async (id, file) => {
    const fd = new FormData();
    fd.append('file', file);
    return (
      await apiClient.post(`/companies/${id}/logo`, fd, {
        headers: { 'Content-Type': 'multipart/form-data' },
      })
    ).data;
  },
};

export const customerService = {
  list: async (params) => (await apiClient.get('/customers', { params })).data,
  create: async (payload) => (await apiClient.post('/customers', payload)).data,
  update: async (id, payload) => (await apiClient.put(`/customers/${id}`, payload)).data,
  remove: async (id) => (await apiClient.delete(`/customers/${id}`)).data,
  getLedger: async (id) => (await apiClient.get(`/customers/${id}/ledger`)).data,
  getSalesReport: async (params) => (await apiClient.get('/customers/reports/sales', { params })).data,
  exportExcel: () => downloadAuthenticatedBlob('/customers/export', 'customers.xlsx'),
};

export const supplierService = {
  list: async (params) => (await apiClient.get('/suppliers', { params })).data,
  create: async (payload) => (await apiClient.post('/suppliers', payload)).data,
  update: async (id, payload) => (await apiClient.put(`/suppliers/${id}`, payload)).data,
  remove: async (id) => (await apiClient.delete(`/suppliers/${id}`)).data,
  getLedger: async (id) => (await apiClient.get(`/suppliers/${id}/ledger`)).data,
  getPurchasesReport: async (params) =>
    (await apiClient.get('/suppliers/reports/purchases', { params })).data,
  exportExcel: () => downloadAuthenticatedBlob('/suppliers/export', 'suppliers.xlsx'),
};

export const productService = {
  list: async (params) => (await apiClient.get('/products', { params })).data,
  create: async (payload) => (await apiClient.post('/products', payload)).data,
  update: async (id, payload) => (await apiClient.put(`/products/${id}`, payload)).data,
  remove: async (id) => (await apiClient.delete(`/products/${id}`)).data,
  getBarcodeSvg: async (id) =>
    (await apiClient.get(`/products/${id}/barcode`, { responseType: 'text' })).data,
  uploadImage: async (id, file) => {
    const fd = new FormData();
    fd.append('file', file);
    return (
      await apiClient.post(`/products/${id}/image`, fd, {
        headers: { 'Content-Type': 'multipart/form-data' },
      })
    ).data;
  },
  exportExcel: () => downloadAuthenticatedBlob('/products/export', 'products.xlsx'),
  listCategories: async () => (await apiClient.get('/products/categories')).data,
  createCategory: async (payload) => (await apiClient.post('/products/categories', payload)).data,
  deleteCategory: async (id) => (await apiClient.delete(`/products/categories/${id}`)).data,
  listUnits: async () => (await apiClient.get('/products/units')).data,
  createUnit: async (payload) => (await apiClient.post('/products/units', payload)).data,
  listWarehouses: async () => (await apiClient.get('/products/warehouses')).data,
};
