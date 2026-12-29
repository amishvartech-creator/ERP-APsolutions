import { useCallback, useEffect, useState } from 'react';
import { motion } from 'framer-motion';
import dayjs from 'dayjs';
import toast from 'react-hot-toast';
import {
  AlertTriangle,
  ArrowDownRight,
  ArrowUpRight,
  Boxes,
  Building,
  Calendar,
  CreditCard,
  DollarSign,
  Package,
  Receipt,
  RefreshCw,
  ShoppingBag,
  TrendingUp,
  UserCheck,
  Users,
  Wallet,
} from 'lucide-react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';

import { dashboardService } from '@/services/dashboardService';
import { extractErrorMessage } from '@/services/apiClient';
import { useAuthStore } from '@/store/authStore';
import { CardSkeleton, TableSkeleton } from '@/components/common/SkeletonLoader';

const RANGE_OPTIONS = [
  { key: 'today', label: 'Today' },
  { key: 'yesterday', label: 'Yesterday' },
  { key: 'this_week', label: 'This Week' },
  { key: 'this_month', label: 'This Month' },
  { key: 'last_month', label: 'Last Month' },
  { key: 'this_year', label: 'This Year' },
  { key: 'custom', label: 'Custom Date Range' },
];

const CHART_COLORS = ['#1d4ed8', '#0ea5e9', '#10b981', '#f59e0b', '#8b5cf6', '#ef4444'];

