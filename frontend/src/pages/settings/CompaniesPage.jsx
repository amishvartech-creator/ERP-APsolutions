import { useCallback, useEffect, useState } from 'react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import toast from 'react-hot-toast';
import { Building2, Camera, CheckCircle2, Edit3, Plus, Trash2 } from 'lucide-react';

import { companyService } from '@/services/masterService';
import { authService } from '@/services/authService';
import { extractErrorMessage } from '@/services/apiClient';
import { useAuthStore } from '@/store/authStore';
import Modal from '@/components/common/Modal';
import ConfirmDialog from '@/components/common/ConfirmDialog';
import { CardSkeleton } from '@/components/common/SkeletonLoader';

const companySchema = z.object({
  code: z.string().min(2, 'Code min 2 chars').max(32),
  name: z.string().min(2, 'Company name required'),
  gst_number: z.string().optional(),
  pan_number: z.string().optional(),
  email: z.string().email('Valid email').optional().or(z.literal('')),
  contact_number: z.string().optional(),
  address: z.string().optional(),
  city: z.string().optional(),
  state: z.string().optional(),
  state_code: z.string().optional(),
  country: z.string().default('India'),
  postal_code: z.string().optional(),
  financial_year: z.string().min(4),
  currency: z.string().min(2),
  currency_symbol: z.string().min(1),
  timezone: z.string().min(2),
  invoice_prefix: z.string().min(1),
});

