import { useAuthStore } from '@/store/authStore';

export default function ModuleRouteFrame({ item }) {
  const permissions = useAuthStore((s) => s.permissions);
  const user = useAuthStore((s) => s.user);
  const Icon = item.icon;

  const moduleActions = ['view', 'create', 'edit', 'delete', 'approve', 'export', 'print'].filter(
    (act) => user?.is_super_admin || permissions.includes(`${item.module}:${act}`)
  );

  return (
    <div className="erp-card p-8 space-y-5">
      <div className="flex items-start gap-4">
        <div className="erp-gradient-navy h-12 w-12 rounded-2xl flex items-center justify-center text-white shrink-0">
          <Icon className="h-6 w-6" />
        </div>
        <div>
          <span className="inline-block rounded-full bg-blue-50 dark:bg-blue-950/60 px-2.5 py-0.5 text-xs font-semibold text-blue-700 dark:text-blue-300">
            Scheduled Implementation: {item.step}
          </span>
          <h2 className="mt-2 text-xl font-bold text-slate-900 dark:text-white">{item.label}</h2>
          <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">{item.description}</p>
        </div>
      </div>

      <div className="border-t border-slate-200 dark:border-slate-800 pt-4">
        <p className="text-xs font-semibold uppercase tracking-wider text-slate-500 mb-2">
          Your Active RBAC Permissions on {item.module}
        </p>
        <div className="flex flex-wrap gap-2">
          {moduleActions.map((act) => (
            <span
              key={act}
              className="rounded-lg border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-xs font-semibold text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-300"
            >
              {item.module}:{act}
            </span>
          ))}
        </div>
      </div>
    </div>
  );
}
