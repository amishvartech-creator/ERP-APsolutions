import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import ReportsPage from './ReportsPage';
import { reportService } from '@/services/reportService';
import { useAuthStore } from '@/store/authStore';

vi.mock('@/services/reportService', () => ({
  reportService: {
    getMetadata: vi.fn(),
    getReport: vi.fn(),
    exportReport: vi.fn(),
  },
}));

vi.mock('recharts', async () => {
  const actual = await vi.importActual('recharts');
  return {
    ...actual,
    ResponsiveContainer: ({ children }) => <div style={{ width: 400, height: 240 }}>{children}</div>,
  };
});

describe('ERP Step 16 ReportsPage BI Suite', () => {
  beforeEach(() => {
    useAuthStore.getState().setAuthSession({
      access_token: 'mock',
      refresh_token: 'mock',
      user: { id: 1, full_name: 'Analyst', email: 'bi@apsolutions.in', is_super_admin: true },
      active_company: { id: 1, code: 'APSOL', name: 'AP Solutions', financial_year: '2026-27', currency: 'INR', currency_symbol: '₹' },
      companies: [],
      roles: ['super_admin'],
      permissions: [],
    });
  });

  it('switches between BI reports, renders charts & exports, and supports Line/Area/Pie toggles', async () => {
    reportService.getMetadata.mockResolvedValue({
      filters: {
        departments: [{ id: 1, name: 'Operations' }],
        product_categories: [{ id: 2, name: 'Hardware' }],
        expense_categories: [{ id: 3, name: 'Office' }],
      },
    });
    reportService.getReport.mockImplementation(async (type) => ({
      report_type: type,
      title: type === 'profitability' ? 'Profitability & Margin Intelligence Report' : 'Sales Analytics Report',
      start_date: '2026-12-01',
      end_date: '2026-12-29',
      kpis: [{ label: 'Gross Sales', value: 2360, is_currency: true }],
      columns: [
        { key: 'label', label: 'Reference', type: 'text' },
        { key: 'amount', label: 'Amount', type: 'currency' },
      ],
      rows: [{ label: 'INV-0001', amount: 2360 }],
      charts: {
        bar_data: [{ label: '2026-12', primary: 2360, secondary: 2000 }],
        line_data: [{ label: '2026-12', primary: 2360, secondary: 2000 }],
        area_data: [{ label: '2026-12', primary: 2360, secondary: 2000 }],
        pie_data: [{ name: 'Paid', value: 2360 }],
        donut_data: [{ name: 'Paid', value: 2360 }],
      },
    }));

    const user = userEvent.setup();
    render(<ReportsPage />);

    expect(await screen.findByText('Sales Analytics Report')).toBeInTheDocument();
    expect(screen.getByText('INV-0001')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /excel/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /csv/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /pdf/i })).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /^line$/i }));
    await user.click(screen.getByRole('button', { name: /^area$/i }));
    await user.click(screen.getByRole('button', { name: /^pie$/i }));
    await user.click(screen.getByRole('button', { name: /profitability/i }));
    expect(await screen.findByText('Profitability & Margin Intelligence Report')).toBeInTheDocument();
  });
});
