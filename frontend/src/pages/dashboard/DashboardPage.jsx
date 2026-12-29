import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Activity, ArrowUpRight, Building2, Database, ShieldCheck } from 'lucide-react';

import apiClient from '@/services/apiClient';
import { useAuthStore } from '@/store/authStore';
import { ERP_NAV_GROUPS } from '@/components/layout/navigationConfig';

export default function DashboardPage() {
  const { user, activeCompany, roles, permissions, hasPermission } = useAuthStore();
  const [readiness, setReadiness] = useState(null);

  useEffect(() => {
    let active = true;
    apiClient
      .get('/health/ready')
      .then((res) => {
        if (active) setReadiness(res.data);
      })
      .catch(() => {
        if (active) setReadiness({ status: 'degraded' });
      });
    return () => {
      active = false;
    };
  }, []);

  const accessibleModules = ERP_NAV_GROUPS.flatMap((g) => g.items).filter(
    (item) => item.path !== '/dashboard' && hasPermission(item.module, 'view')
  );

  return (
    <div className="space-y-6">
      <div className="erp-gradient-navy rounded-2xl p-6 text-white shadow-lg flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-widest text-blue-200">
            Executive ERP Workspace
          </p>
          <h2 className="mt-1 text-2xl font-bold">Welcome, {user?.full_name}</h2>
          <p className="mt-1 text-sm text-blue-100/90">
            Operating in <strong>{activeCompany?.name}</strong> ({activeCompany?.code}) · Financial
            Year {activeCompany?.financial_year}
          </p>
        </div>

        <div className="flex flex-wrap gap-3">
          <div className="rounded-xl bg-white/10 backdrop-blur px-4 py-2.5 border border-white/15">
            <p className="text-[11px] text-blue-200 uppercase">Database Status</p>
            <p className="text-sm font-bold flex items-center gap-1.5 mt-0.5">
              <Database className="h-4 w-4 text-emerald-300" />
              <span>{readiness?.status === 'ready' ? 'Connected' : 'Checking...'}</span>
            </p>
          </div>
          <div className="rounded-xl bg-white/10 backdrop-blur px-4 py-2.5 border border-white/15">
            <p className="text-[11px] text-blue-200 uppercase">Access Role</p>
            <p className="text-sm font-bold flex items-center gap-1.5 mt-0.5">
              <ShieldCheck className="h-4 w-4 text-blue-200" />
              <span>{roles.join(', ')}</span>
            </p>
          </div>
        </div>
      </div>

      <div className="grid sm:grid-cols-3 gap-4">
        <div className="erp-card p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-slate-500 uppercase">Active Tenant</span>
            <Building2 className="h-4 w-4 text-blue-600" />
          </div>
          <p className="mt-2 text-lg font-bold">{activeCompany?.name}</p>
          <p className="text-xs text-slate-500 mt-1">
            Currency: {activeCompany?.currency} ({activeCompany?.currency_symbol})
          </p>
        </div>

        <div className="erp-card p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-slate-500 uppercase">RBAC Grants</span>
            <ShieldCheck className="h-4 w-4 text-emerald-600" />
          </div>
          <p className="mt-2 text-lg font-bold">{permissions.length} Permissions</p>
          <p className="text-xs text-slate-500 mt-1">
            Enforced on every API endpoint & sidebar route
          </p>
        </div>

        <div className="erp-card p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-slate-500 uppercase">Analytics Pipeline</span>
            <Activity className="h-4 w-4 text-indigo-600" />
          </div>
          <p className="mt-2 text-lg font-bold">Step 9 Ready</p>
          <p className="text-xs text-slate-500 mt-1">
            Live SQL KPIs & Recharts widgets connect in the next phase
          </p>
        </div>
      </div>

      <div>
        <h3 className="text-sm font-bold uppercase tracking-wider text-slate-500 mb-3">
          Permitted ERP Modules ({accessibleModules.length})
        </h3>
        <div className="grid sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
          {accessibleModules.map((mod) => {
            const Icon = mod.icon;
            return (
              <Link
                key={mod.path}
                to={mod.path}
                className="erp-card p-4 hover:border-blue-500/60 hover:-translate-y-0.5 transition group flex flex-col justify-between"
              >
                <div>
                  <div className="flex items-center justify-between mb-3">
                    <div className="h-9 w-9 rounded-xl bg-blue-50 text-blue-700 dark:bg-blue-950/60 dark:text-blue-300 flex items-center justify-center">
                      <Icon className="h-4 w-4" />
                    </div>
                    <ArrowUpRight className="h-4 w-4 text-slate-400 group-hover:text-blue-600 transition" />
                  </div>
                  <h4 className="font-bold text-sm text-slate-900 dark:text-white">{mod.label}</h4>
                  <p className="mt-1 text-xs text-slate-500 line-clamp-2">{mod.description}</p>
                </div>
                <span className="mt-3 text-[11px] font-semibold text-blue-700 dark:text-blue-400">
                  {mod.step}
                </span>
              </Link>
            );
          })}
        </div>
      </div>
    </div>
  );
}
