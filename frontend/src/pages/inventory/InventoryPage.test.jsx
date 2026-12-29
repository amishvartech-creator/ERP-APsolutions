import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import InventoryPage from './InventoryPage';
import { inventoryService } from '@/services/inventoryService';
import { productService } from '@/services/masterService';
import { useAuthStore } from '@/store/authStore';

vi.mock('@/services/inventoryService', () => ({
  inventoryService: {
    listWarehouses: vi.fn(),
    getValuation: vi.fn(),
    listTransfers: vi.fn(),
    listAdjustments: vi.fn(),
    listBatches: vi.fn(),
    listHistory: vi.fn(),
    exportValuationExcel: vi.fn(),
  },
}));

vi.mock('@/services/masterService', () => ({
  productService: { list: vi.fn() },
  downloadAuthenticatedBlob: vi.fn(),
}));

describe('ERP Step 11 InventoryPage', () => {
  beforeEach(() => {
    useAuthStore.getState().setAuthSession({
      access_token: 'mock',
      refresh_token: 'mock',
      user: { id: 1, full_name: 'Inventory Admin', email: 'inv@apsolutions.in', is_super_admin: true },
      active_company: { id: 1, code: 'APSOL', name: 'AP Solutions', financial_year: '2026-27', currency: 'INR', currency_symbol: '₹' },
      companies: [],
      roles: ['super_admin'],
      permissions: [],
    });
  });

  it('displays valuation metrics, warehouse stock grid, and switches to batches tab', async () => {
    inventoryService.listWarehouses.mockResolvedValue([
      { id: 1, code: 'MAIN', name: 'Main Central Warehouse', city: 'Mumbai', is_default: true },
    ]);
    productService.list.mockResolvedValue({
      items: [{ id: 1, name: 'Enterprise Router', sku: 'RTR-1' }],
    });
    inventoryService.getValuation.mockResolvedValue({
      total_skus: 1,
      total_units: '12.0000',
      total_valuation: '24000.00',
      low_stock_items: 1,
      items: [
        {
          product_id: 1,
          product_code: 'PRD-0001',
          product_name: 'Enterprise Router',
          sku: 'RTR-1',
          warehouse_id: 1,
          warehouse_name: 'Main Central Warehouse',
          quantity_on_hand: '12.0000',
          reserved_quantity: '0.0000',
          available_quantity: '12.0000',
          average_cost: '2000.0000',
          stock_value: '24000.00',
          min_stock_level: '15.0000',
          is_low_stock: true,
        },
      ],
    });
    inventoryService.listBatches.mockResolvedValue([
      {
        id: 2,
        batch_number: 'B-2026-01',
        product_name: 'Enterprise Router',
        sku: 'RTR-1',
        warehouse_name: 'Main Central Warehouse',
        expiry_date: '2027-01-10',
        quantity: '12.0000',
        expiry_status: 'EXPIRING_SOON',
      },
    ]);

    const user = userEvent.setup();
    render(<InventoryPage />);

    expect(await screen.findByText('Enterprise Router')).toBeInTheDocument();
    expect(screen.getByText('12 (Low)')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /batches & expiry/i }));
    expect(await screen.findByText('B-2026-01')).toBeInTheDocument();
    expect(screen.getByText('EXPIRING_SOON')).toBeInTheDocument();
  });
});
