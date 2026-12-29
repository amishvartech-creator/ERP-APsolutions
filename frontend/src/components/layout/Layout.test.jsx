import { describe, it, expect, beforeEach } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import App from '@/App.jsx';
import { useAuthStore } from '@/store/authStore';
import { useUiStore } from '@/store/uiStore';

describe('ERP Layout, Theme, Search & Form Validation', () => {
  beforeEach(() => {
    useAuthStore.getState().clearAuth();
    useUiStore.setState({ theme: 'light', sidebarCollapsed: false, mobileSidebarOpen: false, searchOpen: false });
    document.documentElement.classList.remove('dark');
  });

  it('validates login form inputs with Zod before submitting', async () => {
    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={['/login']}>
        <App />
      </MemoryRouter>
    );

    await user.click(screen.getByRole('button', { name: /sign in/i }));
    expect(await screen.findByText('Enter your email or username')).toBeInTheDocument();
    expect(await screen.findByText('Password is required')).toBeInTheDocument();
  });

  it('toggles dark mode, collapses sidebar, and opens global search', async () => {
    const user = userEvent.setup();
    useAuthStore.getState().setAuthSession({
      access_token: 'mock-access',
      refresh_token: 'mock-refresh',
      user: { id: 1, full_name: 'Admin User', email: 'admin@apsolutions.in', is_super_admin: true },
      active_company: { id: 1, code: 'APSOL', name: 'AP Solutions Pvt. Ltd.', financial_year: '2026-27', currency: 'INR', currency_symbol: '₹' },
      companies: [{ id: 1, code: 'APSOL', name: 'AP Solutions Pvt. Ltd.', financial_year: '2026-27', currency: 'INR', currency_symbol: '₹' }],
      roles: ['super_admin'],
      permissions: ['dashboard:view', 'customers:view', 'users:view'],
    });

    render(
      <MemoryRouter initialEntries={['/dashboard']}>
        <App />
      </MemoryRouter>
    );

    await user.click(screen.getByRole('button', { name: /toggle dark or light mode/i }));
    expect(document.documentElement.classList.contains('dark')).toBe(true);

    await user.click(screen.getByRole('button', { name: /collapse sidebar/i }));
    expect(useUiStore.getState().sidebarCollapsed).toBe(true);

    await user.click(screen.getByRole('button', { name: /search erp/i }));
    expect(screen.getByPlaceholderText(/search erp modules/i)).toBeInTheDocument();
  });
});
