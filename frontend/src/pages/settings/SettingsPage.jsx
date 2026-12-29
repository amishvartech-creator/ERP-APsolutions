import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import dayjs from 'dayjs';
import toast from 'react-hot-toast';
import {
  Building2,
  Calendar,
  Coins,
  DatabaseBackup,
  Download,
  FileText,
  History,
  Lock,
  Mail,
  Percent,
  ShieldCheck,
} from 'lucide-react';

import { settingsService } from '@/services/systemService';
import { authService } from '@/services/authService';
import { extractErrorMessage } from '@/services/apiClient';
import { useAuthStore } from '@/store/authStore';

const SETTING_TABS = [
  { id: 'tax_gst', label: 'Tax & GST', icon: Percent },
  { id: 'invoice', label: 'Invoice & Sequences', icon: FileText },
  { id: 'currency', label: 'Currency & Formats', icon: Coins },
  { id: 'financial_years', label: 'Financial Years', icon: Calendar },
  { id: 'email', label: 'Email (SMTP)', icon: Mail },
  { id: 'security', label: 'Security Policy', icon: Lock },
  { id: 'backups', label: 'Backup & Recovery', icon: DatabaseBackup },
  { id: 'audit', label: 'Audit Logs', icon: History },
];

export default function SettingsPage() {
  const { activeCompany, setMeContext, hasPermission } = useAuthStore();
  const [tab, setTab] = useState('tax_gst');
  const [settings, setSettings] = useState(null);
  const [fys, setFys] = useState([]);
  const [sequences, setSequences] = useState([]);
  const [backups, setBackups] = useState([]);
  const [auditLogs, setAuditLogs] = useState([]);
  const [loginActivities, setLoginActivities] = useState([]);

  const [fyForm, setFyForm] = useState({
    name: '2027-28',
    start_date: '2027-04-01',
    end_date: '2028-03-31',
    is_current: false,
  });
  const [backupNotes, setBackupNotes] = useState('');

  const loadData = useCallback(async () => {
    try {
      const [allSet, fyRows, seqRows, bkRows, logs, logins] = await Promise.all([
        settingsService.getAll(),
        settingsService.listFinancialYears(),
        settingsService.listSequences(),
        settingsService.listBackups(),
        settingsService.listAuditLogs({}),
        settingsService.listLoginActivities(),
      ]);
      setSettings(allSet);
      setFys(fyRows || []);
      setSequences(seqRows || []);
      setBackups(bkRows || []);
      setAuditLogs(logs || []);
      setLoginActivities(logins || []);
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  }, [activeCompany?.id]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const updateGroupField = (group, key, val) => {
    setSettings((prev) => ({
      ...prev,
      [group]: { ...(prev?.[group] || {}), [key]: val },
    }));
  };

  const handleSaveGroup = async (group) => {
    try {
      const updated = await settingsService.saveGroup(group, settings[group]);
      setSettings((prev) => ({ ...prev, [group]: updated }));
      if (group === 'currency' || group === 'invoice') {
        authService.getMe().then(setMeContext).catch(() => {});
      }
      toast.success(`Saved ${group.replace('_', ' ')} settings`);
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  return (
    <div className="space-y-5">
      {/* Quick Links to Company, Users, Roles & Profile */}
      <div className="erp-card p-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="font-bold text-base">Enterprise System Settings</h2>
          <p className="text-xs text-slate-500">
            Active Company: <strong>{activeCompany?.name}</strong> ({activeCompany?.financial_year})
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link to="/companies" className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 dark:border-slate-700 px-3 py-1.5 text-xs font-semibold hover:bg-slate-50 dark:hover:bg-slate-800">
            <Building2 className="h-3.5 w-3.5 text-blue-600" /> Company Settings
          </Link>
          <Link to="/users-roles" className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 dark:border-slate-700 px-3 py-1.5 text-xs font-semibold hover:bg-slate-50 dark:hover:bg-slate-800">
            <ShieldCheck className="h-3.5 w-3.5 text-emerald-600" /> Users & RBAC Roles
          </Link>
        </div>
      </div>

      {/* Tabs */}
      <div className="erp-card p-3 flex flex-wrap gap-1.5">
        {SETTING_TABS.map((t) => {
          const Icon = t.icon;
          return (
            <button
              key={t.id}
              type="button"
              onClick={() => setTab(t.id)}
              className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-semibold cursor-pointer ${
                tab === t.id ? 'erp-gradient-navy text-white' : 'bg-slate-100 dark:bg-slate-800'
              }`}
            >
              <Icon className="h-3.5 w-3.5" /> {t.label}
            </button>
          );
        })}
      </div>

      {settings && tab === 'tax_gst' && (
        <div className="erp-card p-5 space-y-4 max-w-2xl">
          <h3 className="font-bold text-sm">Tax & GST Configuration</h3>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-sm">
            <div>
              <label className="text-xs font-semibold">Default GST Rate (%)</label>
              <input type="number" value={settings.tax_gst.default_gst_rate} onChange={(e) => updateGroupField('tax_gst', 'default_gst_rate', Number(e.target.value))} className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            </div>
            <label className="flex items-center gap-2 text-xs font-semibold pt-5">
              <input type="checkbox" checked={Boolean(settings.tax_gst.gst_enabled)} onChange={(e) => updateGroupField('tax_gst', 'gst_enabled', e.target.checked)} />
              Enable GST Compliance
            </label>
            <label className="flex items-center gap-2 text-xs font-semibold">
              <input type="checkbox" checked={Boolean(settings.tax_gst.hsn_mandatory)} onChange={(e) => updateGroupField('tax_gst', 'hsn_mandatory', e.target.checked)} />
              Mandatory HSN/SAC Code on Invoices
            </label>
            <label className="flex items-center gap-2 text-xs font-semibold">
              <input type="checkbox" checked={Boolean(settings.tax_gst.reverse_charge_applicable)} onChange={(e) => updateGroupField('tax_gst', 'reverse_charge_applicable', e.target.checked)} />
              Reverse Charge Support
            </label>
          </div>
          {hasPermission('settings', 'edit') && (
            <button type="button" onClick={() => handleSaveGroup('tax_gst')} className="erp-gradient-navy text-white rounded-xl px-5 py-2 text-xs font-semibold cursor-pointer">
              Save Tax Settings
            </button>
          )}
        </div>
      )}

      {settings && tab === 'invoice' && (
        <div className="space-y-4">
          <div className="erp-card p-5 space-y-4 max-w-2xl">
            <h3 className="font-bold text-sm">Invoice & Document Numbering Settings</h3>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-sm">
              <div>
                <label className="text-xs font-semibold">Invoice Prefix</label>
                <input value={settings.invoice.invoice_prefix} onChange={(e) => updateGroupField('invoice', 'invoice_prefix', e.target.value)} className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
              </div>
              <div>
                <label className="text-xs font-semibold">Default Payment Terms (Days)</label>
                <input type="number" value={settings.invoice.default_payment_terms_days} onChange={(e) => updateGroupField('invoice', 'default_payment_terms_days', Number(e.target.value))} className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
              </div>
              <div className="md:col-span-2">
                <label className="text-xs font-semibold">Invoice Footer Notes</label>
                <input value={settings.invoice.invoice_footer_notes} onChange={(e) => updateGroupField('invoice', 'invoice_footer_notes', e.target.value)} className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
              </div>
            </div>
            {hasPermission('settings', 'edit') && (
              <button type="button" onClick={() => handleSaveGroup('invoice')} className="erp-gradient-navy text-white rounded-xl px-5 py-2 text-xs font-semibold cursor-pointer">
                Save Invoice Settings
              </button>
            )}
          </div>

          <div className="erp-card overflow-x-auto max-w-2xl">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 dark:bg-slate-800/70 uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-2.5">Document Type</th>
                  <th className="px-4 py-2.5">Prefix</th>
                  <th className="px-4 py-2.5 text-right">Current Sequence #</th>
                  <th className="px-4 py-2.5 text-right">Padding</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {sequences.map((s) => (
                  <tr key={s.id}>
                    <td className="px-4 py-2.5 font-semibold">{s.doc_type}</td>
                    <td className="px-4 py-2.5 font-mono">{s.prefix}</td>
                    <td className="px-4 py-2.5 text-right font-mono">{s.current_number}</td>
                    <td className="px-4 py-2.5 text-right font-mono">{s.padding_length}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {settings && tab === 'currency' && (
        <div className="erp-card p-5 space-y-4 max-w-xl">
          <h3 className="font-bold text-sm">Currency & Formatting</h3>
          <div className="grid grid-cols-2 gap-3 text-sm">
            <div>
              <label className="text-xs font-semibold">Currency Code</label>
              <input value={settings.currency.currency} onChange={(e) => updateGroupField('currency', 'currency', e.target.value)} className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            </div>
            <div>
              <label className="text-xs font-semibold">Symbol</label>
              <input value={settings.currency.currency_symbol} onChange={(e) => updateGroupField('currency', 'currency_symbol', e.target.value)} className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            </div>
          </div>
          {hasPermission('settings', 'edit') && (
            <button type="button" onClick={() => handleSaveGroup('currency')} className="erp-gradient-navy text-white rounded-xl px-5 py-2 text-xs font-semibold cursor-pointer">
              Save Currency Settings
            </button>
          )}
        </div>
      )}

      {tab === 'financial_years' && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          <div className="erp-card p-5 lg:col-span-2 overflow-x-auto">
            <h3 className="font-bold text-sm mb-3">Financial Years</h3>
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 dark:bg-slate-800/70 uppercase text-slate-500">
                <tr>
                  <th className="px-3 py-2">Period</th>
                  <th className="px-3 py-2">Start</th>
                  <th className="px-3 py-2">End</th>
                  <th className="px-3 py-2">Status</th>
                  <th className="px-3 py-2">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {fys.map((fy) => (
                  <tr key={fy.id}>
                    <td className="px-3 py-2.5 font-bold">{fy.name}</td>
                    <td className="px-3 py-2.5">{fy.start_date}</td>
                    <td className="px-3 py-2.5">{fy.end_date}</td>
                    <td className="px-3 py-2.5">
                      {fy.is_current ? 'ACTIVE' : fy.is_closed ? 'CLOSED' : 'OPEN'}
                    </td>
                    <td className="px-3 py-2.5 flex gap-1.5">
                      {!fy.is_current && !fy.is_closed && (
                        <button type="button" onClick={async () => { await settingsService.activateFinancialYear(fy.id); authService.getMe().then(setMeContext).catch(() => {}); loadData(); }} className="rounded-lg bg-blue-600 text-white px-2.5 py-1 text-[11px] font-semibold cursor-pointer">Set Active</button>
                      )}
                      {!fy.is_current && !fy.is_closed && (
                        <button type="button" onClick={async () => { await settingsService.closeFinancialYear(fy.id); loadData(); }} className="rounded-lg border border-slate-300 dark:border-slate-700 px-2.5 py-1 text-[11px] font-semibold cursor-pointer">Close FY</button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="erp-card p-5 space-y-3">
            <h3 className="font-bold text-sm">Add Financial Year</h3>
            <form
              onSubmit={async (e) => {
                e.preventDefault();
                await settingsService.createFinancialYear(fyForm);
                toast.success('Financial year added');
                loadData();
              }}
              className="space-y-2.5 text-xs"
            >
              <input required placeholder="2027-28" value={fyForm.name} onChange={(e) => setFyForm({ ...fyForm, name: e.target.value })} className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2" />
              <input required type="date" value={fyForm.start_date} onChange={(e) => setFyForm({ ...fyForm, start_date: e.target.value })} className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2" />
              <input required type="date" value={fyForm.end_date} onChange={(e) => setFyForm({ ...fyForm, end_date: e.target.value })} className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2" />
              <button type="submit" className="w-full erp-gradient-navy text-white rounded-xl py-2 font-semibold cursor-pointer">Create Financial Year</button>
            </form>
          </div>
        </div>
      )}

      {settings && tab === 'email' && (
        <div className="erp-card p-5 space-y-4 max-w-2xl">
          <h3 className="font-bold text-sm">SMTP Email Server Settings</h3>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-sm">
            <input placeholder="SMTP Host" value={settings.email.smtp_host} onChange={(e) => updateGroupField('email', 'smtp_host', e.target.value)} className="rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-xs" />
            <input type="number" placeholder="Port" value={settings.email.smtp_port} onChange={(e) => updateGroupField('email', 'smtp_port', Number(e.target.value))} className="rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-xs" />
            <input placeholder="SMTP Username" value={settings.email.smtp_username} onChange={(e) => updateGroupField('email', 'smtp_username', e.target.value)} className="rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-xs" />
            <input type="password" placeholder="SMTP Password" value={settings.email.smtp_password} onChange={(e) => updateGroupField('email', 'smtp_password', e.target.value)} className="rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-xs" />
            <input placeholder="From Email" value={settings.email.from_email} onChange={(e) => updateGroupField('email', 'from_email', e.target.value)} className="rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-xs" />
            <input placeholder="From Name" value={settings.email.from_name} onChange={(e) => updateGroupField('email', 'from_name', e.target.value)} className="rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-xs" />
          </div>
          {hasPermission('settings', 'edit') && (
            <button type="button" onClick={() => handleSaveGroup('email')} className="erp-gradient-navy text-white rounded-xl px-5 py-2 text-xs font-semibold cursor-pointer">
              Save Email Configuration
            </button>
          )}
        </div>
      )}

      {settings && tab === 'security' && (
        <div className="space-y-4">
          <div className="erp-card p-5 space-y-4 max-w-2xl">
            <h3 className="font-bold text-sm">Security & Authentication Policy</h3>
            <div className="grid grid-cols-2 gap-3 text-xs">
              <div>
                <label className="font-semibold">Max Failed Login Attempts</label>
                <input type="number" value={settings.security.max_failed_login_attempts} onChange={(e) => updateGroupField('security', 'max_failed_login_attempts', Number(e.target.value))} className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2" />
              </div>
              <div>
                <label className="font-semibold">Lockout Duration (Min)</label>
                <input type="number" value={settings.security.lockout_minutes} onChange={(e) => updateGroupField('security', 'lockout_minutes', Number(e.target.value))} className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2" />
              </div>
            </div>
            {hasPermission('settings', 'edit') && (
              <button type="button" onClick={() => handleSaveGroup('security')} className="erp-gradient-navy text-white rounded-xl px-5 py-2 text-xs font-semibold cursor-pointer">
                Save Security Policy
              </button>
            )}
          </div>

          <div className="erp-card overflow-x-auto">
            <h4 className="px-4 py-3 font-bold text-xs uppercase text-slate-500 border-b border-slate-100 dark:border-slate-800">Recent Login Activity</h4>
            <table className="w-full text-left text-xs">
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {loginActivities.map((l) => (
                  <tr key={l.id}>
                    <td className="px-4 py-2.5 font-semibold">{l.user_name}</td>
                    <td className="px-4 py-2.5">{l.status}</td>
                    <td className="px-4 py-2.5 font-mono">{l.ip_address || '-'}</td>
                    <td className="px-4 py-2.5 text-slate-500">{dayjs(l.created_at).format('DD MMM YYYY HH:mm')}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {tab === 'backups' && (
        <div className="space-y-4">
          <div className="erp-card p-5 flex flex-wrap items-center gap-3">
            <input
              placeholder="Backup notes (optional)..."
              value={backupNotes}
              onChange={(e) => setBackupNotes(e.target.value)}
              className="flex-1 min-w-60 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-xs"
            />
            <button
              type="button"
              onClick={async () => {
                await settingsService.createBackup(backupNotes || undefined);
                setBackupNotes('');
                toast.success('Snapshot backup generated');
                loadData();
              }}
              className="erp-gradient-navy text-white rounded-xl px-4 py-2 text-xs font-semibold cursor-pointer"
            >
              Generate Company Backup
            </button>
          </div>

          <div className="erp-card overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 dark:bg-slate-800/70 uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-3">Filename</th>
                  <th className="px-4 py-3 text-right">Size</th>
                  <th className="px-4 py-3">Notes</th>
                  <th className="px-4 py-3">Created</th>
                  <th className="px-4 py-3">Download</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {backups.map((b) => (
                  <tr key={b.id}>
                    <td className="px-4 py-2.5 font-mono font-bold">{b.backup_filename}</td>
                    <td className="px-4 py-2.5 text-right">{(b.size_bytes / 1024).toFixed(1)} KB</td>
                    <td className="px-4 py-2.5 text-slate-500">{b.notes}</td>
                    <td className="px-4 py-2.5">{dayjs(b.created_at).format('DD MMM YYYY HH:mm')}</td>
                    <td className="px-4 py-2.5">
                      <button
                        type="button"
                        onClick={() => settingsService.downloadBackup(b.id, b.backup_filename)}
                        className="inline-flex items-center gap-1 rounded-lg border border-slate-200 dark:border-slate-700 px-2.5 py-1 font-semibold cursor-pointer"
                      >
                        <Download className="h-3.5 w-3.5" /> JSON
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {tab === 'audit' && (
        <div className="erp-card overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 dark:bg-slate-800/70 uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">Timestamp</th>
                <th className="px-4 py-3">User</th>
                <th className="px-4 py-3">Module</th>
                <th className="px-4 py-3">Action</th>
                <th className="px-4 py-3">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {auditLogs.map((a) => (
                <tr key={a.id}>
                  <td className="px-4 py-2.5">{dayjs(a.created_at).format('DD MMM YYYY HH:mm')}</td>
                  <td className="px-4 py-2.5 font-semibold">{a.user_name}</td>
                  <td className="px-4 py-2.5 uppercase">{a.module}</td>
                  <td className="px-4 py-2.5 font-mono font-bold">{a.action}</td>
                  <td className="px-4 py-2.5 font-mono text-[11px] text-slate-500">
                    {a.new_values ? JSON.stringify(a.new_values) : '—'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
