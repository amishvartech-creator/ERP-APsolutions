import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import NotificationsPage from './NotificationsPage';
import { notificationService } from '@/services/systemService';
import { useAuthStore } from '@/store/authStore';

vi.mock('@/services/systemService', () => ({
  notificationService: {
    list: vi.fn(),
    scanLive: vi.fn(),
    markAllRead: vi.fn(),
    toggleRead: vi.fn(),
    remove: vi.fn(),
  },
}));

describe('ERP Step 17 NotificationsPage', () => {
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

  it('renders live notifications and triggers scan & mark read', async () => {
    notificationService.list.mockResolvedValue({
      unread_count: 1,
      items: [
        {
          id: 1,
          category: 'LOW_STOCK',
          title: 'Low Stock Alert: Paper',
          message: 'SKU PAP-1 below minimum threshold.',
          is_read: false,
          created_at: '2026-12-29T10:00:00',
        },
      ],
    });
    notificationService.scanLive.mockResolvedValue({ scanned: true, new_alerts: 1 });
    notificationService.toggleRead.mockResolvedValue({ id: 1, is_read: true });

    const user = userEvent.setup();
    render(<NotificationsPage />);

    expect(await screen.findByText('Low Stock Alert: Paper')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /scan live alerts/i }));
    expect(notificationService.scanLive).toHaveBeenCalledTimes(1);

    await user.click(screen.getByRole('button', { name: /mark read/i }));
    expect(notificationService.toggleRead).toHaveBeenCalledWith(1, true);
  });
});
