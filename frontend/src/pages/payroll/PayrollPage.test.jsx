import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import PayrollPage from './PayrollPage';
import { hrService, payrollService } from '@/services/hrService';
import { useAuthStore } from '@/store/authStore';

vi.mock('@/services/hrService', () => ({
  hrService: {
    listEmployees: vi.fn(),
  },
  payrollService: {
    listPayroll: vi.fn(),
    listStructures: vi.fn(),
    approvePayroll: vi.fn(),
    payPayroll: vi.fn(),
    downloadPayslipPdf: vi.fn(),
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

describe('ERP Step 15 PayrollPage', () => {
  beforeEach(() => {
    useAuthStore.getState().setAuthSession({
      access_token: 'mock',
      refresh_token: 'mock',
      user: { id: 1, full_name: 'Payroll Admin', email: 'pay@apsolutions.in', is_super_admin: true },
      active_company: { id: 1, code: 'APSOL', name: 'AP Solutions', financial_year: '2026-27', currency: 'INR', currency_symbol: '₹' },
      companies: [],
      roles: ['hr_manager'],
      permissions: [],
    });
  });

  it('renders payroll runs with approval & PDF payslip actions and loads Payroll Reports', async () => {
    payrollService.listPayroll.mockResolvedValue([
      {
        id: 10,
        payroll_number: 'PAY-0001',
        employee_code: 'EMP-0001',
        employee_name: 'Aarav Sharma',
        department_name: 'Engineering',
        present_days: '22.00',
        lop_days: '3.00',
        overtime_hours: '4.00',
        gross_salary: '46230.77',
        deductions_total: '6200.00',
        net_salary: '40030.77',
        status: 'DRAFT',
      },
    ]);
    hrService.listEmployees.mockResolvedValue([{ id: 1, employee_code: 'EMP-0001', full_name: 'Aarav Sharma' }]);
    payrollService.getReports.mockResolvedValue({
      total_runs: 1,
      total_gross: '46230.77',
      total_deductions: '6200.00',
      total_net: '40030.77',
      by_department: [{ department: 'Engineering', employees: 1, gross: '46230.77', net: '40030.77' }],
    });

    const user = userEvent.setup();
    render(<PayrollPage />);

    expect(await screen.findByText('PAY-0001')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /approve/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /payslip pdf/i })).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /payroll reports/i }));
    expect(await screen.findByText('Department-Wise Payroll Cost')).toBeInTheDocument();
  });
});
