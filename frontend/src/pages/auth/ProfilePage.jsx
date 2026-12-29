import { useEffect, useState } from 'react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import dayjs from 'dayjs';
import toast from 'react-hot-toast';
import { Camera, KeyRound, Laptop, Loader2, Shield, Trash2, UserCheck } from 'lucide-react';

import { authService } from '@/services/authService';
import { extractErrorMessage } from '@/services/apiClient';
import { useAuthStore } from '@/store/authStore';

const profileSchema = z.object({
  full_name: z.string().min(2, 'Full name is required'),
  phone: z.string().optional(),
});

const passwordSchema = z
  .object({
    current_password: z.string().min(1, 'Current password is required'),
    new_password: z.string().min(8, 'New password must be at least 8 characters'),
    confirm_password: z.string().min(8),
  })
  .refine((v) => v.new_password === v.confirm_password, {
    message: 'Passwords do not match',
    path: ['confirm_password'],
  });

export default function ProfilePage() {
  const { user, roles, activeCompany, setUser, clearAuth } = useAuthStore();
  const [sessions, setSessions] = useState([]);
  const [activities, setActivities] = useState([]);
  const [uploading, setUploading] = useState(false);

  const profileForm = useForm({
    resolver: zodResolver(profileSchema),
    defaultValues: {
      full_name: user?.full_name || '',
      phone: user?.phone || '',
    },
  });

  const pwdForm = useForm({ resolver: zodResolver(passwordSchema) });

  const loadSecurityLogs = async () => {
    try {
      const [sessData, actData] = await Promise.all([
        authService.listSessions(),
        authService.listLoginActivity(),
      ]);
      setSessions(sessData);
      setActivities(actData);
    } catch {
      // Handled gracefully
    }
  };

  useEffect(() => {
    loadSecurityLogs();
  }, []);

  const onSaveProfile = async (values) => {
    try {
      const updated = await authService.updateMe(values);
      setUser(updated);
      toast.success('Profile updated');
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  const onChangePassword = async ({ current_password, new_password }) => {
    try {
      await authService.changePassword({ current_password, new_password });
      toast.success('Password changed. Please sign in again.');
      clearAuth();
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  const onAvatarChange = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    try {
      const res = await authService.uploadAvatar(file);
      setUser({ ...user, avatar_url: res.avatar_url });
      toast.success('Profile photo uploaded');
    } catch (err) {
      toast.error(extractErrorMessage(err));
    } finally {
      setUploading(false);
    }
  };

  const handleRevokeSession = async (id) => {
    try {
      await authService.revokeSession(id);
      toast.success('Session revoked');
      loadSecurityLogs();
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  return (
    <div className="space-y-6">
      <div className="erp-card p-6 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div className="flex items-center gap-4">
          <div className="relative h-16 w-16 rounded-2xl bg-navy-900 text-white flex items-center justify-center text-xl font-bold overflow-hidden">
            {user?.avatar_url ? (
              <img
                src={`${import.meta.env.VITE_API_BASE_URL?.replace('/api/v1', '') || 'http://127.0.0.1:8000'}${user.avatar_url}`}
                alt={user.full_name}
                className="h-full w-full object-cover"
              />
            ) : (
              user?.full_name?.[0]?.toUpperCase() || 'U'
            )}
          </div>
          <div>
            <h1 className="text-xl font-bold text-slate-900 dark:text-white">{user?.full_name}</h1>
            <p className="text-sm text-slate-500 dark:text-slate-400">
              {user?.email} · {activeCompany?.name}
            </p>
            <div className="mt-1.5 flex flex-wrap gap-1.5">
              {roles.map((r) => (
                <span
                  key={r}
                  className="inline-flex items-center gap-1 rounded-full bg-blue-50 px-2.5 py-0.5 text-xs font-semibold text-blue-700 dark:bg-blue-950/60 dark:text-blue-300"
                >
                  <Shield className="h-3 w-3" /> {r}
                </span>
              ))}
            </div>
          </div>
        </div>
        <label className="inline-flex items-center gap-2 rounded-xl border border-slate-300 dark:border-slate-700 px-4 py-2 text-sm font-medium cursor-pointer hover:bg-slate-50 dark:hover:bg-slate-800">
          {uploading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Camera className="h-4 w-4" />}
          <span>{uploading ? 'Uploading...' : 'Upload Avatar'}</span>
          <input type="file" accept="image/png,image/jpeg,image/webp" onChange={onAvatarChange} className="hidden" />
        </label>
      </div>

      <div className="grid lg:grid-cols-2 gap-6">
        <div className="erp-card p-6">
          <h2 className="text-base font-bold text-slate-900 dark:text-white flex items-center gap-2 mb-4">
            <UserCheck className="h-4 w-4 text-blue-600" /> Profile Details
          </h2>
          <form onSubmit={profileForm.handleSubmit(onSaveProfile)} className="space-y-4">
            <div>
              <label className="block text-sm font-medium mb-1">Full Name</label>
              <input
                type="text"
                {...profileForm.register('full_name')}
                className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3.5 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-sm font-medium mb-1">Phone Number</label>
              <input
                type="text"
                {...profileForm.register('phone')}
                className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3.5 py-2 text-sm"
              />
            </div>
            <button
              type="submit"
              className="erp-gradient-navy text-white px-4 py-2 rounded-xl text-sm font-semibold cursor-pointer"
            >
              Save Changes
            </button>
          </form>
        </div>

        <div className="erp-card p-6">
          <h2 className="text-base font-bold text-slate-900 dark:text-white flex items-center gap-2 mb-4">
            <KeyRound className="h-4 w-4 text-blue-600" /> Change Password
          </h2>
          <form onSubmit={pwdForm.handleSubmit(onChangePassword)} className="space-y-3.5">
            <div>
              <label className="block text-sm font-medium mb-1">Current Password</label>
              <input
                type="password"
                {...pwdForm.register('current_password')}
                className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3.5 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-sm font-medium mb-1">New Password</label>
              <input
                type="password"
                {...pwdForm.register('new_password')}
                className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3.5 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-sm font-medium mb-1">Confirm New Password</label>
              <input
                type="password"
                {...pwdForm.register('confirm_password')}
                className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3.5 py-2 text-sm"
              />
              {pwdForm.formState.errors.confirm_password && (
                <p className="mt-1 text-xs text-rose-600">
                  {pwdForm.formState.errors.confirm_password.message}
                </p>
              )}
            </div>
            <button
              type="submit"
              className="erp-gradient-navy text-white px-4 py-2 rounded-xl text-sm font-semibold cursor-pointer"
            >
              Update Password
            </button>
          </form>
        </div>
      </div>

      <div className="grid lg:grid-cols-2 gap-6">
        <div className="erp-card p-6">
          <h2 className="text-base font-bold mb-4 flex items-center gap-2">
            <Laptop className="h-4 w-4 text-blue-600" /> Active & Recent Sessions
          </h2>
          <div className="space-y-2.5">
            {sessions.map((s) => (
              <div
                key={s.id}
                className="flex items-center justify-between rounded-xl border border-slate-200 dark:border-slate-800 px-3.5 py-2.5 text-xs"
              >
                <div>
                  <p className="font-semibold text-slate-800 dark:text-slate-200">
                    {s.ip_address || 'Local Session'}
                  </p>
                  <p className="text-slate-500 truncate max-w-xs">{s.user_agent || 'Browser'}</p>
                  <p className="text-slate-400">
                    Created {dayjs(s.created_at).format('DD MMM YYYY, HH:mm')}
                  </p>
                </div>
                {s.revoked_at ? (
                  <span className="rounded-full bg-slate-100 dark:bg-slate-800 px-2.5 py-0.5 text-slate-500">
                    Revoked
                  </span>
                ) : (
                  <button
                    onClick={() => handleRevokeSession(s.id)}
                    className="inline-flex items-center gap-1 text-rose-600 hover:underline cursor-pointer"
                  >
                    <Trash2 className="h-3.5 w-3.5" /> Revoke
                  </button>
                )}
              </div>
            ))}
          </div>
        </div>

        <div className="erp-card p-6">
          <h2 className="text-base font-bold mb-4">Login Activity Log</h2>
          <div className="space-y-2 max-h-72 overflow-y-auto">
            {activities.map((a) => (
              <div
                key={a.id}
                className="flex items-center justify-between rounded-xl border border-slate-200 dark:border-slate-800 px-3.5 py-2 text-xs"
              >
                <div>
                  <p className="font-medium">{a.email_attempted}</p>
                  <p className="text-slate-400">{dayjs(a.created_at).format('DD MMM YYYY, HH:mm')}</p>
                </div>
                <span
                  className={`rounded-full px-2.5 py-0.5 font-semibold ${
                    a.status === 'SUCCESS'
                      ? 'bg-emerald-50 text-emerald-700 dark:bg-emerald-950/50 dark:text-emerald-300'
                      : 'bg-rose-50 text-rose-700 dark:bg-rose-950/50 dark:text-rose-300'
                  }`}
                >
                  {a.status}
                </span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
