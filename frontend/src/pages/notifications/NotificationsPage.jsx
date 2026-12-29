import { useCallback, useEffect, useState } from 'react';
import dayjs from 'dayjs';
import toast from 'react-hot-toast';
import {
  Bell,
  CheckCheck,
  CheckCircle2,
  Megaphone,
  RefreshCw,
  Search,
  Trash2,
} from 'lucide-react';

import { notificationService } from '@/services/systemService';
import { extractErrorMessage } from '@/services/apiClient';
import { useAuthStore } from '@/store/authStore';
import Modal from '@/components/common/Modal';

const CATEGORIES = [
  { id: '', label: 'All Alerts' },
  { id: 'LOW_STOCK', label: 'Low Stock' },
  { id: 'SALES_ORDER', label: 'Sales Orders' },
  { id: 'PURCHASE_ORDER', label: 'Purchase Orders' },
  { id: 'APPROVAL', label: 'Pending Approvals' },
  { id: 'PAYMENT_DUE', label: 'Payment Due' },
  { id: 'OVERDUE_INVOICE', label: 'Overdue Invoices' },
  { id: 'LEAVE', label: 'Leave Requests' },
  { id: 'PAYROLL', label: 'Payroll Updates' },
  { id: 'SYSTEM', label: 'System Alerts' },
];

