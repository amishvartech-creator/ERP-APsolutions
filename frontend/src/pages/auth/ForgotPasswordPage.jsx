import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import toast from 'react-hot-toast';
import { CheckCircle, Loader2, Mail } from 'lucide-react';

import AuthShell from './AuthShell';
import { authService } from '@/services/authService';
import { extractErrorMessage } from '@/services/apiClient';

const schema = z.object({
  email: z.string().email('Enter a valid email address'),
});

export default function ForgotPasswordPage() {
  const [submitted, setSubmitted] = useState(false);
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm({ resolver: zodResolver(schema) });

  const onSubmit = async ({ email }) => {
    try {
      await authService.forgotPassword(email);
      setSubmitted(true);
      toast.success('Reset request submitted');
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  return (
    <AuthShell
      title="Forgot your password?"
      subtitle="Enter your registered email to receive a password reset token"
    >
      {submitted ? (
        <div className="rounded-xl bg-emerald-50 dark:bg-emerald-950/40 border border-emerald-200 dark:border-emerald-800 p-4 text-sm text-emerald-800 dark:text-emerald-300 flex items-start gap-3">
          <CheckCircle className="h-5 w-5 shrink-0 mt-0.5" />
          <div>
            <p className="font-semibold">Check your inbox</p>
            <p className="mt-1">
              If an account matches that email, password reset instructions have been issued.
            </p>
            <Link to="/reset-password" className="inline-block mt-3 font-semibold underline">
              Have a reset token? Reset now
            </Link>
          </div>
        </div>
      ) : (
        <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
          <div>
            <label className="block text-sm font-medium text-slate-700 dark:text-slate-300 mb-1.5">
              Registered Email
            </label>
            <input
              type="email"
              placeholder="name@company.in"
              {...register('email')}
              className="w-full rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 text-sm dark:border-slate-700 dark:bg-slate-800 dark:text-white"
            />
            {errors.email && <p className="mt-1 text-xs text-rose-600">{errors.email.message}</p>}
          </div>
          <button
            type="submit"
            disabled={isSubmitting}
            className="w-full erp-gradient-navy text-white font-semibold py-2.5 px-4 rounded-xl flex items-center justify-center gap-2 cursor-pointer"
          >
            {isSubmitting ? <Loader2 className="h-4 w-4 animate-spin" /> : <Mail className="h-4 w-4" />}
            <span>Send Reset Instructions</span>
          </button>
        </form>
      )}
      <p className="mt-5 text-center text-sm text-slate-600 dark:text-slate-400">
        Remembered it?{' '}
        <Link to="/login" className="font-semibold text-blue-700 hover:underline dark:text-blue-400">
          Back to Sign In
        </Link>
      </p>
    </AuthShell>
  );
}
