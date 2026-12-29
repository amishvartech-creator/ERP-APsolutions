import { motion } from 'framer-motion';
import { Layers, ShieldCheck, CheckCircle2 } from 'lucide-react';

export default function AuthShell({ title, subtitle, children }) {
  return (
    <div className="min-h-screen grid lg:grid-cols-12 bg-slate-50 dark:bg-slate-950">
      <div className="hidden lg:flex lg:col-span-5 erp-gradient-navy text-white p-10 flex-col justify-between relative overflow-hidden">
        <div className="absolute -right-24 -top-24 h-80 w-80 rounded-full bg-white/5 blur-2xl" />
        <div className="absolute -left-24 -bottom-24 h-80 w-80 rounded-full bg-blue-400/10 blur-2xl" />

        <div className="relative z-10 flex items-center gap-3">
          <div className="h-11 w-11 rounded-xl bg-white/15 backdrop-blur flex items-center justify-center border border-white/20">
            <Layers className="h-6 w-6 text-white" />
          </div>
          <div>
            <p className="text-xs font-semibold uppercase tracking-widest text-blue-200">
              Enterprise SaaS Suite
            </p>
            <h1 className="text-xl font-bold tracking-tight">ERP.APsolutions</h1>
          </div>
        </div>

        <div className="relative z-10 space-y-6 my-auto">
          <h2 className="text-3xl font-extrabold leading-tight">
            Unified Operations, Double-Entry Finance & Real-Time Inventory.
          </h2>
          <p className="text-blue-100/90 text-sm leading-relaxed">
            Built for multi-company enterprises, distributors, retailers, and manufacturers with
            GST-ready billing, warehouse control, HRM, and strict RBAC governance.
          </p>
          <div className="space-y-3 pt-2">
            {[
              'Multi-company isolation & role-based permissions',
              'Automated double-entry accounting & perpetual stock',
              'GST invoicing, payroll slips & real-time BI exports',
            ].map((item) => (
              <div key={item} className="flex items-center gap-2.5 text-sm text-blue-100">
                <CheckCircle2 className="h-4 w-4 text-emerald-300 shrink-0" />
                <span>{item}</span>
              </div>
            ))}
          </div>
        </div>

        <div className="relative z-10 flex items-center gap-2 text-xs text-blue-200/80">
          <ShieldCheck className="h-4 w-4" />
          <span>Argon2id + JWT Session Rotation + Audit Trail</span>
        </div>
      </div>

      <div className="lg:col-span-7 flex items-center justify-center p-6 sm:p-10">
        <motion.div
          initial={{ opacity: 0, y: 14 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.3 }}
          className="w-full max-w-md erp-card p-8"
        >
          <div className="mb-6">
            <div className="lg:hidden flex items-center gap-2.5 mb-4">
              <div className="erp-gradient-navy h-9 w-9 rounded-lg flex items-center justify-center text-white">
                <Layers className="h-5 w-5" />
              </div>
              <span className="font-bold text-lg text-slate-900 dark:text-white">
                ERP.APsolutions
              </span>
            </div>
            <h2 className="text-2xl font-bold text-slate-900 dark:text-white">{title}</h2>
            {subtitle && (
              <p className="mt-1.5 text-sm text-slate-500 dark:text-slate-400">{subtitle}</p>
            )}
          </div>
          {children}
        </motion.div>
      </div>
    </div>
  );
}
