import { useEffect } from 'react';
import { Routes, Route, Navigate } from 'react-router-dom';
import AOS from 'aos';
import { motion } from 'framer-motion';
import { ShieldCheck, Layers, ArrowRight } from 'lucide-react';

function SystemBootstrapPage() {
  useEffect(() => {
    AOS.init({ duration: 500, once: true });
  }, []);

  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-50 via-white to-blue-50/60 dark:from-slate-950 dark:via-slate-900 dark:to-navy-950 flex items-center justify-center p-6">
      <motion.div
        initial={{ opacity: 0, y: 16 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.35 }}
        className="erp-card max-w-2xl w-full p-8 md:p-10"
      >
        <div className="flex items-center gap-3 mb-6">
          <div className="erp-gradient-navy h-12 w-12 rounded-xl flex items-center justify-center text-white shadow-md">
            <Layers className="h-6 w-6" />
          </div>
          <div>
            <span className="text-xs font-semibold uppercase tracking-widest text-blue-700 dark:text-blue-400">
              Enterprise Resource Planning SaaS
            </span>
            <h1 className="text-2xl font-bold text-slate-900 dark:text-white">
              ERP.APsolutions
            </h1>
          </div>
        </div>

        <p className="text-slate-600 dark:text-slate-300 leading-relaxed mb-6">
          Frontend workspace initialized with React, Vite, Tailwind CSS v4, React Router,
          Zustand, TanStack Table, Recharts, Zod, and Framer Motion.
        </p>

        <div className="flex items-center justify-between rounded-xl bg-slate-50 dark:bg-slate-800/70 px-4 py-3 border border-slate-200/70 dark:border-slate-700">
          <div className="flex items-center gap-2.5 text-sm font-medium text-emerald-700 dark:text-emerald-400">
            <ShieldCheck className="h-5 w-5" />
            <span>Step 3 Frontend Shell Verified</span>
          </div>
          <span className="inline-flex items-center gap-1 text-xs font-semibold text-navy-800 dark:text-blue-300">
            Ready for API Integration <ArrowRight className="h-3.5 w-3.5" />
          </span>
        </div>
      </motion.div>
    </div>
  );
}

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<SystemBootstrapPage />} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