export default function NotificationsPage() {
  const { activeCompany, hasPermission } = useAuthStore();
  const [data, setData] = useState({ unread_count: 0, items: [] });
  const [category, setCategory] = useState('');
  const [readFilter, setReadFilter] = useState('');
  const [search, setSearch] = useState('');

  const [alertModalOpen, setAlertModalOpen] = useState(false);
  const [alertForm, setAlertForm] = useState({ category: 'SYSTEM', title: '', message: '' });

  const loadNotifications = useCallback(async () => {
    try {
      const res = await notificationService.list({
        category: category || undefined,
        is_read: readFilter === '' ? undefined : readFilter === 'true',
        search: search || undefined,
      });
      setData(res || { unread_count: 0, items: [] });
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  }, [category, readFilter, search, activeCompany?.id]);

  useEffect(() => {
    loadNotifications();
  }, [loadNotifications]);

  const handleScanLive = async () => {
    try {
      const res = await notificationService.scanLive();
      toast.success(`Live scan complete (${res.new_alerts} new alert(s))`);
      loadNotifications();
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  const handleCreateSystemAlert = async (e) => {
    e.preventDefault();
    try {
      await notificationService.createSystemAlert(alertForm);
      toast.success('System alert published');
      setAlertModalOpen(false);
      setAlertForm({ category: 'SYSTEM', title: '', message: '' });
      loadNotifications();
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  return (
    <div className="space-y-5">
      <div className="erp-card p-4 flex flex-col lg:flex-row lg:items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="h-10 w-10 rounded-xl erp-gradient-navy text-white flex items-center justify-center">
            <Bell className="h-5 w-5" />
          </div>
          <div>
            <h2 className="font-bold text-base">Notification Center</h2>
            <p className="text-xs text-slate-500">
              {data.unread_count} unread alert(s) across inventory, finance, approvals, and HR
            </p>
          </div>
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={handleScanLive}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-xs font-semibold cursor-pointer"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Scan Live Alerts
          </button>
          {hasPermission('notifications', 'edit') && (
            <>
              <button
                type="button"
                onClick={async () => {
                  await notificationService.markAllRead();
                  toast.success('All notifications marked read');
                  loadNotifications();
                }}
                className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-xs font-semibold cursor-pointer"
              >
                <CheckCheck className="h-3.5 w-3.5 text-emerald-600" /> Mark All Read
              </button>
              <button
                type="button"
                onClick={() => setAlertModalOpen(true)}
                className="inline-flex items-center gap-1.5 erp-gradient-navy text-white rounded-xl px-3.5 py-1.5 text-xs font-semibold cursor-pointer"
              >
                <Megaphone className="h-3.5 w-3.5" /> Broadcast Alert
              </button>
            </>
          )}
        </div>
      </div>

      <div className="erp-card p-3 flex flex-wrap gap-2 items-center">
        <select
          value={category}
          onChange={(e) => setCategory(e.target.value)}
          className="rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-1.5 text-xs"
        >
          {CATEGORIES.map((c) => (
            <option key={c.id} value={c.id}>
              {c.label}
            </option>
          ))}
        </select>
        <select
          value={readFilter}
          onChange={(e) => setReadFilter(e.target.value)}
          className="rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-1.5 text-xs"
        >
          <option value="">All Status</option>
          <option value="false">Unread Only</option>
          <option value="true">Read History</option>
        </select>
        <div className="relative flex-1 min-w-52">
          <Search className="h-3.5 w-3.5 absolute left-3 top-2.5 text-slate-400" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search notification title or message..."
            className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 pl-8 pr-3 py-1.5 text-xs"
          />
        </div>
      </div>

      <div className="space-y-2.5">
        {data.items.map((n) => (
          <div
            key={n.id}
            className={`erp-card p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3 ${
              !n.is_read ? 'border-l-4 border-l-blue-600' : 'opacity-80'
            }`}
          >
            <div className="space-y-1">
              <div className="flex items-center gap-2">
                <span className="rounded-full bg-slate-100 dark:bg-slate-800 px-2 py-0.5 text-[10px] font-bold">
                  {n.category}
                </span>
                <span className="font-bold text-sm">{n.title}</span>
                {!n.is_read && (
                  <span className="h-2 w-2 rounded-full bg-blue-600" title="Unread" />
                )}
              </div>
              <p className="text-xs text-slate-600 dark:text-slate-300">{n.message}</p>
              <p className="text-[11px] text-slate-400">
                {dayjs(n.created_at).format('DD MMM YYYY HH:mm')}
              </p>
            </div>

            {hasPermission('notifications', 'edit') && (
              <div className="flex items-center gap-1.5 shrink-0">
                <button
                  type="button"
                  onClick={async () => {
                    await notificationService.toggleRead(n.id, !n.is_read);
                    loadNotifications();
                  }}
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-200 dark:border-slate-700 px-2.5 py-1 text-xs font-semibold cursor-pointer"
                >
                  <CheckCircle2 className="h-3.5 w-3.5 text-blue-600" />
                  {n.is_read ? 'Mark Unread' : 'Mark Read'}
                </button>
                <button
                  type="button"
                  onClick={async () => {
                    await notificationService.remove(n.id);
                    loadNotifications();
                  }}
                  className="rounded-lg border border-slate-200 dark:border-slate-700 p-1.5 text-slate-400 hover:text-rose-600 cursor-pointer"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            )}
          </div>
        ))}
        {data.items.length === 0 && (
          <div className="erp-card p-8 text-center text-sm text-slate-400">
            No notifications match your current filters.
          </div>
        )}
      </div>

      <Modal open={alertModalOpen} onClose={() => setAlertModalOpen(false)} title="Broadcast System Alert">
        <form onSubmit={handleCreateSystemAlert} className="space-y-3">
          <select
            value={alertForm.category}
            onChange={(e) => setAlertForm({ ...alertForm, category: e.target.value })}
            className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm"
          >
            <option value="SYSTEM">System Alert</option>
            <option value="PAYMENT_DUE">Payment Due</option>
            <option value="APPROVAL">Pending Approval</option>
          </select>
          <input
            required
            placeholder="Alert Title"
            value={alertForm.title}
            onChange={(e) => setAlertForm({ ...alertForm, title: e.target.value })}
            className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm"
          />
          <textarea
            required
            rows={3}
            placeholder="Alert message..."
            value={alertForm.message}
            onChange={(e) => setAlertForm({ ...alertForm, message: e.target.value })}
            className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm"
          />
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setAlertModalOpen(false)} className="rounded-xl border border-slate-300 dark:border-slate-700 px-4 py-2 text-xs font-semibold cursor-pointer">Cancel</button>
            <button type="submit" className="erp-gradient-navy text-white rounded-xl px-5 py-2 text-xs font-semibold cursor-pointer">Publish Alert</button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
