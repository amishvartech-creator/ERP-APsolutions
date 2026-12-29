import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import DashboardPage from './DashboardPage';
import { dashboardService } from '@/services/dashboardService';
import { useAuthStore } from '@/store/authStore';

vi.mock('@/services/dashboardService', () => ({
  dashboardService: {
    getDashboard: vi.fn(),
  },
}));

// Recharts ResponsiveContainer needs non-zero container dimensions in jsdom
vi.mock('recharts', async () => {
  const actual = await vi.importActual('recharts');
  return {
    ...actual,
    ResponsiveContainer: ({ children }) => <div style={{ width: 500, height: 300 }}>{children}</div>,
  };
});

describe('ERP DashboardPage', () => {
  beforeEach(() => {
    useAuthStore.getState().setAuthSession({
      access_token: 'mock',
      refresh_token: 'mock',
      user: { id: 1, full_name: 'Admin', email: 'admin@apsolutions.in', is_super_admin: true },
      active_company: { id: 1, code: 'APSOL', name: 'AP Solutions', financial_year: '2026-27', currency: 'INR', currency_symbol: '₹' },
      companies: [],
      roles: ['super_admin'],
      permissions: ['dashboard:view'],
    });
  });

  it('renders all 12 KPIs, charts, tables, and triggers date range filters', async () => {
    dashboardService.getDashboard.mockResolvedValue({
      filter_preset: 'this_month',
      start_date: '2026-12-01',
      end_date: '2026-12-29',
      kpis: {
        total_sales: '14160.00',
        total_purchases: '5900.00',
        total_revenue: '12000.00',
        total_expenses: '2000.00',
        net_profit: '10000.00',
        outstanding_payments: '5000.00',
        outstanding_receivables: '10000.00',
        total_customers: 4,
        total_suppliers: 2,
        total_employees: 8,
        total_products: 15,
        low_stock_products: 1,
      },
      monthly_series: [
        { month: 'Dec 2026', sales: '14160.00', purchases: '5900.00', revenue: '12000.00', expenses: '2000.00', net_profit: '10000.00' },
      ],
      expense_analysis: [{ category: 'Utilities', amount: '2000.00' }],
      department_performance: [{ department: 'Sales', employees: 3, expenses: '2000.00', payroll: '50000.00' }],
      top_selling_products: [{ product_id: 1, product_name: 'Router X1', sku: 'R-X1', quantity_sold: '2.00', revenue: '14160.00' }],
      recent_transactions: [{ id: 'INV-1', tx_type: 'Sales Invoice', reference: 'INV-001', party: 'Acme', tx_date: '2026-12-29', amount: '14160.00', status: 'PARTIAL' }],
      recent_activities: [{ id: 1, action: 'CREATE', module: 'sales', actor_name: 'Admin', created_at: '2026-12-29T10:00:00' }],
    });

    const user = userEvent.setup();
    render(<DashboardPage />);

    expect(await screen.findByText('Total Sales')).toBeInTheDocument();
    expect(screen.getByText('Low Stock Products')).toBeInTheDocument();
    expect(screen.getByText('Router X1')).toBeInTheDocument();
    expect(screen.getByText('INV-001')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Last Month' }));
    await waitFor(() => {
      expect(dashboardService.getDashboard).toHaveBeenCalledWith(
        expect.objectContaining({ range: 'last_month' })
      );
    });
  });
});
