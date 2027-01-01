import { useEffect } from 'react';
import { Navigate, Route, Routes } from 'react-router-dom';
import AOS from 'aos';
import { SpeedInsights } from '@vercel/speed-insights/react';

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
import CompaniesPage from '@/pages/settings/CompaniesPage';
import CustomersPage from '@/pages/customers/CustomersPage';
import SuppliersPage from '@/pages/suppliers/SuppliersPage';
import ProductsPage from '@/pages/products/ProductsPage';
import InventoryPage from '@/pages/inventory/InventoryPage';
import PurchasesPage from '@/pages/purchases/PurchasesPage';
import SalesPage from '@/pages/sales/SalesPage';
import AccountingPage from '@/pages/accounting/AccountingPage';
import ExpensesPage from '@/pages/expenses/ExpensesPage';
import EmployeesPage from '@/pages/employees/EmployeesPage';
import PayrollPage from '@/pages/payroll/PayrollPage';
import ReportsPage from '@/pages/reports/ReportsPage';
import NotificationsPage from '@/pages/notifications/NotificationsPage';
import SettingsPage from '@/pages/settings/SettingsPage';
import UsersRolesPage from '@/pages/settings/UsersRolesPage';
import ModuleRouteFrame from '@/pages/common/ModuleRouteFrame';

const implementedPaths = new Set([
  '/dashboard',
  '/companies',
  '/customers',
  '/suppliers',
  '/products',
  '/inventory',
  '/purchases',
  '/sales',
  '/accounting',
  '/expenses',
  '/employees',
  '/payroll',
  '/reports',
  '/notifications',
  '/settings',
  '/users-roles',
  '/profile',
]);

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
    <>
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
            path="/companies"
            element={
              <PermissionGuard module="companies" action="view">
                <CompaniesPage />
              </PermissionGuard>
            }
          />
          <Route
            path="/customers"
            element={
              <PermissionGuard module="customers" action="view">
                <CustomersPage />
              </PermissionGuard>
            }
          />
          <Route
            path="/suppliers"
            element={
              <PermissionGuard module="suppliers" action="view">
                <SuppliersPage />
              </PermissionGuard>
            }
          />
          <Route
            path="/products"
            element={
              <PermissionGuard module="products" action="view">
                <ProductsPage />
              </PermissionGuard>
            }
          />
          <Route
            path="/inventory"
            element={
              <PermissionGuard module="inventory" action="view">
                <InventoryPage />
              </PermissionGuard>
            }
          />
          <Route
            path="/purchases"
            element={
              <PermissionGuard module="purchases" action="view">
                <PurchasesPage />
              </PermissionGuard>
            }
          />
          <Route
            path="/sales"
            element={
              <PermissionGuard module="sales" action="view">
                <SalesPage />
              </PermissionGuard>
            }
          />
          <Route
            path="/accounting"
            element={
              <PermissionGuard module="accounting" action="view">
                <AccountingPage />
              </PermissionGuard>
            }
          />
          <Route
            path="/expenses"
            element={
              <PermissionGuard module="expenses" action="view">
                <ExpensesPage />
              </PermissionGuard>
            }
          />
          <Route
            path="/employees"
            element={
              <PermissionGuard module="employees" action="view">
                <EmployeesPage />
              </PermissionGuard>
            }
          />
          <Route
            path="/payroll"
            element={
              <PermissionGuard module="payroll" action="view">
                <PayrollPage />
              </PermissionGuard>
            }
          />
          <Route
            path="/reports"
            element={
              <PermissionGuard module="reports" action="view">
                <ReportsPage />
              </PermissionGuard>
            }
          />
          <Route
            path="/notifications"
            element={
              <PermissionGuard module="notifications" action="view">
                <NotificationsPage />
              </PermissionGuard>
            }
          />
          <Route
            path="/settings"
            element={
              <PermissionGuard module="settings" action="view">
                <SettingsPage />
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
      <SpeedInsights />
    </>
  );
}
