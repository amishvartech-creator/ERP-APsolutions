import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { AnimatePresence, motion } from 'framer-motion';
import { ArrowRight, Database, Search, X } from 'lucide-react';

import { ERP_NAV_GROUPS, QUICK_ACTIONS } from './navigationConfig';
import { dashboardService } from '@/services/dashboardService';
import { useAuthStore } from '@/store/authStore';
import { useUiStore } from '@/store/uiStore';

export default function GlobalSearchModal() {
  const searchOpen = useUiStore((s) => s.searchOpen);
  const setSearchOpen = useUiStore((s) => s.setSearchOpen);
  const hasPermission = useAuthStore((s) => s.hasPermission);
  const [query, setQuery] = useState('');
  const [liveHits, setLiveHits] = useState([]);
  const navigate = useNavigate();

  useEffect(() => {
    const onKeyDown = (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setSearchOpen(!searchOpen);
      } else if (e.key === 'Escape' && searchOpen) {
        setSearchOpen(false);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [searchOpen, setSearchOpen]);

  useEffect(() => {
    const trimmed = query.trim();
    if (!searchOpen || trimmed.length < 2) {
      setLiveHits([]);
      return;
    }
    let active = true;
    const timer = setTimeout(() => {
      dashboardService
        .globalSearch(trimmed)
        .then((hits) => {
          if (active) setLiveHits(hits || []);
        })
        .catch(() => {
          if (active) setLiveHits([]);
        });
    }, 200);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [query, searchOpen]);

  const searchableItems = [
    ...ERP_NAV_GROUPS.flatMap((g) => g.items).filter((i) => hasPermission(i.module, 'view')),
    ...QUICK_ACTIONS.filter((q) => hasPermission(q.module, 'create')).map((q) => ({
      ...q,
      description: 'Quick create workflow',
    })),
  ];

  const filtered = searchableItems.filter(
    (item) =>
      item.label.toLowerCase().includes(query.toLowerCase()) ||
      item.description?.toLowerCase().includes(query.toLowerCase())
  );

  const handleSelect = (path) => {
    setSearchOpen(false);
    setQuery('');
    navigate(path);
  };

  return (
    <AnimatePresence>
      {searchOpen && (
        <div className="fixed inset-0 z-50 flex items-start justify-center pt-20 px-4">
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={() => setSearchOpen(false)}
            className="fixed inset-0 bg-slate-950/50 backdrop-blur-xs"
          />
          <motion.div
            initial={{ opacity: 0, scale: 0.96, y: -8 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.96, y: -8 }}
            className="relative z-10 w-full max-w-xl erp-card overflow-hidden shadow-2xl"
          >
            <div className="flex items-center gap-3 px-4 py-3 border-b border-slate-200 dark:border-slate-800">
              <Search className="h-4 w-4 text-slate-400" />
              <input
                autoFocus
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search ERP modules, actions, or settings..."
                className="flex-1 bg-transparent text-sm outline-none text-slate-900 dark:text-white"
              />
              <button
                type="button"
                onClick={() => setSearchOpen(false)}
                className="text-slate-400 hover:text-slate-600 cursor-pointer"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="max-h-80 overflow-y-auto p-2 space-y-1">
              {filtered.length === 0 && liveHits.length === 0 ? (
                <p className="py-8 text-center text-sm text-slate-500">
                  No matching modules, actions, or records found.
                </p>
              ) : (
                <>
                  {liveHits.length > 0 && (
                    <div className="px-2 pt-1 pb-2 space-y-1">
                      <p className="text-[10px] uppercase font-bold tracking-wider text-slate-400 px-1">
                        Live Records
                      </p>
                      {liveHits.map((hit, idx) => (
                        <button
                          key={`hit-${hit.type}-${idx}`}
                          type="button"
                          onClick={() => handleSelect(hit.path)}
                          className="w-full flex items-center justify-between rounded-xl px-3 py-2 text-left hover:bg-slate-100 dark:hover:bg-slate-800 transition cursor-pointer"
                        >
                          <div className="flex items-center gap-3">
                            <div className="h-8 w-8 rounded-lg bg-emerald-50 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300 flex items-center justify-center">
                              <Database className="h-4 w-4" />
                            </div>
                            <div>
                              <p className="text-sm font-semibold text-slate-800 dark:text-slate-100">
                                {hit.label}{' '}
                                <span className="ml-1 rounded bg-slate-100 dark:bg-slate-800 px-1.5 py-0.5 text-[10px] font-medium text-slate-500">
                                  {hit.type}
                                </span>
                              </p>
                              <p className="text-xs text-slate-500 line-clamp-1">{hit.subtitle}</p>
                            </div>
                          </div>
                          <ArrowRight className="h-4 w-4 text-slate-400" />
                        </button>
                      ))}
                    </div>
                  )}
                  {filtered.map((item, idx) => {
                  const Icon = item.icon;
                  return (
                    <button
                      key={`${item.path}-${idx}`}
                      type="button"
                      onClick={() => handleSelect(item.path)}
                      className="w-full flex items-center justify-between rounded-xl px-3 py-2.5 text-left hover:bg-slate-100 dark:hover:bg-slate-800 transition cursor-pointer"
                    >
                      <div className="flex items-center gap-3">
                        <div className="h-8 w-8 rounded-lg bg-blue-50 text-blue-700 dark:bg-blue-950/60 dark:text-blue-300 flex items-center justify-center">
                          <Icon className="h-4 w-4" />
                        </div>
                        <div>
                          <p className="text-sm font-semibold text-slate-800 dark:text-slate-100">
                            {item.label}
                          </p>
                          <p className="text-xs text-slate-500 line-clamp-1">{item.description}</p>
                        </div>
                      </div>
                      <ArrowRight className="h-4 w-4 text-slate-400" />
                    </button>
                  );
                })}
                </>
              )}
            </div>
          </motion.div>
        </div>
      )}
    </AnimatePresence>
  );
}
