import { NavLink } from 'react-router-dom';
import { ChevronLeft, ChevronRight, Layers, X } from 'lucide-react';
import { AnimatePresence, motion } from 'framer-motion';

import { ERP_NAV_GROUPS } from './navigationConfig';
import { useAuthStore } from '@/store/authStore';
import { useUiStore } from '@/store/uiStore';

function SidebarContent({ collapsed, onNavigate }) {
  const hasPermission = useAuthStore((s) => s.hasPermission);
  const toggleSidebarCollapsed = useUiStore((s) => s.toggleSidebarCollapsed);

  return (
    <div className="flex h-full flex-col bg-navy-950 text-slate-200 select-none">
      <div className="flex h-16 items-center justify-between px-4 border-b border-white/10 shrink-0">
        <div className="flex items-center gap-2.5 overflow-hidden">
          <div className="h-9 w-9 rounded-xl bg-blue-600 flex items-center justify-center text-white shrink-0 shadow-md">
            <Layers className="h-5 w-5" />
          </div>
          {!collapsed && (
            <div className="truncate">
              <p className="text-sm font-extrabold tracking-tight text-white">ERP.APsolutions</p>
              <p className="text-[11px] text-blue-300/80 truncate">Enterprise SaaS</p>
            </div>
          )}
        </div>
        <button
          type="button"
          onClick={toggleSidebarCollapsed}
          aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          className="hidden lg:inline-flex h-7 w-7 items-center justify-center rounded-lg text-slate-400 hover:bg-white/10 hover:text-white cursor-pointer"
        >
          {collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
        </button>
      </div>

      <nav className="flex-1 overflow-y-auto px-2.5 py-4 space-y-5" aria-label="Main ERP navigation">
        {ERP_NAV_GROUPS.map((section) => {
          const visibleItems = section.items.filter((item) => hasPermission(item.module, 'view'));
          if (visibleItems.length === 0) return null;

          return (
            <div key={section.group}>
              {!collapsed && (
                <p className="px-3 mb-1.5 text-[10px] font-bold uppercase tracking-wider text-slate-400">
                  {section.group}
                </p>
              )}
              <div className="space-y-0.5">
                {visibleItems.map((item) => {
                  const Icon = item.icon;
                  return (
                    <NavLink
                      key={item.path}
                      to={item.path}
                      onClick={onNavigate}
                      title={collapsed ? item.label : undefined}
                      className={({ isActive }) =>
                        `group flex items-center gap-3 rounded-xl px-3 py-2 text-sm font-medium transition-all ${
                          isActive
                            ? 'bg-blue-600 text-white shadow-sm shadow-blue-900/40'
                            : 'text-slate-300 hover:bg-white/8 hover:text-white'
                        }`
                      }
                    >
                      <Icon className="h-4 w-4 shrink-0" />
                      {!collapsed && <span className="truncate">{item.label}</span>}
                    </NavLink>
                  );
                })}
              </div>
            </div>
          );
        })}
      </nav>
    </div>
  );
}

export default function Sidebar() {
  const sidebarCollapsed = useUiStore((s) => s.sidebarCollapsed);
  const mobileSidebarOpen = useUiStore((s) => s.mobileSidebarOpen);
  const setMobileSidebarOpen = useUiStore((s) => s.setMobileSidebarOpen);

  return (
    <>
      <aside
        className={`hidden lg:block shrink-0 transition-all duration-200 border-r border-slate-800 ${
          sidebarCollapsed ? 'w-[72px]' : 'w-64'
        }`}
      >
        <SidebarContent collapsed={sidebarCollapsed} />
      </aside>

      <AnimatePresence>
        {mobileSidebarOpen && (
          <div className="fixed inset-0 z-50 lg:hidden flex">
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              onClick={() => setMobileSidebarOpen(false)}
              className="fixed inset-0 bg-slate-950/60 backdrop-blur-xs"
            />
            <motion.aside
              initial={{ x: -272 }}
              animate={{ x: 0 }}
              exit={{ x: -272 }}
              transition={{ type: 'tween', duration: 0.2 }}
              className="relative z-10 w-64 h-full shadow-2xl"
            >
              <button
                type="button"
                aria-label="Close mobile menu"
                onClick={() => setMobileSidebarOpen(false)}
                className="absolute right-3 top-4 z-20 rounded-lg p-1 text-slate-300 hover:bg-white/10"
              >
                <X className="h-5 w-5" />
              </button>
              <SidebarContent collapsed={false} onNavigate={() => setMobileSidebarOpen(false)} />
            </motion.aside>
          </div>
        )}
      </AnimatePresence>
    </>
  );
}
