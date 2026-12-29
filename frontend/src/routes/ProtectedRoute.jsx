import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { ShieldAlert } from 'lucide-react';
import { useAuthStore } from '@/store/authStore';

export function ProtectedRoute() {
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated);
  const accessToken = useAuthStore((s) => s.accessToken);
  const location = useLocation();

  if (!isAuthenticated || !accessToken) {
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  return <Outlet />;
}

export function PermissionGuard({ module, action = 'view', children }) {
  const hasPermission = useAuthStore((s) => s.hasPermission);

  if (!module || hasPermission(module, action)) {
    return children || <Outlet />;
  }

  return (
    <div className="erp-card p-10 text-center max-w-lg mx-auto my-12">
      <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-amber-50 text-amber-600 dark:bg-amber-950/40 dark:text-amber-400">
        <ShieldAlert className="h-7 w-7" />
      </div>
      <h2 className="text-xl font-bold text-slate-900 dark:text-white">Access Restricted</h2>
      <p className="mt-2 text-sm text-slate-600 dark:text-slate-400">
        Your assigned role does not include <code className="font-semibold">{module}:{action}</code>{' '}
        permission for the active company.
      </p>
    </div>
  );
}
