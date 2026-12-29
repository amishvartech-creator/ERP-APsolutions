import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import PurchasesPage from '@/pages/purchases/PurchasesPage';
import SalesPage from '@/pages/sales/SalesPage';
import { purchaseService, salesService } from '@/services/tradeService';
import { customerService, productService, supplierService } from '@/services/masterService';
import { inventoryService } from '@/services/inventoryService';
import { useAuthStore } from '@/store/authStore';

vi.mock('@/services/tradeService', () => ({
  purchaseService: {
    listOrders: vi.fn(),
    approveOrder: vi.fn(),
    listRequisitions: vi.fn(),
    listGrns: vi.fn(),
    listInvoices: vi.fn(),
    listPayments: vi.fn(),
    listReturns: vi.fn(),
  },
  salesService: {
    listInvoices: vi.fn(),
    openInvoicePdf: vi.fn(),
    emailInvoice: vi.fn(),
    listQuotations: vi.fn(),
    listOrders: vi.fn(),
    listChallans: vi.fn(),
    listPayments: vi.fn(),
    listReturns: vi.fn(),
  },
}));

vi.mock('@/services/masterService', () => ({
  supplierService: { list: vi.fn() },
  customerService: { list: vi.fn() },
  productService: { list: vi.fn() },
  downloadAuthenticatedBlob: vi.fn(),
}));

vi.mock('@/services/inventoryService', () => ({
  inventoryService: { listWarehouses: vi.fn() },
}));

describe('ERP Step 12 Purchases & Sales Pages', () => {
  beforeEach(() => {
    useAuthStore.getState().setAuthSession({
      access_token: 'mock',
      refresh_token: 'mock',
      user: { id: 1, full_name: 'Admin', email: 'admin@apsolutions.in', is_super_admin: true },
      active_company: { id: 1, code: 'APSOL', name: 'AP Solutions', financial_year: '2026-27', currency: 'INR', currency_symbol: '₹' },
      companies: [],
      roles: ['super_admin'],
      permissions: [],
    });
    supplierService.list.mockResolvedValue({ items: [{ id: 1, name: 'Zenith Vendor' }] });
    customerService.list.mockResolvedValue({ items: [{ id: 1, name: 'Acme Buyer' }] });
    productService.list.mockResolvedValue({
      items: [{ id: 1, name: 'Switch 24P', sku: 'SW24', purchase_price: '1000', selling_price: '1500', gst_rate: '18' }],
    });
    inventoryService.listWarehouses.mockResolvedValue([{ id: 1, name: 'Main Warehouse' }]);
  });

  it('renders PurchasesPage orders with Approve action and opens New PO modal with live GST preview', async () => {
    purchaseService.listOrders.mockResolvedValue([
      { id: 1, po_number: 'PO-0001', po_date: '2026-12-29', supplier_name: 'Zenith Vendor', total_amount: '11800.00', status: 'PENDING_APPROVAL', items: [] },
    ]);
    const user = userEvent.setup();
    render(<PurchasesPage />);

    expect(await screen.findByText('PO-0001')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /approve/i })).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /new po/i }));
    expect(screen.getByText(/Est\. Total: ₹1180\.00/i)).toBeInTheDocument();
  });

  it('renders SalesPage invoices with PDF and Email actions', async () => {
    salesService.listInvoices.mockResolvedValue([
      {
        id: 2,
        invoice_number: 'INV-0001',
        invoice_date: '2026-12-29',
        customer_id: 1,
        customer_name: 'Acme Buyer',
        supply_type: 'INTRA_STATE',
        grand_total: '1770.00',
        balance_due: '1770.00',
        payment_status: 'UNPAID',
      },
    ]);

    render(<SalesPage />);

    expect(await screen.findByText('INV-0001')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /pdf/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /email/i })).toBeInTheDocument();
  });
});
