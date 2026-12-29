import { Link, useLocation } from 'react-router-dom';
import { ChevronRight, Home } from 'lucide-react';
import { ROUTE_TITLES } from './navigationConfig';

export default function Breadcrumbs() {
  const { pathname } = useLocation();
  const title = ROUTE_TITLES[pathname] || 'Workspace';

  return (
    <div className="flex items-center justify-between gap-4 mb-5">
      <div>
        <nav aria-label="Breadcrumb" className="flex items-center gap-1.5 text-xs text-slate-500">
          <Link to="/dashboard" className="inline-flex items-center gap-1 hover:text-blue-600">
            <Home className="h-3.5 w-3.5" />
            <span>Home</span>
          </Link>
          <ChevronRight className="h-3.5 w-3.5" />
          <span className="font-semibold text-slate-800 dark:text-slate-200">{title}</span>
        </nav>
        <h1 className="mt-1 text-xl sm:text-2xl font-bold text-slate-900 dark:text-white tracking-tight">
          {title}
        </h1>
      </div>
    </div>
  );
}
