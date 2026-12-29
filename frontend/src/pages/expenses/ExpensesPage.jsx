import { useCallback, useEffect, useState } from 'react';
import dayjs from 'dayjs';
import toast from 'react-hot-toast';
import {
  BarChart3,
  CheckCircle2,
  CreditCard,
  Download,
  Paperclip,
  Plus,
  Receipt,
  Repeat,
  Tag,
  Trash2,
  XCircle,
} from 'lucide-react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';

import { expenseService } from '@/services/expenseService';
import { accountingService } from '@/services/accountingService';
import { extractErrorMessage } from '@/services/apiClient';
import { useAuthStore } from '@/store/authStore';
import Modal from '@/components/common/Modal';

export default function ExpensesPage() {
  const { activeCompany, hasPermission } = useAuthStore();
  const symbol = activeCompany?.currency_symbol || '₹';

  const [tab, setTab] = useState('list');
  const [expenses, setExpenses] = useState([]);
  const [categories, setCategories] = useState([]);
  const [accounts, setAccounts] = useState([]);
  const [reports, setReports] = useState(null);
  const [statusFilter, setStatusFilter] = useState('');

  const [startDate, setStartDate] = useState(dayjs().startOf('month').format('YYYY-MM-DD'));
  const [endDate, setEndDate] = useState(dayjs().format('YYYY-MM-DD'));

  const [modalOpen, setModalOpen] = useState(false);
  const [form, setForm] = useState({
    expense_date: dayjs().format('YYYY-MM-DD'),
    category_id: '',
    vendor_name: '',
    amount: '',
    gst_amount: '0',
    payment_method: 'BANK_TRANSFER',
    is_recurring: false,
    recurring_frequency: 'MONTHLY',
    notes: '',
  });

  const [catForm, setCatForm] = useState({ code: '', name: '', default_account_id: '' });

  const loadData = useCallback(async () => {
    try {
      const [cats, exps] = await Promise.all([
        expenseService.listCategories(),
        expenseService.listExpenses({ status: statusFilter || undefined }),
      ]);
      setCategories(cats || []);
      setExpenses(exps || []);

      if (tab === 'reports') {
        setReports(await expenseService.getReports(startDate, endDate));
      }
      if (tab === 'categories' && hasPermission('accounting', 'view')) {
        const accts = await accountingService.listAccounts({ account_type: 'EXPENSE' });
        setAccounts(accts || []);
      }
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  }, [tab, statusFilter, startDate, endDate, activeCompany?.id, hasPermission]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleCreateExpense = async (e) => {
    e.preventDefault();
    try {
      await expenseService.createExpense({
        ...form,
        category_id: Number(form.category_id),
        amount: Number(form.amount),
        gst_amount: Number(form.gst_amount || 0),
        recurring_frequency: form.is_recurring ? form.recurring_frequency : null,
      });
      toast.success('Expense submitted for approval');
      setModalOpen(false);
      loadData();
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  const handleUploadAttachment = async (id, e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      await expenseService.uploadAttachment(id, file);
      toast.success('Receipt attached');
      loadData();
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  const handleAddCategory = async (e) => {
    e.preventDefault();
    try {
      await expenseService.createCategory({
        code: catForm.code,
        name: catForm.name,
        default_account_id: catForm.default_account_id ? Number(catForm.default_account_id) : null,
      });
      setCatForm({ code: '', name: '', default_account_id: '' });
      toast.success('Expense category added');
      loadData();
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  const recurringList = expenses.filter((e) => e.is_recurring);

  return (
    <div className="space-y-5">
      <div className="erp-card p-4 flex flex-col xl:flex-row xl:items-center justify-between gap-3">
        <div className="flex flex-wrap gap-1.5">
          {[
            { id: 'list', label: 'Expenses & Approvals', icon: Receipt },
            { id: 'recurring', label: 'Recurring Expenses', icon: Repeat },
            { id: 'reports', label: 'Reports & Trends', icon: BarChart3 },
            { id: 'categories', label: 'Categories', icon: Tag },
          ].map((t) => {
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

        <div className="flex flex-wrap items-center gap-2">
          {tab === 'list' && (
            <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-1.5 text-xs">
              <option value="">All Status</option>
              <option value="PENDING_APPROVAL">Pending Approval</option>
              <option value="APPROVED">Approved</option>
              <option value="PAID">Paid</option>
              <option value="REJECTED">Rejected</option>
            </select>
          )}
          {hasPermission('expenses', 'export') && (
            <button type="button" onClick={() => expenseService.exportExcel()} className="inline-flex items-center gap-1 rounded-xl border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-xs font-semibold cursor-pointer">
              <Download className="h-3.5 w-3.5" /> Export Excel
            </button>
          )}
          {hasPermission('expenses', 'create') && (
            <button
              type="button"
              onClick={() => {
                setForm({
                  expense_date: dayjs().format('YYYY-MM-DD'),
                  category_id: categories[0]?.id ? String(categories[0].id) : '',
                  vendor_name: '',
                  amount: '',
                  gst_amount: '0',
                  payment_method: 'BANK_TRANSFER',
                  is_recurring: false,
                  recurring_frequency: 'MONTHLY',
                  notes: '',
                });
                setModalOpen(true);
              }}
              className="inline-flex items-center gap-1 erp-gradient-navy text-white rounded-xl px-4 py-1.5 text-xs font-semibold cursor-pointer"
            >
              <Plus className="h-3.5 w-3.5" /> Add Expense
            </button>
          )}
        </div>
      </div>

      {tab === 'list' && (
        <div className="erp-card overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 dark:bg-slate-800/70 text-xs uppercase text-slate-500 border-b border-slate-200 dark:border-slate-800">
              <tr>
                <th className="px-4 py-3">Expense #</th>
                <th className="px-4 py-3">Date</th>
                <th className="px-4 py-3">Category</th>
                <th className="px-4 py-3">Vendor / Dept</th>
                <th className="px-4 py-3 text-right">Total</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {expenses.map((ex) => (
                <tr key={ex.id}>
                  <td className="px-4 py-3 font-mono text-xs font-bold">{ex.expense_number}</td>
                  <td className="px-4 py-3">{ex.expense_date}</td>
                  <td className="px-4 py-3 font-semibold">{ex.category_name}</td>
                  <td className="px-4 py-3 text-xs">{ex.vendor_name || '—'} · {ex.department_name || 'General'}</td>
                  <td className="px-4 py-3 text-right font-bold">{symbol}{Number(ex.total_amount).toFixed(2)}</td>
                  <td className="px-4 py-3"><span className="rounded-full bg-slate-100 dark:bg-slate-800 px-2.5 py-0.5 text-xs font-semibold">{ex.status}</span></td>
                  <td className="px-4 py-3 flex flex-wrap gap-1.5">
                    <label className="rounded-lg border border-slate-200 dark:border-slate-700 p-1.5 text-slate-500 hover:text-blue-600 cursor-pointer" title="Attach Receipt">
                      <Paperclip className="h-3.5 w-3.5" />
                      <input type="file" accept="image/*,.pdf" onChange={(e) => handleUploadAttachment(ex.id, e)} className="hidden" />
                    </label>
                    {ex.status === 'PENDING_APPROVAL' && hasPermission('expenses', 'approve') && (
                      <>
                        <button
                          type="button"
                          onClick={async () => {
                            await expenseService.approveExpense(ex.id, true);
                            toast.success('Expense approved');
                            loadData();
                          }}
                          className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 text-white px-2 py-1 text-xs font-semibold cursor-pointer"
                        >
                          <CheckCircle2 className="h-3.5 w-3.5" /> Approve
                        </button>
                        <button
                          type="button"
                          onClick={async () => {
                            await expenseService.approveExpense(ex.id, false);
                            toast.success('Expense rejected');
                            loadData();
                          }}
                          className="inline-flex items-center gap-1 rounded-lg bg-rose-600 text-white px-2 py-1 text-xs font-semibold cursor-pointer"
                        >
                          <XCircle className="h-3.5 w-3.5" /> Reject
                        </button>
                      </>
                    )}
                    {ex.status === 'APPROVED' && hasPermission('expenses', 'approve') && (
                      <button
                        type="button"
                        onClick={async () => {
                          await expenseService.payExpense(ex.id, { payment_method: ex.payment_method });
                          toast.success('Expense paid & posted to ledger');
                          loadData();
                        }}
                        className="inline-flex items-center gap-1 rounded-lg bg-blue-600 text-white px-2.5 py-1 text-xs font-semibold cursor-pointer"
                      >
                        <CreditCard className="h-3.5 w-3.5" /> Pay
                      </button>
                    )}
                    {ex.status !== 'PAID' && hasPermission('expenses', 'delete') && (
                      <button
                        type="button"
                        onClick={async () => {
                          await expenseService.deleteExpense(ex.id);
                          loadData();
                        }}
                        className="rounded-lg border border-slate-200 dark:border-slate-700 p-1.5 text-slate-500 hover:text-rose-600 cursor-pointer"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === 'recurring' && (
        <div className="space-y-4">
          <div className="flex justify-end">
            <button
              type="button"
              onClick={async () => {
                const res = await expenseService.generateRecurring(dayjs().format('YYYY-MM-DD'));
                toast.success(`Generated ${res.generated_count} due recurring expense(s)`);
                loadData();
              }}
              className="erp-gradient-navy text-white rounded-xl px-4 py-2 text-xs font-semibold cursor-pointer"
            >
              Run Due Recurring Schedules
            </button>
          </div>
          <div className="erp-card overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 dark:bg-slate-800/70 text-xs uppercase text-slate-500 border-b border-slate-200 dark:border-slate-800">
                <tr>
                  <th className="px-4 py-3">Template #</th>
                  <th className="px-4 py-3">Category</th>
                  <th className="px-4 py-3">Frequency</th>
                  <th className="px-4 py-3">Next Due</th>
                  <th className="px-4 py-3 text-right">Total</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {recurringList.map((r) => (
                  <tr key={r.id}>
                    <td className="px-4 py-3 font-mono text-xs font-bold">{r.expense_number}</td>
                    <td className="px-4 py-3">{r.category_name}</td>
                    <td className="px-4 py-3">{r.recurring_frequency}</td>
                    <td className="px-4 py-3">{r.next_due_date || '—'}</td>
                    <td className="px-4 py-3 text-right font-bold">{symbol}{Number(r.total_amount).toFixed(2)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {tab === 'reports' && reports && (
        <div className="space-y-4">
          <div className="erp-card p-4 flex flex-wrap items-center gap-3">
            <input type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} className="rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-1.5 text-xs" />
            <input type="date" value={endDate} onChange={(e) => setEndDate(e.target.value)} className="rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-1.5 text-xs" />
          </div>
          <div className="grid lg:grid-cols-2 gap-6">
            <div className="erp-card p-5">
              <h3 className="text-sm font-bold mb-4">Daily Expense Trends</h3>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={(reports.daily_expenses || []).map((d) => ({ ...d, amount: Number(d.amount) }))}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Area type="monotone" dataKey="amount" stroke="#1d4ed8" fill="#dbeafe" />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </div>
            <div className="erp-card p-5">
              <h3 className="text-sm font-bold mb-4">Category-Wise Expenses</h3>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={(reports.category_wise || []).map((c) => ({ ...c, amount: Number(c.amount) }))}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="category" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Bar dataKey="amount" fill="#f59e0b" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>
        </div>
      )}

      {tab === 'categories' && (
        <div className="grid lg:grid-cols-12 gap-6">
          <form onSubmit={handleAddCategory} className="lg:col-span-4 erp-card p-5 space-y-3 h-fit">
            <h3 className="font-bold text-sm">Add Expense Category</h3>
            <input required placeholder="Code (e.g. MKTG)" value={catForm.code} onChange={(e) => setCatForm({ ...catForm, code: e.target.value })} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            <input required placeholder="Category Name" value={catForm.name} onChange={(e) => setCatForm({ ...catForm, name: e.target.value })} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            <select value={catForm.default_account_id} onChange={(e) => setCatForm({ ...catForm, default_account_id: e.target.value })} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm">
              <option value="">Default Expense GL Account</option>
              {accounts.map((a) => <option key={a.id} value={a.id}>{a.code} - {a.name}</option>)}
            </select>
            <button type="submit" className="w-full erp-gradient-navy text-white py-2 rounded-xl text-sm font-semibold cursor-pointer">Save Category</button>
          </form>
          <div className="lg:col-span-8 erp-card p-5 grid sm:grid-cols-2 gap-3">
            {categories.map((c) => (
              <div key={c.id} className="rounded-xl border border-slate-200 dark:border-slate-800 p-3.5">
                <p className="font-bold text-sm">{c.name}</p>
                <p className="text-xs text-slate-500">Code: {c.code}</p>
              </div>
            ))}
          </div>
        </div>
      )}

      <Modal open={modalOpen} onClose={() => setModalOpen(false)} title="Record Expense Entry">
        <form onSubmit={handleCreateExpense} className="grid sm:grid-cols-2 gap-3.5">
          <div>
            <label className="block text-xs font-semibold mb-1">Expense Date *</label>
            <input required type="date" value={form.expense_date} onChange={(e) => setForm({ ...form, expense_date: e.target.value })} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">Category *</label>
            <select required value={form.category_id} onChange={(e) => setForm({ ...form, category_id: e.target.value })} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm">
              {categories.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </select>
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">Vendor / Payee</label>
            <input value={form.vendor_name} onChange={(e) => setForm({ ...form, vendor_name: e.target.value })} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">Payment Method</label>
            <select value={form.payment_method} onChange={(e) => setForm({ ...form, payment_method: e.target.value })} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm">
              <option value="BANK_TRANSFER">Bank Transfer</option>
              <option value="CASH">Cash</option>
              <option value="UPI">UPI</option>
              <option value="CARD">Card</option>
            </select>
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">Amount *</label>
            <input required type="number" step="0.01" min="0.01" value={form.amount} onChange={(e) => setForm({ ...form, amount: e.target.value })} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">GST Amount</label>
            <input type="number" step="0.01" min="0" value={form.gst_amount} onChange={(e) => setForm({ ...form, gst_amount: e.target.value })} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          <div className="flex items-center gap-3 pt-2">
            <label className="inline-flex items-center gap-2 text-xs font-medium cursor-pointer">
              <input type="checkbox" checked={form.is_recurring} onChange={(e) => setForm({ ...form, is_recurring: e.target.checked })} /> Recurring Expense
            </label>
            {form.is_recurring && (
              <select value={form.recurring_frequency} onChange={(e) => setForm({ ...form, recurring_frequency: e.target.value })} className="rounded-lg border border-slate-300 dark:border-slate-700 px-2 py-1 text-xs">
                <option value="MONTHLY">Monthly</option>
                <option value="WEEKLY">Weekly</option>
                <option value="QUARTERLY">Quarterly</option>
                <option value="YEARLY">Yearly</option>
              </select>
            )}
          </div>
          <div className="sm:col-span-2">
            <input placeholder="Notes" value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          <div className="sm:col-span-2 flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setModalOpen(false)} className="rounded-xl border border-slate-300 px-4 py-2 text-sm cursor-pointer">Cancel</button>
            <button type="submit" className="erp-gradient-navy text-white rounded-xl px-5 py-2 text-sm font-semibold cursor-pointer">Submit Expense</button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
