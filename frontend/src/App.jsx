import { useEffect } from 'react';
import { Navigate, Route, Routes } from 'react-router-dom';
import AOS from 'aos';

import { useUiStore } from '@/store/uiStore';
import { PermissionGuard, ProtectedRoute } from '@/routes/ProtectedRoute';
import MainLayout from '@/components/layout/MainLayout';
import { ERP_NAV_GROUPS } from '@/components/layout/navigationConfig';

import LoginPage from '@/pages/auth/LoginPage';
import RegisterPage from '@/pages/auth/RegisterPage';
import ForgotPasswordPage from '@/pages/auth/ForgotPasswordPage';
import ResetPasswordPage from '@/pages/auth/ResetPasswordPage';
import ProfilePage from '@/pages/auth/ProfilePage';
import DashboardPage from '@/pages/dashboard/DashboardPage';
import UsersRolesPage from '@/pages/settings/UsersRolesPage';
import ModuleRouteFrame from '@/pages/common/ModuleRouteFrame';

const implementedPaths = new Set(['/dashboard', '/users-roles', '/profile']);

export default function App() {
  const initTheme = useUiStore((s) => s.initTheme);

  useEffect(() => {
    initTheme();
    AOS.init({ duration: 500, once: true });
  }, [initTheme]);

  const moduleRoutes = ERP_NAV_GROUPS.flatMap((g) => g.items).filter(
    (item) => !implementedPaths.has(item.path)
  );

  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />
      <Route path="/forgot-password" element={<ForgotPasswordPage />} />
      <Route path="/reset-password" element={<ResetPasswordPage />} />

      <Route element={<ProtectedRoute />}>
        <Route element={<MainLayout />}>
          <Route path="/" element={<Navigate to="/dashboard" replace />} />
          <Route
            path="/dashboard"
            element={
              <PermissionGuard module="dashboard" action="view">
                <DashboardPage />
              </PermissionGuard>
            }
          />
          <Route
            path="/users-roles"
            element={
              <PermissionGuard module="users" action="view">
                <UsersRolesPage />
              </PermissionGuard>
            }
          />
          <Route path="/profile" element={<ProfilePage />} />

          {moduleRoutes.map((item) => (
            <Route
              key={item.path}
              path={item.path}
              element={
                <PermissionGuard module={item.module} action="view">
                  <ModuleRouteFrame item={item} />
                </PermissionGuard>
              }
            />
          ))}
        </Route>
      </Route>

      <Route path="*" element={<Navigate to="/dashboard" replace />} />
    </Routes>
  );
}
