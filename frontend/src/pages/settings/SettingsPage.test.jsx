import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import userEvent from '@testing-library/user-event';

import SettingsPage from './SettingsPage';
import { settingsService } from '@/services/systemService';
import { useAuthStore } from '@/store/authStore';

vi.mock('@/services/systemService', () => ({
  settingsService: {
    getAll: vi.fn(),
    saveGroup: vi.fn(),
    listFinancialYears: vi.fn(),
    listSequences: vi.fn(),
    listBackups: vi.fn(),
    createBackup: vi.fn(),
    listAuditLogs: vi.fn(),
    listLoginActivities: vi.fn(),
  },
}));

describe('ERP Step 17 SettingsPage', () => {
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
  });

  it('loads Tax & GST, Backups, and Audit Logs tabs cleanly', async () => {
    settingsService.getAll.mockResolvedValue({
      tax_gst: { default_gst_rate: 18, gst_enabled: true, hsn_mandatory: true, reverse_charge_applicable: false },
      invoice: { invoice_prefix: 'INV', default_payment_terms_days: 30, invoice_footer_notes: 'Thanks' },
      currency: { currency: 'INR', currency_symbol: '₹' },
      email: { smtp_host: '', smtp_port: 587, smtp_username: '', smtp_password: '', from_email: '', from_name: 'ERP' },
      security: { max_failed_login_attempts: 5, lockout_minutes: 15 },
    });
    settingsService.listFinancialYears.mockResolvedValue([
      { id: 1, name: '2026-27', start_date: '2026-04-01', end_date: '2027-03-31', is_current: true, is_closed: false },
    ]);
    settingsService.listSequences.mockResolvedValue([]);
    settingsService.listBackups.mockResolvedValue([
      { id: 1, backup_filename: 'backup_apsol.json', size_bytes: 2048, notes: 'Init', created_at: '2026-12-29T10:00:00' },
    ]);
    settingsService.listAuditLogs.mockResolvedValue([
      { id: 1, user_name: 'Admin', module: 'settings', action: 'UPDATE', new_values: { group: 'tax_gst' }, created_at: '2026-12-29T10:00:00' },
    ]);
    settingsService.listLoginActivities.mockResolvedValue([]);

    const user = userEvent.setup();
    render(
      <MemoryRouter>
        <SettingsPage />
      </MemoryRouter>
    );

    expect(await screen.findByText('Tax & GST Configuration')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /backup & recovery/i }));
    expect(await screen.findByText('backup_apsol.json')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /audit logs/i }));
    expect(await screen.findByText('Admin')).toBeInTheDocument();
  });
});