export default function CompaniesPage() {
  const { activeCompany, setActiveCompany, setMeContext, hasPermission } = useAuthStore();
  const [companies, setCompanies] = useState([]);
  const [loading, setLoading] = useState(true);
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [deleteTarget, setDeleteTarget] = useState(null);

  const form = useForm({
    resolver: zodResolver(companySchema),
    defaultValues: {
      country: 'India',
      financial_year: '2026-27',
      currency: 'INR',
      currency_symbol: '₹',
      timezone: 'Asia/Kolkata',
      invoice_prefix: 'INV',
    },
  });

  const loadCompanies = useCallback(async () => {
    setLoading(true);
    try {
      setCompanies(await companyService.list());
    } catch (err) {
      toast.error(extractErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadCompanies();
  }, [loadCompanies]);

  const openCreate = () => {
    setEditing(null);
    form.reset({
      code: '',
      name: '',
      gst_number: '',
      pan_number: '',
      email: '',
      contact_number: '',
      address: '',
      city: '',
      state: '',
      state_code: '',
      country: 'India',
      postal_code: '',
      financial_year: '2026-27',
      currency: 'INR',
      currency_symbol: '₹',
      timezone: 'Asia/Kolkata',
      invoice_prefix: 'INV',
    });
    setModalOpen(true);
  };

  const openEdit = (co) => {
    setEditing(co);
    form.reset({
      ...co,
      email: co.email || '',
      gst_number: co.gst_number || '',
      pan_number: co.pan_number || '',
      contact_number: co.contact_number || '',
      address: co.address || '',
      city: co.city || '',
      state: co.state || '',
      state_code: co.state_code || '',
      postal_code: co.postal_code || '',
    });
    setModalOpen(true);
  };

  const onSubmit = async (values) => {
    const payload = { ...values, email: values.email || null };
    try {
      if (editing) {
        await companyService.update(editing.id, payload);
        toast.success('Company updated');
      } else {
        await companyService.create(payload);
        toast.success('Company created with default Chart of Accounts & Warehouse');
      }
      setModalOpen(false);
      await loadCompanies();
      const me = await authService.getMe();
      setMeContext(me);
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  const handleSwitch = async (co) => {
    setActiveCompany(co);
    try {
      const me = await authService.getMe();
      setMeContext(me);
      toast.success(`Switched active company to ${co.name}`);
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  const handleLogoUpload = async (companyId, e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      await companyService.uploadLogo(companyId, file);
      toast.success('Company logo updated');
      loadCompanies();
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  const handleDelete = async () => {
    if (!deleteTarget) return;
    try {
      await companyService.remove(deleteTarget.id);
      toast.success('Company archived');
      setDeleteTarget(null);
      loadCompanies();
      const me = await authService.getMe();
      setMeContext(me);
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  const baseOrigin =
    import.meta.env.VITE_API_BASE_URL?.replace('/api/v1', '') || 'http://127.0.0.1:8000';

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-slate-500">
          Manage multi-company legal entities, GSTIN, financial years, and isolated tenant data.
        </p>
        {hasPermission('companies', 'create') && (
          <button
            type="button"
            onClick={openCreate}
            className="inline-flex items-center gap-2 erp-gradient-navy text-white rounded-xl px-4 py-2 text-sm font-semibold cursor-pointer"
          >
            <Plus className="h-4 w-4" /> Add Company
          </button>
        )}
      </div>

      {loading ? (
        <CardSkeleton count={3} />
      ) : (
        <div className="grid md:grid-cols-2 xl:grid-cols-3 gap-5">
          {companies.map((co) => {
            const isCurrent = activeCompany?.id === co.id;
            return (
              <div
                key={co.id}
                className={`erp-card p-5 flex flex-col justify-between ${
                  isCurrent ? 'ring-2 ring-blue-600' : ''
                }`}
              >
                <div>
                  <div className="flex items-start justify-between gap-3">
                    <div className="flex items-center gap-3">
                      <div className="h-12 w-12 rounded-xl bg-navy-900 text-white flex items-center justify-center overflow-hidden shrink-0">
                        {co.logo_url ? (
                          <img src={`${baseOrigin}${co.logo_url}`} alt={co.name} className="h-full w-full object-cover" />
                        ) : (
                          <Building2 className="h-6 w-6" />
                        )}
                      </div>
                      <div>
                        <h3 className="font-bold text-slate-900 dark:text-white">{co.name}</h3>
                        <p className="text-xs text-slate-500">
                          Code: {co.code} · FY {co.financial_year} · {co.currency}
                        </p>
                      </div>
                    </div>
                    {isCurrent && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 dark:bg-emerald-950/60 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-700 dark:text-emerald-300">
                        <CheckCircle2 className="h-3 w-3" /> Active
                      </span>
                    )}
                  </div>

                  <div className="mt-4 space-y-1 text-xs text-slate-600 dark:text-slate-400">
                    <p>GSTIN: {co.gst_number || '—'} · PAN: {co.pan_number || '—'}</p>
                    <p>Location: {[co.city, co.state, co.country].filter(Boolean).join(', ')}</p>
                    <p>Contact: {co.email || '—'} {co.contact_number ? `· ${co.contact_number}` : ''}</p>
                  </div>
                </div>

                <div className="mt-5 pt-3 border-t border-slate-100 dark:border-slate-800 flex flex-wrap items-center justify-between gap-2">
                  {!isCurrent ? (
                    <button
                      type="button"
                      onClick={() => handleSwitch(co)}
                      className="text-xs font-semibold text-blue-700 dark:text-blue-400 hover:underline cursor-pointer"
                    >
                      Switch to Company
                    </button>
                  ) : (
                    <span className="text-[11px] text-slate-400">Current Workspace</span>
                  )}

                  <div className="flex items-center gap-2">
                    {hasPermission('companies', 'edit') && (
                      <>
                        <label className="rounded-lg border border-slate-200 dark:border-slate-700 p-1.5 text-slate-500 hover:text-blue-600 cursor-pointer" title="Upload logo">
                          <Camera className="h-3.5 w-3.5" />
                          <input type="file" accept="image/png,image/jpeg,image/webp" onChange={(e) => handleLogoUpload(co.id, e)} className="hidden" />
                        </label>
                        <button
                          type="button"
                          onClick={() => openEdit(co)}
                          className="rounded-lg border border-slate-200 dark:border-slate-700 p-1.5 text-slate-500 hover:text-blue-600 cursor-pointer"
                          title="Edit company"
                        >
                          <Edit3 className="h-3.5 w-3.5" />
                        </button>
                      </>
                    )}
                    {hasPermission('companies', 'delete') && !isCurrent && (
                      <button
                        type="button"
                        onClick={() => setDeleteTarget(co)}
                        className="rounded-lg border border-slate-200 dark:border-slate-700 p-1.5 text-slate-500 hover:text-rose-600 cursor-pointer"
                        title="Delete company"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    )}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}

      <Modal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        title={editing ? `Edit ${editing.name}` : 'Create New Company'}
      >
        <form onSubmit={form.handleSubmit(onSubmit)} className="grid sm:grid-cols-2 gap-3.5">
          <div>
            <label className="block text-xs font-semibold mb-1">Company Code *</label>
            <input
              disabled={Boolean(editing)}
              {...form.register('code')}
              placeholder="APSOL2"
              className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm disabled:opacity-60"
            />
            {form.formState.errors.code && <p className="text-xs text-rose-600 mt-0.5">{form.formState.errors.code.message}</p>}
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">Company Name *</label>
            <input
              {...form.register('name')}
              placeholder="AP Solutions Retail Pvt. Ltd."
              className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">GST Number</label>
            <input {...form.register('gst_number')} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">PAN Number</label>
            <input {...form.register('pan_number')} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">Email</label>
            <input type="email" {...form.register('email')} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">Contact Number</label>
            <input {...form.register('contact_number')} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          <div className="sm:col-span-2">
            <label className="block text-xs font-semibold mb-1">Address</label>
            <input {...form.register('address')} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">City</label>
            <input {...form.register('city')} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">State & GST State Code</label>
            <div className="grid grid-cols-3 gap-2">
              <input placeholder="Maharashtra" {...form.register('state')} className="col-span-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
              <input placeholder="27" {...form.register('state_code')} className="rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            </div>
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">Financial Year</label>
            <input {...form.register('financial_year')} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">Currency / Symbol / Prefix</label>
            <div className="grid grid-cols-3 gap-2">
              <input {...form.register('currency')} className="rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-2.5 py-2 text-sm" />
              <input {...form.register('currency_symbol')} className="rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-2.5 py-2 text-sm" />
              <input {...form.register('invoice_prefix')} className="rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-2.5 py-2 text-sm" />
            </div>
          </div>
          <div className="sm:col-span-2 flex justify-end gap-2 pt-3">
            <button type="button" onClick={() => setModalOpen(false)} className="rounded-xl border border-slate-300 px-4 py-2 text-sm cursor-pointer">Cancel</button>
            <button type="submit" className="erp-gradient-navy text-white rounded-xl px-5 py-2 text-sm font-semibold cursor-pointer">
              {editing ? 'Update Company' : 'Create Company'}
            </button>
          </div>
        </form>
      </Modal>

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        onClose={() => setDeleteTarget(null)}
        onConfirm={handleDelete}
        title="Archive Company"
        message={`Archive "${deleteTarget?.name}"? Users will no longer be able to post new transactions into this company.`}
      />
    </div>
  );
}
