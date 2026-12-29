import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import toast from 'react-hot-toast';
import { KeyRound, Loader2 } from 'lucide-react';

import AuthShell from './AuthShell';
import { authService } from '@/services/authService';
import { extractErrorMessage } from '@/services/apiClient';

const schema = z
  .object({
    token: z.string().min(16, 'Enter a valid reset token'),
    new_password: z.string().min(8, 'Password must be at least 8 characters'),
    confirmPassword: z.string().min(8),
  })
  .refine((v) => v.new_password === v.confirmPassword, {
    message: 'Passwords do not match',
    path: ['confirmPassword'],
  });

export default function ResetPasswordPage() {
  const [params] = useSearchParams();
  const navigate = useNavigate();

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm({
    resolver: zodResolver(schema),
    defaultValues: { token: params.get('token') || '' },
  });

  const onSubmit = async ({ token, new_password }) => {
    try {
      await authService.resetPassword({ token, new_password });
      toast.success('Password reset successfully. Sign in with your new password.');
      navigate('/login');
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  return (
    <AuthShell title="Reset your password" subtitle="Enter your reset token and choose a strong password">
      <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
        <div>
          <label className="block text-sm font-medium text-slate-700 dark:text-slate-300 mb-1">
            Reset Token
          </label>
          <input
            type="text"
            {...register('token')}
            className="w-full rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-sm dark:border-slate-700 dark:bg-slate-800 dark:text-white"
          />
          {errors.token && <p className="mt-1 text-xs text-rose-600">{errors.token.message}</p>}
        </div>
        <div>
          <label className="block text-sm font-medium text-slate-700 dark:text-slate-300 mb-1">
            New Password
          </label>
          <input
            type="password"
            {...register('new_password')}
            className="w-full rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-sm dark:border-slate-700 dark:bg-slate-800 dark:text-white"
          />
          {errors.new_password && (
            <p className="mt-1 text-xs text-rose-600">{errors.new_password.message}</p>
          )}
        </div>
        <div>
          <label className="block text-sm font-medium text-slate-700 dark:text-slate-300 mb-1">
            Confirm New Password
          </label>
          <input
            type="password"
            {...register('confirmPassword')}
            className="w-full rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-sm dark:border-slate-700 dark:bg-slate-800 dark:text-white"
          />
          {errors.confirmPassword && (
            <p className="mt-1 text-xs text-rose-600">{errors.confirmPassword.message}</p>
          )}
        </div>
        <button
          type="submit"
          disabled={isSubmitting}
          className="w-full erp-gradient-navy text-white font-semibold py-2.5 px-4 rounded-xl flex items-center justify-center gap-2 cursor-pointer"
        >
          {isSubmitting ? <Loader2 className="h-4 w-4 animate-spin" /> : <KeyRound className="h-4 w-4" />}
          <span>Reset Password</span>
        </button>
      </form>
      <p className="mt-5 text-center text-sm text-slate-600 dark:text-slate-400">
        <Link to="/login" className="font-semibold text-blue-700 hover:underline dark:text-blue-400">
          Back to Sign In
        </Link>
      </p>
    </AuthShell>
  );
}
