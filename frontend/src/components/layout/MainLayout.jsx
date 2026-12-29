import { Outlet, useLocation } from 'react-router-dom';
import { motion } from 'framer-motion';

import Sidebar from './Sidebar';
import Topbar from './Topbar';
import Breadcrumbs from './Breadcrumbs';
import GlobalSearchModal from './GlobalSearchModal';
import ErrorBoundary from '@/components/common/ErrorBoundary';
import { useAuthStore } from '@/store/authStore';

export default function MainLayout() {
  const { pathname } = useLocation();
  const activeCompany = useAuthStore((s) => s.activeCompany);

  return (
    <div className="min-h-screen flex bg-slate-50 text-slate-900 dark:bg-slate-950 dark:text-slate-100">
      <Sidebar />
      <GlobalSearchModal />

      <div className="flex-1 flex flex-col min-w-0">
        <Topbar />

        <main className="flex-1 p-4 lg:p-6 max-w-[1600px] w-full mx-auto">
          <Breadcrumbs />
          <ErrorBoundary>
            <motion.div
              key={pathname}
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.2 }}
            >
              <Outlet />
            </motion.div>
          </ErrorBoundary>
        </main>

        <footer className="border-t border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 px-4 lg:px-6 py-3 text-xs text-slate-500 flex flex-wrap items-center justify-between gap-2">
          <span>
            <strong className="text-slate-700 dark:text-slate-300">ERP.APsolutions</strong> ·
            Enterprise Resource Planning SaaS
          </span>
          <span>
            Active Company: <strong>{activeCompany?.name || '—'}</strong> · FY{' '}
            {activeCompany?.financial_year || '2026-27'} · {activeCompany?.currency || 'INR'}
          </span>
        </footer>
      </div>
    </div>
  );
}
