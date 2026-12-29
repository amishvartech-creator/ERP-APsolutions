import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import ExpensesPage from './ExpensesPage';
import { expenseService } from '@/services/expenseService';
import { useAuthStore } from '@/store/authStore';

vi.mock('@/services/expenseService', () => ({
  expenseService: {
    listCategories: vi.fn(),
    listExpenses: vi.fn(),
    approveExpense: vi.fn(),
    getReports: vi.fn(),
    exportExcel: vi.fn(),
  },
}));

vi.mock('recharts', async () => {
  const actual = await vi.importActual('recharts');
  return {
    ...actual,
    ResponsiveContainer: ({ children }) => <div style={{ width: 400, height: 240 }}>{children}</div>,
  };
});

describe('ERP Step 14 ExpensesPage', () => {
  beforeEach(() => {
    useAuthStore.getState().setAuthSession({
      access_token: 'mock',
      refresh_token: 'mock',
      user: { id: 1, full_name: 'Manager', email: 'mgr@apsolutions.in', is_super_admin: true },
      active_company: { id: 1, code: 'APSOL', name: 'AP Solutions', financial_year: '2026-27', currency: 'INR', currency_symbol: '₹' },
      companies: [],
      roles: ['manager'],
      permissions: [],
    });
  });

  it('renders expense entries with approval controls and loads expense reports', async () => {
    expenseService.listCategories.mockResolvedValue([{ id: 1, code: 'OFFICE', name: 'Office & Stationery' }]);
    expenseService.listExpenses.mockResolvedValue([
      {
        id: 1,
        expense_number: 'EXP-0001',
        expense_date: '2026-12-29',
        category_name: 'Office & Stationery',
        vendor_name: 'Staples India',
        total_amount: '1180.00',
        status: 'PENDING_APPROVAL',
        is_recurring: false,
      },
    ]);
    expenseService.getReports.mockResolvedValue({
      daily_expenses: [{ date: '2026-12-29', amount: '1180.00' }],
      category_wise: [{ category: 'Office & Stationery', amount: '1180.00' }],
    });

    const user = userEvent.setup();
    render(<ExpensesPage />);

    expect(await screen.findByText('EXP-0001')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /approve/i })).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /reports & trends/i }));
    expect(await screen.findByText('Daily Expense Trends')).toBeInTheDocument();
  });
});
