import { describe, it, expect, beforeEach, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import App from './App.jsx';
import { useAuthStore } from '@/store/authStore';
import { dashboardService } from '@/services/dashboardService';

vi.mock('@/services/dashboardService', () => ({
  dashboardService: {
    getDashboard: vi.fn().mockResolvedValue({
      filter_preset: 'this_month',
      start_date: '2026-12-01',
      end_date: '2026-12-29',
      kpis: {
        total_sales: '0.00',
        total_purchases: '0.00',
        total_revenue: '0.00',
        total_expenses: '0.00',
        net_profit: '0.00',
        outstanding_payments: '0.00',
        outstanding_receivables: '0.00',
        total_customers: 0,
        total_suppliers: 0,
        total_employees: 0,
        total_products: 0,
        low_stock_products: 0,
      },
      monthly_series: [],
      expense_analysis: [],
      department_performance: [],
      top_selling_products: [],
      recent_transactions: [],
      recent_activities: [],
    }),
  },
}));

vi.mock('recharts', async () => {
  const actual = await vi.importActual('recharts');
  return {
    ...actual,
    ResponsiveContainer: ({ children }) => <div style={{ width: 400, height: 240 }}>{children}</div>,
  };
});

describe('ERP.APsolutions Auth & Route Protection', () => {
  beforeEach(() => {
    useAuthStore.getState().clearAuth();
  });

  it('redirects unauthenticated users from protected dashboard to login page', () => {
    render(
      <MemoryRouter initialEntries={['/dashboard']}>
        <App />
      </MemoryRouter>
    );

    expect(screen.getByText('Sign in to your workspace')).toBeInTheDocument();
    expect(screen.getByLabelText('Email or Username')).toBeInTheDocument();
  });

  it('renders ERP shell and RBAC-filtered sidebar for authenticated users', async () => {
    useAuthStore.getState().setAuthSession({
      access_token: 'mock-access',
      refresh_token: 'mock-refresh',
      user: { id: 2, full_name: 'Viewer User', email: 'v@example.com', is_super_admin: false },
      active_company: { id: 1, code: 'APSOL', name: 'AP Solutions Pvt. Ltd.', financial_year: '2026-27', currency: 'INR', currency_symbol: '₹' },
      companies: [{ id: 1, code: 'APSOL', name: 'AP Solutions Pvt. Ltd.', financial_year: '2026-27', currency: 'INR', currency_symbol: '₹' }],
      roles: ['viewer'],
      permissions: ['dashboard:view', 'sales:view'],
    });

    render(
      <MemoryRouter initialEntries={['/dashboard']}>
        <App />
      </MemoryRouter>
    );

    expect(dashboardService.getDashboard).toHaveBeenCalled();
    expect(await screen.findByText('Total Sales')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Sales & Billing' })).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Users & RBAC' })).not.toBeInTheDocument();
  });
});
