import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import AccountingPage from './AccountingPage';
import { accountingService } from '@/services/accountingService';
import { useAuthStore } from '@/store/authStore';

vi.mock('@/services/accountingService', () => ({
  accountingService: {
    listAccounts: vi.fn(),
    getTrialBalance: vi.fn(),
    getProfitLoss: vi.fn(),
    getBalanceSheet: vi.fn(),
    getCashFlow: vi.fn(),
    listJournals: vi.fn(),
    getGeneralLedger: vi.fn(),
    getArAp: vi.fn(),
    getBankReconciliation: vi.fn(),
  },
}));

describe('ERP Step 13 AccountingPage', () => {
  beforeEach(() => {
    useAuthStore.getState().setAuthSession({
      access_token: 'mock',
      refresh_token: 'mock',
      user: { id: 1, full_name: 'Accountant', email: 'acc@apsolutions.in', is_super_admin: true },
      active_company: { id: 1, code: 'APSOL', name: 'AP Solutions', financial_year: '2026-27', currency: 'INR', currency_symbol: '₹' },
      companies: [],
      roles: ['accountant'],
      permissions: [],
    });
  });

  it('renders Chart of Accounts, opens balanced Voucher modal, and switches to Trial Balance statement', async () => {
    accountingService.listAccounts.mockResolvedValue([
      { id: 1, code: '1001', name: 'Cash in Hand', account_type: 'ASSET', sub_type: 'CASH', normal_balance: 'DEBIT', current_balance: '10000.00' },
      { id: 2, code: '3000', name: 'Owner Equity', account_type: 'EQUITY', sub_type: 'EQUITY', normal_balance: 'CREDIT', current_balance: '10000.00' },
    ]);
    accountingService.getTrialBalance.mockResolvedValue({
      as_of_date: '2026-12-29',
      is_balanced: true,
      total_debit: '10000.00',
      total_credit: '10000.00',
      rows: [
        { account_id: 1, code: '1001', name: 'Cash in Hand', debit: '10000.00', credit: '0.00' },
        { account_id: 2, code: '3000', name: 'Owner Equity', debit: '0.00', credit: '10000.00' },
      ],
    });

    const user = userEvent.setup();
    render(<AccountingPage />);

    expect(await screen.findByText('Cash in Hand')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /post voucher/i }));
    expect(screen.getByText('Debits must equal Credits (> 0)')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /close modal/i }));

    await user.click(screen.getByRole('button', { name: /financial statements/i }));
    expect(await screen.findByText('Balanced')).toBeInTheDocument();
  });
});
