import { useCallback, useEffect, useMemo, useState } from 'react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import toast from 'react-hot-toast';
import { BookOpen, Download, Edit3, Plus, Search, Trash2 } from 'lucide-react';

import { customerService } from '@/services/masterService';
import { extractErrorMessage } from '@/services/apiClient';
import { useAuthStore } from '@/store/authStore';
import DataTable from '@/components/tables/DataTable';
import Modal from '@/components/common/Modal';
import ConfirmDialog from '@/components/common/ConfirmDialog';
import PartyLedgerModal from '@/components/common/PartyLedgerModal';

const customerSchema = z.object({
  customer_code: z.string().optional(),
  name: z.string().min(2, 'Customer name is required'),
  contact_person: z.string().optional(),
  mobile: z.string().optional(),
  email: z.string().email('Enter a valid email').optional().or(z.literal('')),
  gst_number: z.string().optional(),
  billing_address: z.string().optional(),
  shipping_address: z.string().optional(),
  city: z.string().optional(),
  state: z.string().optional(),
  state_code: z.string().optional(),
  country: z.string().default('India'),
  credit_limit: z.coerce.number().min(0).default(0),
  opening_balance: z.coerce.number().default(0),
  status: z.string().default('ACTIVE'),
});

export default function CustomersPage() {
  const { activeCompany, hasPermission } = useAuthStore();
  const symbol = activeCompany?.currency_symbol || '₹';

  const [tab, setTab] = useState('list');
  const [rows, setRows] = useState([]);
  const [salesReport, setSalesReport] = useState([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [loading, setLoading] = useState(true);
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [ledgerData, setLedgerData] = useState(null);

  const form = useForm({
    resolver: zodResolver(customerSchema),
    defaultValues: { country: 'India', credit_limit: 0, opening_balance: 0, status: 'ACTIVE' },
  });

  const loadCustomers = useCallback(async () => {
    setLoading(true);
    try {
      if (tab === 'list') {
        const res = await customerService.list({
          search: search || undefined,
          status: statusFilter || undefined,
          page,
          page_size: 20,
        });
        setRows(res.items || []);
        setTotal(res.total || 0);
      } else {
        setSalesReport(await customerService.getSalesReport());
      }
    } catch (err) {
      toast.error(extractErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [tab, search, statusFilter, page, activeCompany?.id]);

  useEffect(() => {
    loadCustomers();
  }, [loadCustomers]);

  const openCreate = () => {
    setEditing(null);
    form.reset({
      customer_code: '',
      name: '',
      contact_person: '',
      mobile: '',
      email: '',
      gst_number: '',
      billing_address: '',
      shipping_address: '',
      city: '',
      state: '',
      state_code: '',
      country: 'India',
      credit_limit: 0,
      opening_balance: 0,
      status: 'ACTIVE',
    });
    setModalOpen(true);
  };

  const openEdit = (row) => {
    setEditing(row);
    form.reset({
      ...row,
      email: row.email || '',
      credit_limit: Number(row.credit_limit || 0),
      opening_balance: Number(row.opening_balance || 0),
    });
    setModalOpen(true);
  };

  const handleViewLedger = async (row) => {
    try {
      setLedgerData(await customerService.getLedger(row.id));
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  const onSubmit = async (values) => {
    const payload = { ...values, email: values.email || null };
    try {
      if (editing) {
        await customerService.update(editing.id, payload);
        toast.success('Customer updated');
      } else {
        await customerService.create(payload);
        toast.success('Customer created');
      }
      setModalOpen(false);
      loadCustomers();
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  const handleDelete = async () => {
    if (!deleteTarget) return;
    try {
      await customerService.remove(deleteTarget.id);
      toast.success('Customer deleted');
      setDeleteTarget(null);
      loadCustomers();
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  const columns = useMemo(
    () => [
      {
        accessorKey: 'customer_code',
        header: 'Code',
        cell: ({ row }) => <span className="font-mono text-xs font-semibold">{row.original.customer_code}</span>,
      },
      {
        accessorKey: 'name',
        header: 'Customer',
        cell: ({ row }) => (
          <div>
            <p className="font-semibold text-slate-900 dark:text-white">{row.original.name}</p>
            <p className="text-xs text-slate-500">
              {row.original.contact_person || row.original.email || '—'}
              {row.original.city ? ` • ${row.original.city}${row.original.state ? `, ${row.original.state}` : ''}` : ''}
            </p>
          </div>
        ),
      },
      { accessorKey: 'mobile', header: 'Mobile', cell: ({ row }) => row.original.mobile || '—' },
      { accessorKey: 'gst_number', header: 'GSTIN', cell: ({ row }) => row.original.gst_number || '—' },
      {
        accessorKey: 'current_balance',
        header: 'Receivable Balance',
        cell: ({ row }) => (
          <span className="font-semibold">
            {symbol}
            {Number(row.original.current_balance || 0).toLocaleString('en-IN', { minimumFractionDigits: 2 })}
          </span>
        ),
      },
      {
        accessorKey: 'status',
        header: 'Status',
        cell: ({ row }) => (
          <span
            className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
              row.original.status === 'ACTIVE'
                ? 'bg-emerald-50 text-emerald-700 dark:bg-emerald-950/50 dark:text-emerald-300'
                : 'bg-slate-100 text-slate-600 dark:bg-slate-800'
            }`}
          >
            {row.original.status}
          </span>
        ),
      },
      {
        id: 'actions',
        header: 'Actions',
        cell: ({ row }) => (
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={() => handleViewLedger(row.original)}
              title="Customer Ledger"
              className="rounded-lg border border-slate-200 dark:border-slate-700 p-1.5 text-blue-600 hover:bg-blue-50 dark:hover:bg-slate-800 cursor-pointer"
            >
              <BookOpen className="h-3.5 w-3.5" />
            </button>
            {hasPermission('customers', 'edit') && (
              <button
                type="button"
                onClick={() => openEdit(row.original)}
                title="Edit"
                className="rounded-lg border border-slate-200 dark:border-slate-700 p-1.5 text-slate-600 hover:text-blue-600 cursor-pointer"
              >
                <Edit3 className="h-3.5 w-3.5" />
              </button>
            )}
            {hasPermission('customers', 'delete') && (
              <button
                type="button"
                onClick={() => setDeleteTarget(row.original)}
                title="Delete"
                className="rounded-lg border border-slate-200 dark:border-slate-700 p-1.5 text-slate-600 hover:text-rose-600 cursor-pointer"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            )}
          </div>
        ),
      },
    ],
    [hasPermission, symbol]
  );

  return (
    <div className="space-y-5">
      <div className="erp-card p-4 flex flex-col lg:flex-row lg:items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setTab('list')}
            className={`rounded-xl px-3.5 py-1.5 text-xs font-semibold cursor-pointer ${
              tab === 'list' ? 'erp-gradient-navy text-white' : 'bg-slate-100 dark:bg-slate-800'
            }`}
          >
            Customer Directory
          </button>
          <button
            type="button"
            onClick={() => setTab('report')}
            className={`rounded-xl px-3.5 py-1.5 text-xs font-semibold cursor-pointer ${
              tab === 'report' ? 'erp-gradient-navy text-white' : 'bg-slate-100 dark:bg-slate-800'
            }`}
          >
            Customer-Wise Sales Report
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {tab === 'list' && (
            <>
              <div className="relative">
                <Search className="h-4 w-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  value={search}
                  onChange={(e) => {
                    setSearch(e.target.value);
                    setPage(1);
                  }}
                  placeholder="Search name, code, mobile, GST..."
                  className="rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 pl-9 pr-3 py-1.5 text-sm"
                />
              </div>
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-1.5 text-xs font-medium"
              >
                <option value="">All Status</option>
                <option value="ACTIVE">Active</option>
                <option value="INACTIVE">Inactive</option>
              </select>
            </>
          )}

          {hasPermission('customers', 'export') && (
            <button
              type="button"
              onClick={() => customerService.exportExcel()}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-xs font-semibold hover:bg-slate-50 dark:hover:bg-slate-800 cursor-pointer"
            >
              <Download className="h-3.5 w-3.5" /> Export Excel
            </button>
          )}
          {hasPermission('customers', 'create') && (
            <button
              type="button"
              onClick={openCreate}
              className="inline-flex items-center gap-1.5 erp-gradient-navy text-white rounded-xl px-4 py-1.5 text-xs font-semibold cursor-pointer"
            >
              <Plus className="h-4 w-4" /> Add Customer
            </button>
          )}
        </div>
      </div>

      {tab === 'list' ? (
        <DataTable
          data={rows}
          columns={columns}
          loading={loading}
          page={page}
          total={total}
          onPageChange={setPage}
          emptyMessage="No customers added yet."
        />
      ) : (
        <div className="erp-card overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 dark:bg-slate-800/70 text-xs uppercase text-slate-500 border-b border-slate-200 dark:border-slate-800">
              <tr>
                <th className="px-4 py-3">Customer</th>
                <th className="px-4 py-3 text-right">Invoices</th>
                <th className="px-4 py-3 text-right">Total Sales</th>
                <th className="px-4 py-3 text-right">Total Paid</th>
                <th className="px-4 py-3 text-right">Outstanding Due</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {salesReport.map((r) => (
                <tr key={r.customer_id}>
                  <td className="px-4 py-3 font-semibold">{r.customer_name} ({r.customer_code})</td>
                  <td className="px-4 py-3 text-right">{r.invoice_count}</td>
                  <td className="px-4 py-3 text-right">{symbol}{r.total_sales}</td>
                  <td className="px-4 py-3 text-right">{symbol}{r.total_paid}</td>
                  <td className="px-4 py-3 text-right font-bold text-blue-700 dark:text-blue-400">{symbol}{r.outstanding_due}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <Modal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        title={editing ? `Edit Customer — ${editing.name}` : 'Add New Customer'}
      >
        <form onSubmit={form.handleSubmit(onSubmit)} className="grid sm:grid-cols-2 gap-3.5">
          <div>
            <label className="block text-xs font-semibold mb-1">Customer Code (Auto if blank)</label>
            <input disabled={Boolean(editing)} {...form.register('customer_code')} placeholder="CUST-0001" className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm disabled:opacity-60" />
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">Customer Name *</label>
            <input {...form.register('name')} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            {form.formState.errors.name && <p className="text-xs text-rose-600 mt-0.5">{form.formState.errors.name.message}</p>}
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">Contact Person</label>
            <input {...form.register('contact_person')} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">Mobile Number</label>
            <input {...form.register('mobile')} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">Email</label>
            <input type="email" {...form.register('email')} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">GST Number</label>
            <input {...form.register('gst_number')} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">Billing Address</label>
            <input {...form.register('billing_address')} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">Shipping Address</label>
            <input {...form.register('shipping_address')} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">City & Country</label>
            <div className="grid grid-cols-2 gap-2">
              <input placeholder="City" {...form.register('city')} className="rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
              <input placeholder="Country" {...form.register('country')} className="rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            </div>
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">State & Code</label>
            <div className="grid grid-cols-3 gap-2">
              <input placeholder="State" {...form.register('state')} className="col-span-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
              <input placeholder="27" {...form.register('state_code')} className="rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            </div>
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">Credit Limit</label>
            <input type="number" step="0.01" {...form.register('credit_limit')} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">Opening Balance</label>
            <input type="number" step="0.01" disabled={Boolean(editing)} {...form.register('opening_balance')} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm disabled:opacity-60" />
          </div>
          <div className="sm:col-span-2 flex justify-end gap-2 pt-3">
            <button type="button" onClick={() => setModalOpen(false)} className="rounded-xl border border-slate-300 px-4 py-2 text-sm cursor-pointer">Cancel</button>
            <button type="submit" className="erp-gradient-navy text-white rounded-xl px-5 py-2 text-sm font-semibold cursor-pointer">
              {editing ? 'Update Customer' : 'Save Customer'}
            </button>
          </div>
        </form>
      </Modal>

      <PartyLedgerModal
        open={Boolean(ledgerData)}
        onClose={() => setLedgerData(null)}
        title={`Customer Ledger — ${ledgerData?.customer?.name || ''}`}
        ledgerData={ledgerData}
        currencySymbol={symbol}
      />

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        onClose={() => setDeleteTarget(null)}
        onConfirm={handleDelete}
        title="Delete Customer"
        message={`Soft-delete "${deleteTarget?.name}"?`}
      />
    </div>
  );
}
