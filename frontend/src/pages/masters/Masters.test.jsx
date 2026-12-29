import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import CustomersPage from '@/pages/customers/CustomersPage';
import SuppliersPage from '@/pages/suppliers/SuppliersPage';
import ProductsPage from '@/pages/products/ProductsPage';
import CompaniesPage from '@/pages/settings/CompaniesPage';
import { useAuthStore } from '@/store/authStore';
import {
  companyService,
  customerService,
  productService,
  supplierService,
} from '@/services/masterService';

vi.mock('@/services/masterService', () => ({
  companyService: { list: vi.fn(), create: vi.fn(), update: vi.fn(), remove: vi.fn() },
  customerService: {
    list: vi.fn(),
    create: vi.fn(),
    update: vi.fn(),
    remove: vi.fn(),
    getLedger: vi.fn(),
    getSalesReport: vi.fn(),
    exportExcel: vi.fn(),
  },
  supplierService: {
    list: vi.fn(),
    create: vi.fn(),
    update: vi.fn(),
    remove: vi.fn(),
    getLedger: vi.fn(),
    getPurchasesReport: vi.fn(),
    exportExcel: vi.fn(),
  },
  productService: {
    list: vi.fn(),
    create: vi.fn(),
    update: vi.fn(),
    remove: vi.fn(),
    listCategories: vi.fn(),
    listUnits: vi.fn(),
    listWarehouses: vi.fn(),
    exportExcel: vi.fn(),
  },
}));

describe('ERP Step 10 Master Pages', () => {
  beforeEach(() => {
    useAuthStore.getState().setAuthSession({
      access_token: 'mock',
      refresh_token: 'mock',
      user: { id: 1, full_name: 'Admin', email: 'admin@apsolutions.in', is_super_admin: true },
      active_company: { id: 1, code: 'APSOL', name: 'AP Solutions Pvt. Ltd.', financial_year: '2026-27', currency: 'INR', currency_symbol: '₹' },
      companies: [{ id: 1, code: 'APSOL', name: 'AP Solutions Pvt. Ltd.', financial_year: '2026-27', currency: 'INR', currency_symbol: '₹' }],
      roles: ['super_admin'],
      permissions: [],
    });
  });

  it('renders CustomersPage table and opens Add Customer modal with validation', async () => {
    customerService.list.mockResolvedValue({
      items: [
        {
          id: 10,
          customer_code: 'CUST-0001',
          name: 'Apex Retail',
          mobile: '9876543210',
          gst_number: '27AAACA1234A1Z5',
          current_balance: '1500.00',
          status: 'ACTIVE',
        },
      ],
      total: 1,
    });
    const user = userEvent.setup();
    render(<CustomersPage />);

    expect(await screen.findByText('Apex Retail')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /add customer/i }));
    expect(screen.getByText('Add New Customer')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /save customer/i }));
    expect(await screen.findByText('Customer name is required')).toBeInTheDocument();
  });

  it('renders SuppliersPage, ProductsPage with low-stock indicator, and CompaniesPage', async () => {
    supplierService.list.mockResolvedValue({
      items: [
        {
          id: 5,
          supplier_code: 'SUPP-0001',
          name: 'Zenith Wholesale',
          payment_terms: 'Net 30',
          current_balance: '4200.00',
          status: 'ACTIVE',
        },
      ],
      total: 1,
    });
    productService.listCategories.mockResolvedValue([{ id: 1, code: 'ELEC', name: 'Electronics' }]);
    productService.listUnits.mockResolvedValue([{ id: 1, name: 'Pieces', short_name: 'PCS' }]);
    productService.listWarehouses.mockResolvedValue([{ id: 1, name: 'Main Central Warehouse' }]);
    productService.list.mockResolvedValue({
      items: [
        {
          id: 7,
          product_code: 'PRD-0001',
          sku: 'ROUTER-X1',
          name: 'Enterprise Router',
          purchase_price: '2000.00',
          selling_price: '3200.00',
          gst_rate: '18.00',
          current_stock: '2.0000',
          min_stock_level: '5.0000',
          status: 'ACTIVE',
        },
      ],
      total: 1,
    });
    companyService.list.mockResolvedValue([
      {
        id: 1,
        code: 'APSOL',
        name: 'AP Solutions Pvt. Ltd.',
        financial_year: '2026-27',
        currency: 'INR',
        currency_symbol: '₹',
      },
    ]);

    render(
      <>
        <SuppliersPage />
        <ProductsPage />
        <CompaniesPage />
      </>
    );

    expect(await screen.findByText('Zenith Wholesale')).toBeInTheDocument();
    expect(await screen.findByText('Enterprise Router')).toBeInTheDocument();
    expect(await screen.findByText(/Low ≤ 5/i)).toBeInTheDocument();
    expect(await screen.findByText('AP Solutions Pvt. Ltd.')).toBeInTheDocument();
  });
});
