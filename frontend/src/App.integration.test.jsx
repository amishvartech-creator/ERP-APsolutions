import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';

import ErrorBoundary from '@/components/common/ErrorBoundary';
import { ERP_NAV_GROUPS } from '@/components/layout/navigationConfig';
import App from '@/App';
import { useAuthStore } from '@/store/authStore';

function ThrowingComponent() {
  throw new Error('Simulated crash');
}

describe('ERP Step 18 Integration & ErrorBoundary Verification', () => {
  it('renders ErrorBoundary fallback UI when a child throws', () => {
    const spy = console.error;
    console.error = () => {};
    render(
      <ErrorBoundary>
        <ThrowingComponent />
      </ErrorBoundary>
    );
    expect(screen.getByText('Something went wrong')).toBeInTheDocument();
    expect(screen.getByText('Simulated crash')).toBeInTheDocument();
    console.error = spy;
  });

  it('mounts every navigation module route without hitting placeholder frames', () => {
    useAuthStore.getState().setAuthSession({
      access_token: 'mock',
      refresh_token: 'mock',
      user: { id: 1, full_name: 'Super Admin', email: 'admin@apsolutions.in', is_super_admin: true },
      active_company: { id: 1, code: 'APSOL', name: 'AP Solutions', financial_year: '2026-27', currency: 'INR', currency_symbol: '₹' },
      companies: [{ id: 1, code: 'APSOL', name: 'AP Solutions', financial_year: '2026-27', currency: 'INR', currency_symbol: '₹' }],
      roles: ['super_admin'],
      permissions: [],
    });

    const navPaths = ERP_NAV_GROUPS.flatMap((g) => g.items).map((i) => i.path);
    expect(navPaths.length).toBeGreaterThanOrEqual(16);

    for (const routePath of navPaths) {
      const { unmount } = render(
        <MemoryRouter initialEntries={[routePath]}>
          <App />
        </MemoryRouter>
      );
      expect(screen.queryByText(/Module Scaffold Ready/i)).not.toBeInTheDocument();
      unmount();
    }
  });
});