const formatMoney = (val, symbol = '₹') => {
  const num = Number(val || 0);
  return `${symbol}${num.toLocaleString('en-IN', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
};

export default function DashboardPage() {
  const activeCompany = useAuthStore((s) => s.activeCompany);
  const symbol = activeCompany?.currency_symbol || '₹';

  const [preset, setPreset] = useState('this_month');
  const [customStart, setCustomStart] = useState(dayjs().startOf('month').format('YYYY-MM-DD'));
  const [customEnd, setCustomEnd] = useState(dayjs().format('YYYY-MM-DD'));
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);

  const fetchDashboard = useCallback(
    async (selectedPreset = preset, start = customStart, end = customEnd) => {
      if (selectedPreset === 'custom' && (!start || !end)) return;
      setLoading(true);
      try {
        const res = await dashboardService.getDashboard({
          range: selectedPreset,
          start_date: start,
          end_date: end,
        });
        setData(res);
      } catch (err) {
        toast.error(extractErrorMessage(err, 'Unable to load dashboard metrics'));
      } finally {
        setLoading(false);
      }
    },
    [preset, customStart, customEnd]
  );

  useEffect(() => {
    fetchDashboard(preset, customStart, customEnd);
  }, [activeCompany?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  const handlePresetClick = (key) => {
    setPreset(key);
    if (key !== 'custom') {
      fetchDashboard(key, customStart, customEnd);
    }
  };

  const kpis = data?.kpis;
  const kpiCards = kpis
    ? [
        { label: 'Total Sales', value: formatMoney(kpis.total_sales, symbol), icon: ShoppingBag, tone: 'blue' },
        { label: 'Total Purchases', value: formatMoney(kpis.total_purchases, symbol), icon: CreditCard, tone: 'indigo' },
        { label: 'Total Revenue', value: formatMoney(kpis.total_revenue, symbol), icon: TrendingUp, tone: 'emerald' },
        { label: 'Total Expenses', value: formatMoney(kpis.total_expenses, symbol), icon: Receipt, tone: 'amber' },
        {
          label: 'Net Profit',
          value: formatMoney(kpis.net_profit, symbol),
          icon: DollarSign,
          tone: Number(kpis.net_profit) >= 0 ? 'emerald' : 'rose',
        },
        { label: 'Outstanding Payments', value: formatMoney(kpis.outstanding_payments, symbol), icon: ArrowUpRight, tone: 'rose' },
        { label: 'Outstanding Receivables', value: formatMoney(kpis.outstanding_receivables, symbol), icon: ArrowDownRight, tone: 'sky' },
        { label: 'Total Customers', value: String(kpis.total_customers), icon: Users, tone: 'blue' },
        { label: 'Total Suppliers', value: String(kpis.total_suppliers), icon: Building, tone: 'slate' },
        { label: 'Total Employees', value: String(kpis.total_employees), icon: UserCheck, tone: 'indigo' },
        { label: 'Total Products', value: String(kpis.total_products), icon: Package, tone: 'sky' },
        {
          label: 'Low Stock Products',
          value: String(kpis.low_stock_products),
          icon: kpis.low_stock_products > 0 ? AlertTriangle : Boxes,
          tone: kpis.low_stock_products > 0 ? 'rose' : 'emerald',
        },
      ]
    : [];

  const toneClasses = {
    blue: 'bg-blue-50 text-blue-700 dark:bg-blue-950/60 dark:text-blue-300',
    indigo: 'bg-indigo-50 text-indigo-700 dark:bg-indigo-950/60 dark:text-indigo-300',
    emerald: 'bg-emerald-50 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300',
    amber: 'bg-amber-50 text-amber-700 dark:bg-amber-950/60 dark:text-amber-300',
    rose: 'bg-rose-50 text-rose-700 dark:bg-rose-950/60 dark:text-rose-300',
    sky: 'bg-sky-50 text-sky-700 dark:bg-sky-950/60 dark:text-sky-300',
    slate: 'bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300',
  };

  const monthlySeries = (data?.monthly_series || []).map((row) => ({
    ...row,
    sales: Number(row.sales),
    purchases: Number(row.purchases),
    revenue: Number(row.revenue),
    expenses: Number(row.expenses),
    net_profit: Number(row.net_profit),
  }));

  const expenseAnalysis = (data?.expense_analysis || []).map((row) => ({
    ...row,
    amount: Number(row.amount),
  }));

  const deptPerf = (data?.department_performance || []).map((row) => ({
    ...row,
    expenses: Number(row.expenses),
    payroll: Number(row.payroll),
  }));

  return (
    <div className="space-y-6">
      <div className="erp-card p-4 flex flex-col xl:flex-row xl:items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-1.5">
          {RANGE_OPTIONS.map((opt) => (
            <button
              key={opt.key}
              type="button"
              onClick={() => handlePresetClick(opt.key)}
              className={`rounded-xl px-3 py-1.5 text-xs font-semibold transition cursor-pointer ${
                preset === opt.key
                  ? 'erp-gradient-navy text-white shadow-sm'
                  : 'bg-slate-100 text-slate-700 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300'
              }`}
            >
              {opt.label}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {preset === 'custom' && (
            <>
              <input
                type="date"
                aria-label="Start date"
                value={customStart}
                onChange={(e) => setCustomStart(e.target.value)}
                className="rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-2.5 py-1.5 text-xs"
              />
              <span className="text-xs text-slate-400">to</span>
              <input
                type="date"
                aria-label="End date"
                value={customEnd}
                onChange={(e) => setCustomEnd(e.target.value)}
                className="rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-2.5 py-1.5 text-xs"
              />
              <button
                type="button"
                onClick={() => fetchDashboard('custom', customStart, customEnd)}
                className="rounded-xl bg-blue-600 text-white px-3 py-1.5 text-xs font-semibold cursor-pointer"
              >
                Apply
              </button>
            </>
          )}

          {data && (
            <span className="inline-flex items-center gap-1.5 text-xs text-slate-500 px-2">
              <Calendar className="h-3.5 w-3.5" />
              {data.start_date} to {data.end_date}
            </span>
          )}

          <button
            type="button"
            onClick={() => fetchDashboard(preset, customStart, customEnd)}
            aria-label="Refresh dashboard"
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 dark:border-slate-700 px-3 py-1.5 text-xs font-semibold hover:bg-slate-50 dark:hover:bg-slate-800 cursor-pointer"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            <span>Refresh</span>
          </button>
        </div>
      </div>

      {loading && !data ? (
        <>
          <CardSkeleton count={12} />
          <TableSkeleton rows={5} />
        </>
      ) : (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
            {kpiCards.map((card, idx) => {
              const Icon = card.icon;
              return (
                <motion.div
                  key={card.label}
                  initial={{ opacity: 0, y: 10 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.2, delay: idx * 0.02 }}
                  className="erp-card p-5 flex items-center justify-between hover:shadow-md"
                >
                  <div>
                    <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                      {card.label}
                    </p>
                    <p className="mt-1.5 text-xl font-extrabold text-slate-900 dark:text-white">
                      {card.value}
                    </p>
                  </div>
                  <div className={`h-11 w-11 rounded-2xl flex items-center justify-center ${toneClasses[card.tone]}`}>
                    <Icon className="h-5 w-5" />
                  </div>
                </motion.div>
              );
            })}
          </div>

          <div className="grid lg:grid-cols-2 gap-6">
            <div className="erp-card p-5">
              <h2 className="text-sm font-bold mb-4">Monthly Revenue Chart</h2>
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={monthlySeries}>
                    <defs>
                      <linearGradient id="revGrad" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#1d4ed8" stopOpacity={0.35} />
                        <stop offset="95%" stopColor="#1d4ed8" stopOpacity={0.0} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="month" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Area
                      type="monotone"
                      dataKey="revenue"
                      name="Revenue"
                      stroke="#1d4ed8"
                      fillOpacity={1}
                      fill="url(#revGrad)"
                      strokeWidth={2.5}
                    />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="erp-card p-5">
              <h2 className="text-sm font-bold mb-4">Sales vs Purchase Chart</h2>
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={monthlySeries}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="month" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Legend />
                    <Bar dataKey="sales" name="Sales" fill="#1d4ed8" radius={[6, 6, 0, 0]} />
                    <Bar dataKey="purchases" name="Purchases" fill="#0ea5e9" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="erp-card p-5">
              <h2 className="text-sm font-bold mb-4">Profit and Loss Chart</h2>
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={monthlySeries}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="month" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Legend />
                    <Line type="monotone" dataKey="revenue" name="Income" stroke="#10b981" strokeWidth={2} />
                    <Line type="monotone" dataKey="expenses" name="Expenses" stroke="#f59e0b" strokeWidth={2} />
                    <Line type="monotone" dataKey="net_profit" name="Net Profit" stroke="#1d4ed8" strokeWidth={2.5} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="erp-card p-5">
              <h2 className="text-sm font-bold mb-4">Expense Analysis</h2>
              {expenseAnalysis.length === 0 ? (
                <div className="h-72 flex items-center justify-center text-sm text-slate-400">
                  No approved expenses in selected period.
                </div>
              ) : (
                <div className="h-72">
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie
                        data={expenseAnalysis}
                        dataKey="amount"
                        nameKey="category"
                        cx="50%"
                        cy="50%"
                        innerRadius={55}
                        outerRadius={90}
                        paddingAngle={3}
                      >
                        {expenseAnalysis.map((_, index) => (
                          <Cell key={index} fill={CHART_COLORS[index % CHART_COLORS.length]} />
                        ))}
                      </Pie>
                      <Tooltip />
                      <Legend />
                    </PieChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>
          </div>

          <div className="grid lg:grid-cols-2 gap-6">
            <div className="erp-card p-5">
              <h2 className="text-sm font-bold mb-4">Department-Wise Performance</h2>
              {deptPerf.length === 0 ? (
                <div className="h-64 flex items-center justify-center text-sm text-slate-400">
                  No department records found yet.
                </div>
              ) : (
                <div className="h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={deptPerf}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis dataKey="department" tick={{ fontSize: 11 }} />
                      <YAxis tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Legend />
                      <Bar dataKey="expenses" name="Expenses" fill="#f59e0b" radius={[6, 6, 0, 0]} />
                      <Bar dataKey="payroll" name="Payroll" fill="#6366f1" radius={[6, 6, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>

            <div className="erp-card p-5">
              <h2 className="text-sm font-bold mb-4">Top-Selling Products</h2>
              {(data?.top_selling_products || []).length === 0 ? (
                <div className="h-64 flex items-center justify-center text-sm text-slate-400">
                  No sales invoice items recorded in selected period.
                </div>
              ) : (
                <div className="space-y-3">
                  {data.top_selling_products.map((prod) => (
                    <div
                      key={prod.product_id}
                      className="flex items-center justify-between rounded-xl border border-slate-100 dark:border-slate-800 px-3.5 py-2.5"
                    >
                      <div>
                        <p className="text-sm font-semibold">{prod.product_name}</p>
                        <p className="text-xs text-slate-500">
                          SKU: {prod.sku} · Qty Sold: {Number(prod.quantity_sold)}
                        </p>
                      </div>
                      <span className="text-sm font-bold text-blue-700 dark:text-blue-400">
                        {formatMoney(prod.revenue, symbol)}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>

          <div className="grid lg:grid-cols-12 gap-6">
            <div className="lg:col-span-7 erp-card p-5">
              <h2 className="text-sm font-bold mb-4 flex items-center gap-2">
                <Wallet className="h-4 w-4 text-blue-600" /> Recent Transactions
              </h2>
              {(data?.recent_transactions || []).length === 0 ? (
                <p className="py-8 text-center text-sm text-slate-400">No recent transactions.</p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-slate-200 dark:border-slate-800 text-slate-500 uppercase">
                      <tr>
                        <th className="py-2 pr-3">Reference</th>
                        <th className="py-2 pr-3">Type</th>
                        <th className="py-2 pr-3">Party</th>
                        <th className="py-2 pr-3">Date</th>
                        <th className="py-2 pr-3">Status</th>
                        <th className="py-2 text-right">Amount</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                      {data.recent_transactions.map((tx) => (
                        <tr key={tx.id}>
                          <td className="py-2.5 pr-3 font-semibold">{tx.reference}</td>
                          <td className="py-2.5 pr-3">{tx.tx_type}</td>
                          <td className="py-2.5 pr-3">{tx.party}</td>
                          <td className="py-2.5 pr-3 text-slate-500">{tx.tx_date}</td>
                          <td className="py-2.5 pr-3">
                            <span className="rounded-full bg-slate-100 dark:bg-slate-800 px-2 py-0.5 font-semibold">
                              {tx.status}
                            </span>
                          </td>
                          <td className="py-2.5 text-right font-bold">
                            {formatMoney(tx.amount, symbol)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>

            <div className="lg:col-span-5 erp-card p-5">
              <h2 className="text-sm font-bold mb-4">Recent Activities</h2>
              {(data?.recent_activities || []).length === 0 ? (
                <p className="py-8 text-center text-sm text-slate-400">No recent audit activities.</p>
              ) : (
                <div className="space-y-2.5 max-h-72 overflow-y-auto">
                  {data.recent_activities.map((act) => (
                    <div
                      key={act.id}
                      className="rounded-xl border border-slate-100 dark:border-slate-800 px-3.5 py-2.5 text-xs flex items-center justify-between"
                    >
                      <div>
                        <p className="font-semibold">
                          {act.actor_name} · <span className="text-blue-600">{act.action}</span>
                        </p>
                        <p className="text-slate-500">Module: {act.module}</p>
                      </div>
                      <span className="text-slate-400">
                        {dayjs(act.created_at).format('DD MMM, HH:mm')}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </>
      )}
    </div>
  );
}
