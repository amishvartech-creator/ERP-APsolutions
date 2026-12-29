import { describe, it, expect, beforeEach } from 'vitest';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import App from './App.jsx';
import { useAuthStore } from '@/store/authStore';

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

  it('renders ERP shell and RBAC-filtered sidebar for authenticated users', () => {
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

    expect(screen.getByText('Welcome, Viewer User')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Sales & Billing' })).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Users & RBAC' })).not.toBeInTheDocument();
  });
});
