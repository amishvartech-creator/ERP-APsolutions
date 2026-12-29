import { useCallback, useEffect, useState } from 'react';
import dayjs from 'dayjs';
import toast from 'react-hot-toast';
import {
  BarChart3,
  CheckCircle2,
  CreditCard,
  Download,
  FileText,
  Layers,
  Play,
  Plus,
  Trash2,
  Wallet,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';

import { hrService, payrollService } from '@/services/hrService';
import { extractErrorMessage } from '@/services/apiClient';
import { useAuthStore } from '@/store/authStore';
import Modal from '@/components/common/Modal';

export default function PayrollPage() {
  const { activeCompany, hasPermission } = useAuthStore();
  const symbol = activeCompany?.currency_symbol || '₹';

  const [tab, setTab] = useState('runs');
  const [payMonth, setPayMonth] = useState(dayjs().month() + 1);
  const [payYear, setPayYear] = useState(dayjs().year());

  const [runs, setRuns] = useState([]);
  const [structures, setStructures] = useState([]);
  const [employees, setEmployees] = useState([]);
  const [reports, setReports] = useState(null);

  const [processModalOpen, setProcessModalOpen] = useState(false);
  const [workingDays, setWorkingDays] = useState('26');

  const [structModalOpen, setStructModalOpen] = useState(false);
  const [structForm, setStructForm] = useState({
    employee_id: '',
    basic_salary: '30000',
    hra: '12000',
    conveyance_allowance: '2000',
    special_allowance: '6000',
    pf_deduction: '3600',
    tax_deduction: '2400',
    professional_tax: '200',
    overtime_rate_per_hour: '250',
    effective_from: dayjs().startOf('month').format('YYYY-MM-DD'),
  });

  const loadData = useCallback(async () => {
    try {
      const [payRows, empRows] = await Promise.all([
        payrollService.listPayroll({ pay_month: payMonth, pay_year: payYear }),
        hrService.listEmployees(),
      ]);
      setRuns(payRows || []);
      setEmployees(empRows || []);

      if (tab === 'structures') {
        setStructures((await payrollService.listStructures()) || []);
      } else if (tab === 'reports') {
        setReports(await payrollService.getReports({ pay_month: payMonth, pay_year: payYear }));
      }
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  }, [tab, payMonth, payYear, activeCompany?.id]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const structGross =
    Number(structForm.basic_salary || 0) +
    Number(structForm.hra || 0) +
    Number(structForm.conveyance_allowance || 0) +
    Number(structForm.special_allowance || 0);
  const structDeductions =
    Number(structForm.pf_deduction || 0) +
    Number(structForm.tax_deduction || 0) +
    Number(structForm.professional_tax || 0);

  const handleProcessPayroll = async (e) => {
    e.preventDefault();
    try {
      const res = await payrollService.processPayroll({
        pay_month: Number(payMonth),
        pay_year: Number(payYear),
        working_days: Number(workingDays),
      });
      toast.success(`Processed ${res.processed_count} payroll run(s), skipped ${res.skipped_count}`);
      setProcessModalOpen(false);
      loadData();
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  const handleSaveStructure = async (e) => {
    e.preventDefault();
    try {
      await payrollService.saveStructure({
        ...structForm,
        employee_id: Number(structForm.employee_id),
        basic_salary: Number(structForm.basic_salary),
        hra: Number(structForm.hra || 0),
        conveyance_allowance: Number(structForm.conveyance_allowance || 0),
        special_allowance: Number(structForm.special_allowance || 0),
        pf_deduction: Number(structForm.pf_deduction || 0),
        tax_deduction: Number(structForm.tax_deduction || 0),
        professional_tax: Number(structForm.professional_tax || 0),
        overtime_rate_per_hour: Number(structForm.overtime_rate_per_hour || 0),
      });
      toast.success('Salary structure saved');
      setStructModalOpen(false);
      loadData();
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  return (
    <div className="space-y-5">
      <div className="erp-card p-4 flex flex-col xl:flex-row xl:items-center justify-between gap-3">
        <div className="flex flex-wrap gap-1.5">
          {[
            { id: 'runs', label: 'Payroll Runs', icon: Wallet },
            { id: 'structures', label: 'Salary Structures', icon: Layers },
            { id: 'reports', label: 'Payroll Reports', icon: BarChart3 },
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
          <select value={payMonth} onChange={(e) => setPayMonth(Number(e.target.value))} className="rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-1.5 text-xs">
            {Array.from({ length: 12 }, (_, i) => i + 1).map((m) => (
              <option key={m} value={m}>Month {m}</option>
            ))}
          </select>
          <input type="number" value={payYear} onChange={(e) => setPayYear(Number(e.target.value))} className="w-24 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-1.5 text-xs" />

          {hasPermission('payroll', 'export') && (
            <button
              type="button"
              onClick={() => payrollService.exportExcel({ pay_month: payMonth, pay_year: payYear })}
              className="inline-flex items-center gap-1 rounded-xl border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-xs font-semibold cursor-pointer"
            >
              <Download className="h-3.5 w-3.5" /> Export Excel
            </button>
          )}
          {hasPermission('payroll', 'create') && tab === 'runs' && (
            <button
              type="button"
              onClick={() => setProcessModalOpen(true)}
              className="inline-flex items-center gap-1 erp-gradient-navy text-white rounded-xl px-4 py-1.5 text-xs font-semibold cursor-pointer"
            >
              <Play className="h-3.5 w-3.5" /> Process Monthly Payroll
            </button>
          )}
          {hasPermission('payroll', 'create') && tab === 'structures' && (
            <button
              type="button"
              onClick={() => {
                setStructForm((prev) => ({ ...prev, employee_id: employees[0]?.id ? String(employees[0].id) : '' }));
                setStructModalOpen(true);
              }}
              className="inline-flex items-center gap-1 erp-gradient-navy text-white rounded-xl px-4 py-1.5 text-xs font-semibold cursor-pointer"
            >
              <Plus className="h-3.5 w-3.5" /> Define Salary Structure
            </button>
          )}
        </div>
      </div>

      {tab === 'runs' && (
        <div className="erp-card overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 dark:bg-slate-800/70 text-xs uppercase text-slate-500 border-b border-slate-200 dark:border-slate-800">
              <tr>
                <th className="px-4 py-3">Payroll #</th>
                <th className="px-4 py-3">Employee</th>
                <th className="px-4 py-3 text-right">Days (Work / LOP / OT)</th>
                <th className="px-4 py-3 text-right">Gross</th>
                <th className="px-4 py-3 text-right">Deductions</th>
                <th className="px-4 py-3 text-right">Net Pay</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {runs.map((r) => (
                <tr key={r.id}>
                  <td className="px-4 py-3 font-mono text-xs font-bold">{r.payroll_number}</td>
                  <td className="px-4 py-3">
                    <div className="font-semibold">{r.employee_code} · {r.employee_name}</div>
                    <div className="text-xs text-slate-500">{r.department_name || 'Unassigned'}</div>
                  </td>
                  <td className="px-4 py-3 text-right text-xs font-mono">
                    {r.present_days} / {r.lop_days} / {r.overtime_hours}h
                  </td>
                  <td className="px-4 py-3 text-right">{symbol}{Number(r.gross_salary).toFixed(2)}</td>
                  <td className="px-4 py-3 text-right text-rose-600">{symbol}{Number(r.deductions_total).toFixed(2)}</td>
                  <td className="px-4 py-3 text-right font-bold">{symbol}{Number(r.net_salary).toFixed(2)}</td>
                  <td className="px-4 py-3">
                    <span className="rounded-full bg-slate-100 dark:bg-slate-800 px-2.5 py-0.5 text-xs font-semibold">{r.status}</span>
                  </td>
                  <td className="px-4 py-3 flex flex-wrap gap-1.5">
                    {r.status === 'DRAFT' && hasPermission('payroll', 'approve') && (
                      <button
                        type="button"
                        onClick={async () => {
                          await payrollService.approvePayroll(r.id);
                          toast.success('Payroll approved & GL accrued');
                          loadData();
                        }}
                        className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 text-white px-2.5 py-1 text-xs font-semibold cursor-pointer"
                      >
                        <CheckCircle2 className="h-3.5 w-3.5" /> Approve
                      </button>
                    )}
                    {r.status === 'APPROVED' && hasPermission('payroll', 'approve') && (
                      <button
                        type="button"
                        onClick={async () => {
                          await payrollService.payPayroll(r.id, { payment_method: 'BANK_TRANSFER' });
                          toast.success('Salary paid & posted to bank ledger');
                          loadData();
                        }}
                        className="inline-flex items-center gap-1 rounded-lg bg-blue-600 text-white px-2.5 py-1 text-xs font-semibold cursor-pointer"
                      >
                        <CreditCard className="h-3.5 w-3.5" /> Pay
                      </button>
                    )}
                    {hasPermission('payroll', 'print') && (
                      <button
                        type="button"
                        onClick={() => payrollService.downloadPayslipPdf(r.id, r.payroll_number)}
                        className="inline-flex items-center gap-1 rounded-lg border border-slate-200 dark:border-slate-700 px-2 py-1 text-xs font-semibold cursor-pointer"
                      >
                        <FileText className="h-3.5 w-3.5" /> Payslip PDF
                      </button>
                    )}
                    {r.status === 'DRAFT' && hasPermission('payroll', 'delete') && (
                      <button
                        type="button"
                        onClick={async () => {
                          await payrollService.deletePayroll(r.id);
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
              {runs.length === 0 && (
                <tr><td colSpan={8} className="px-4 py-8 text-center text-sm text-slate-400">No payroll runs for {payMonth}/{payYear}.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      )}

      {tab === 'structures' && (
        <div className="erp-card overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 dark:bg-slate-800/70 text-xs uppercase text-slate-500 border-b border-slate-200 dark:border-slate-800">
              <tr>
                <th className="px-4 py-3">Employee</th>
                <th className="px-4 py-3 text-right">Basic</th>
                <th className="px-4 py-3 text-right">HRA + Allowances</th>
                <th className="px-4 py-3 text-right">Gross CTC</th>
                <th className="px-4 py-3 text-right">OT Rate/Hr</th>
                <th className="px-4 py-3">Effective From</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {structures.map((s) => (
                <tr key={s.id}>
                  <td className="px-4 py-3 font-semibold">{s.employee_code} · {s.employee_name}</td>
                  <td className="px-4 py-3 text-right">{symbol}{Number(s.basic_salary).toFixed(2)}</td>
                  <td className="px-4 py-3 text-right">{symbol}{(Number(s.hra) + Number(s.conveyance_allowance) + Number(s.special_allowance)).toFixed(2)}</td>
                  <td className="px-4 py-3 text-right font-bold">{symbol}{Number(s.monthly_gross).toFixed(2)}</td>
                  <td className="px-4 py-3 text-right">{symbol}{Number(s.overtime_rate_per_hour).toFixed(2)}</td>
                  <td className="px-4 py-3">{s.effective_from}</td>
                </tr>
              ))}
              {structures.length === 0 && (
                <tr><td colSpan={6} className="px-4 py-8 text-center text-sm text-slate-400">No active salary structures configured.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      )}

      {tab === 'reports' && reports && (
        <div className="space-y-4">
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
            {[
              { label: 'Total Payroll Runs', value: reports.total_runs },
              { label: 'Total Gross Payroll', value: `${symbol}${Number(reports.total_gross).toLocaleString('en-IN')}` },
              { label: 'Total Deductions', value: `${symbol}${Number(reports.total_deductions).toLocaleString('en-IN')}` },
              { label: 'Total Net Disbursable', value: `${symbol}${Number(reports.total_net).toLocaleString('en-IN')}` },
            ].map((k) => (
              <div key={k.label} className="erp-card p-4">
                <p className="text-xs text-slate-500">{k.label}</p>
                <p className="text-xl font-bold mt-1">{k.value}</p>
              </div>
            ))}
          </div>

          <div className="erp-card p-5">
            <h3 className="font-bold text-sm mb-3">Department-Wise Payroll Cost</h3>
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={reports.by_department.map((d) => ({ ...d, grossNum: Number(d.gross), netNum: Number(d.net) }))}>
                  <CartesianGrid strokeDasharray="3 3" opacity={0.15} />
                  <XAxis dataKey="department" tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Bar dataKey="grossNum" name="Gross Salary" fill="#1e3a8a" radius={[6, 6, 0, 0]} />
                  <Bar dataKey="netNum" name="Net Salary" fill="#10b981" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>
      )}

      <Modal open={processModalOpen} onClose={() => setProcessModalOpen(false)} title="Process Monthly Payroll">
        <form onSubmit={handleProcessPayroll} className="space-y-3">
          <div className="grid grid-cols-3 gap-2">
            <div>
              <label className="text-xs font-semibold">Month</label>
              <input type="number" min="1" max="12" value={payMonth} onChange={(e) => setPayMonth(Number(e.target.value))} className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            </div>
            <div>
              <label className="text-xs font-semibold">Year</label>
              <input type="number" value={payYear} onChange={(e) => setPayYear(Number(e.target.value))} className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            </div>
            <div>
              <label className="text-xs font-semibold">Working Days</label>
              <input type="number" step="0.5" min="1" max="31" value={workingDays} onChange={(e) => setWorkingDays(e.target.value)} className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            </div>
          </div>
          <p className="text-xs text-slate-500">Attendance absences, unpaid leaves, and overtime hours are automatically factored into earned salary.</p>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setProcessModalOpen(false)} className="rounded-xl border border-slate-300 dark:border-slate-700 px-4 py-2 text-xs font-semibold cursor-pointer">Cancel</button>
            <button type="submit" className="erp-gradient-navy text-white rounded-xl px-5 py-2 text-xs font-semibold cursor-pointer">Generate Payroll</button>
          </div>
        </form>
      </Modal>

      <Modal open={structModalOpen} onClose={() => setStructModalOpen(false)} title="Define Salary Structure" maxWidth="max-w-2xl">
        <form onSubmit={handleSaveStructure} className="grid grid-cols-1 md:grid-cols-2 gap-3">
          <div className="md:col-span-2">
            <label className="text-xs font-semibold">Employee *</label>
            <select required value={structForm.employee_id} onChange={(e) => setStructForm({ ...structForm, employee_id: e.target.value })} className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm">
              <option value="">Select Employee</option>
              {employees.map((em) => <option key={em.id} value={em.id}>{em.employee_code} · {em.full_name}</option>)}
            </select>
          </div>
          <div>
            <label className="text-xs font-semibold">Basic Salary ({symbol})</label>
            <input required type="number" step="0.01" min="1" value={structForm.basic_salary} onChange={(e) => setStructForm({ ...structForm, basic_salary: e.target.value })} className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="text-xs font-semibold">HRA ({symbol})</label>
            <input type="number" step="0.01" min="0" value={structForm.hra} onChange={(e) => setStructForm({ ...structForm, hra: e.target.value })} className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="text-xs font-semibold">Conveyance ({symbol})</label>
            <input type="number" step="0.01" min="0" value={structForm.conveyance_allowance} onChange={(e) => setStructForm({ ...structForm, conveyance_allowance: e.target.value })} className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="text-xs font-semibold">Special Allowance ({symbol})</label>
            <input type="number" step="0.01" min="0" value={structForm.special_allowance} onChange={(e) => setStructForm({ ...structForm, special_allowance: e.target.value })} className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="text-xs font-semibold">PF Deduction ({symbol})</label>
            <input type="number" step="0.01" min="0" value={structForm.pf_deduction} onChange={(e) => setStructForm({ ...structForm, pf_deduction: e.target.value })} className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="text-xs font-semibold">TDS / Income Tax ({symbol})</label>
            <input type="number" step="0.01" min="0" value={structForm.tax_deduction} onChange={(e) => setStructForm({ ...structForm, tax_deduction: e.target.value })} className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="text-xs font-semibold">Professional Tax ({symbol})</label>
            <input type="number" step="0.01" min="0" value={structForm.professional_tax} onChange={(e) => setStructForm({ ...structForm, professional_tax: e.target.value })} className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="text-xs font-semibold">Overtime Rate / Hr ({symbol})</label>
            <input type="number" step="0.01" min="0" value={structForm.overtime_rate_per_hour} onChange={(e) => setStructForm({ ...structForm, overtime_rate_per_hour: e.target.value })} className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          <div className="md:col-span-2 rounded-xl bg-slate-50 dark:bg-slate-800/60 p-3 flex justify-between text-xs font-semibold">
            <span>Monthly Gross: {symbol}{structGross.toFixed(2)}</span>
            <span>Deductions: {symbol}{structDeductions.toFixed(2)}</span>
            <span className="text-emerald-600">Net Take-Home: {symbol}{(structGross - structDeductions).toFixed(2)}</span>
          </div>
          <div className="md:col-span-2 flex justify-end gap-2">
            <button type="button" onClick={() => setStructModalOpen(false)} className="rounded-xl border border-slate-300 dark:border-slate-700 px-4 py-2 text-xs font-semibold cursor-pointer">Cancel</button>
            <button type="submit" className="erp-gradient-navy text-white rounded-xl px-5 py-2 text-xs font-semibold cursor-pointer">Save Structure</button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
