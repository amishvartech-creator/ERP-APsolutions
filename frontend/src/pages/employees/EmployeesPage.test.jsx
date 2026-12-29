import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import EmployeesPage from './EmployeesPage';
import { hrService } from '@/services/hrService';
import { useAuthStore } from '@/store/authStore';

vi.mock('@/services/hrService', () => ({
  hrService: {
    listEmployees: vi.fn(),
    listDepartments: vi.fn(),
    listDesignations: vi.fn(),
    listShifts: vi.fn(),
    listAttendance: vi.fn(),
    listLeaves: vi.fn(),
    decideLeave: vi.fn(),
    listPerformance: vi.fn(),
    getHrReports: vi.fn(),
    exportEmployeesExcel: vi.fn(),
  },
}));

vi.mock('recharts', async () => {
  const actual = await vi.importActual('recharts');
  return {
    ...actual,
    ResponsiveContainer: ({ children }) => <div style={{ width: 400, height: 240 }}>{children}</div>,
  };
});

describe('ERP Step 15 EmployeesPage', () => {
  beforeEach(() => {
    useAuthStore.getState().setAuthSession({
      access_token: 'mock',
      refresh_token: 'mock',
      user: { id: 1, full_name: 'HR Admin', email: 'hr@apsolutions.in', is_super_admin: true },
      active_company: { id: 1, code: 'APSOL', name: 'AP Solutions', financial_year: '2026-27', currency: 'INR', currency_symbol: '₹' },
      companies: [],
      roles: ['hr_manager'],
      permissions: [],
    });
  });

  it('renders employee directory and switches to Leave Requests with approval controls', async () => {
    hrService.listEmployees.mockResolvedValue([
      {
        id: 1,
        employee_code: 'EMP-0001',
        full_name: 'Aarav Sharma',
        email: 'aarav@apsolutions.in',
        department_name: 'Engineering',
        designation_title: 'Senior Engineer',
        joining_date: '2026-12-01',
        salary: '50000.00',
        employment_status: 'ACTIVE',
      },
    ]);
    hrService.listDepartments.mockResolvedValue([{ id: 1, code: 'ENG', name: 'Engineering' }]);
    hrService.listDesignations.mockResolvedValue([{ id: 1, title: 'Senior Engineer' }]);
    hrService.listShifts.mockResolvedValue([]);
    hrService.listLeaves.mockResolvedValue([
      {
        id: 5,
        employee_code: 'EMP-0001',
        employee_name: 'Aarav Sharma',
        leave_type: 'CASUAL',
        start_date: '2026-12-20',
        end_date: '2026-12-21',
        days_count: '2.00',
        status: 'PENDING',
      },
    ]);

    const user = userEvent.setup();
    render(<EmployeesPage />);

    expect(await screen.findByText('EMP-0001')).toBeInTheDocument();
    expect(screen.getByText('Aarav Sharma')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /leave requests/i }));
    expect(await screen.findByRole('button', { name: /approve/i })).toBeInTheDocument();
  });
});
