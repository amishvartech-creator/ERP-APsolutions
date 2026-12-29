import { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import toast from 'react-hot-toast';
import {
  Bell,
  Building2,
  ChevronDown,
  LogOut,
  Menu,
  Moon,
  Plus,
  Search,
  Sun,
  User,
} from 'lucide-react';

import { QUICK_ACTIONS } from './navigationConfig';
import { authService } from '@/services/authService';
import { notificationService } from '@/services/systemService';
import { useAuthStore } from '@/store/authStore';
import { useUiStore } from '@/store/uiStore';

export default function Topbar() {
  const navigate = useNavigate();
  const {
    user,
    roles,
    activeCompany,
    companies,
    refreshToken,
    setActiveCompany,
    setMeContext,
    clearAuth,
    hasPermission,
  } = useAuthStore();
  const { theme, toggleTheme, setMobileSidebarOpen, setSearchOpen } = useUiStore();

  const [quickOpen, setQuickOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const [unreadAlerts, setUnreadAlerts] = useState([]);
  const [unreadCount, setUnreadCount] = useState(0);

  useEffect(() => {
    if (!activeCompany?.id || !hasPermission('notifications', 'view')) return;
    notificationService
      .list({ is_read: false })
      .then((res) => {
        setUnreadCount(res?.unread_count || 0);
        setUnreadAlerts((res?.items || []).slice(0, 5));
      })
      .catch(() => {});
  }, [activeCompany?.id, hasPermission]);

  const visibleQuickActions = QUICK_ACTIONS.filter((a) => hasPermission(a.module, 'create'));

  const handleCompanySwitch = async (companyId) => {
    const chosen = companies.find((c) => c.id === Number(companyId));
    if (!chosen) return;
    setActiveCompany(chosen);
    try {
      const me = await authService.getMe();
      setMeContext(me);
      toast.success(`Switched company to ${chosen.name}`);
    } catch {
      toast.error('Failed to switch company context');
    }
  };

  const handleLogout = async () => {
    try {
      await authService.logout(refreshToken);
    } catch {
      // Clear local session regardless
    } finally {
      clearAuth();
      toast.success('Signed out');
      navigate('/login');
    }
  };

  return (
    <header className="sticky top-0 z-30 h-16 bg-white/90 dark:bg-slate-900/90 backdrop-blur border-b border-slate-200 dark:border-slate-800 px-4 lg:px-6 flex items-center justify-between gap-3">
      <div className="flex items-center gap-3 min-w-0">
        <button
          type="button"
          onClick={() => setMobileSidebarOpen(true)}
          aria-label="Open navigation menu"
          className="lg:hidden rounded-xl p-2 text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800 cursor-pointer"
        >
          <Menu className="h-5 w-5" />
        </button>

        <button
          type="button"
          onClick={() => setSearchOpen(true)}
          className="flex items-center gap-2.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800/80 px-3 py-1.5 text-sm text-slate-500 hover:border-blue-400 transition w-44 sm:w-64 md:w-80 cursor-pointer"
        >
          <Search className="h-4 w-4 shrink-0" />
          <span className="truncate text-left flex-1">Search ERP...</span>
          <kbd className="hidden sm:inline-block rounded bg-white dark:bg-slate-700 px-1.5 py-0.5 text-[10px] font-semibold text-slate-400 border border-slate-200 dark:border-slate-600">
            Ctrl K
          </kbd>
        </button>
      </div>

      <div className="flex items-center gap-2">
        {companies.length > 0 && (
          <div className="hidden md:flex items-center gap-1.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-2.5 py-1.5">
            <Building2 className="h-4 w-4 text-blue-700 dark:text-blue-400" />
            <select
              aria-label="Active company"
              value={activeCompany?.id || ''}
              onChange={(e) => handleCompanySwitch(e.target.value)}
              className="bg-transparent text-xs font-semibold text-slate-800 dark:text-slate-100 outline-none cursor-pointer"
            >
              {companies.map((c) => (
                <option key={c.id} value={c.id} className="dark:bg-slate-900">
                  {c.name} ({c.code})
                </option>
              ))}
            </select>
          </div>
        )}

        {visibleQuickActions.length > 0 && (
          <div className="relative">
            <button
              type="button"
              onClick={() => {
                setQuickOpen((v) => !v);
                setNotifOpen(false);
                setProfileOpen(false);
              }}
              className="inline-flex items-center gap-1.5 erp-gradient-navy text-white rounded-xl px-3 py-1.5 text-xs font-semibold shadow-sm hover:opacity-95 cursor-pointer"
            >
              <Plus className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">Quick Create</span>
            </button>
            {quickOpen && (
              <div className="absolute right-0 mt-2 w-56 erp-card p-1.5 shadow-xl z-40">
                {visibleQuickActions.map((act) => {
                  const Icon = act.icon;
                  return (
                    <button
                      key={act.path}
                      type="button"
                      onClick={() => {
                        setQuickOpen(false);
                        navigate(act.path);
                      }}
                      className="w-full flex items-center gap-2.5 rounded-lg px-3 py-2 text-xs font-medium text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 cursor-pointer"
                    >
                      <Icon className="h-4 w-4 text-blue-600" />
                      <span>{act.label}</span>
                    </button>
                  );
                })}
              </div>
            )}
          </div>
        )}

        <button
          type="button"
          onClick={toggleTheme}
          aria-label="Toggle dark or light mode"
          className="rounded-xl p-2 text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800 cursor-pointer"
        >
          {theme === 'dark' ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
        </button>

        <div className="relative">
          <button
            type="button"
            onClick={() => {
              setNotifOpen((v) => !v);
              setQuickOpen(false);
              setProfileOpen(false);
            }}
            aria-label="Notifications"
            className="relative rounded-xl p-2 text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800 cursor-pointer"
          >
            <Bell className="h-4 w-4" />
            {unreadCount > 0 && (
              <span className="absolute -right-0.5 -top-0.5 min-w-4 h-4 rounded-full bg-blue-600 px-1 text-[10px] font-bold text-white flex items-center justify-center">
                {unreadCount > 9 ? '9+' : unreadCount}
              </span>
            )}
          </button>
          {notifOpen && (
            <div className="absolute right-0 mt-2 w-80 erp-card p-3 shadow-xl z-40">
              <div className="flex items-center justify-between pb-2 border-b border-slate-100 dark:border-slate-800">
                <span className="text-xs font-bold">Notification Center ({unreadCount})</span>
                <Link
                  to="/notifications"
                  onClick={() => setNotifOpen(false)}
                  className="text-[11px] font-semibold text-blue-600 hover:underline"
                >
                  View all
                </Link>
              </div>
              {unreadAlerts.length === 0 ? (
                <p className="py-4 text-center text-xs text-slate-500">
                  No unread alerts. Everything is up to date.
                </p>
              ) : (
                <div className="divide-y divide-slate-100 dark:divide-slate-800 max-h-60 overflow-y-auto">
                  {unreadAlerts.map((n) => (
                    <Link
                      key={n.id}
                      to="/notifications"
                      onClick={() => setNotifOpen(false)}
                      className="block py-2 hover:bg-slate-50 dark:hover:bg-slate-800/50 rounded-lg px-1.5"
                    >
                      <p className="text-xs font-semibold truncate">{n.title}</p>
                      <p className="text-[11px] text-slate-500 truncate">{n.message}</p>
                    </Link>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>

        <div className="relative">
          <button
            type="button"
            onClick={() => {
              setProfileOpen((v) => !v);
              setQuickOpen(false);
              setNotifOpen(false);
            }}
            className="flex items-center gap-2 rounded-xl border border-slate-200 dark:border-slate-700 px-2.5 py-1 hover:bg-slate-50 dark:hover:bg-slate-800 cursor-pointer"
          >
            <div className="h-7 w-7 rounded-lg bg-navy-900 text-white text-xs font-bold flex items-center justify-center">
              {user?.full_name?.[0]?.toUpperCase() || 'U'}
            </div>
            <div className="hidden sm:block text-left">
              <p className="text-xs font-semibold text-slate-800 dark:text-slate-100 leading-tight max-w-28 truncate">
                {user?.full_name}
              </p>
              <p className="text-[10px] text-slate-500 leading-tight">{roles[0] || 'User'}</p>
            </div>
            <ChevronDown className="h-3.5 w-3.5 text-slate-400" />
          </button>

          {profileOpen && (
            <div className="absolute right-0 mt-2 w-52 erp-card p-1.5 shadow-xl z-40">
              <Link
                to="/profile"
                onClick={() => setProfileOpen(false)}
                className="flex items-center gap-2 rounded-lg px-3 py-2 text-xs font-medium hover:bg-slate-100 dark:hover:bg-slate-800"
              >
                <User className="h-4 w-4 text-blue-600" />
                <span>Profile & Security</span>
              </Link>
              <button
                type="button"
                onClick={handleLogout}
                className="w-full flex items-center gap-2 rounded-lg px-3 py-2 text-xs font-medium text-rose-600 hover:bg-rose-50 dark:hover:bg-rose-950/40 cursor-pointer"
              >
                <LogOut className="h-4 w-4" />
                <span>Sign Out</span>
              </button>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}
