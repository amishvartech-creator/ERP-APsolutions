import { useCallback, useEffect, useState } from 'react';
import dayjs from 'dayjs';
import toast from 'react-hot-toast';
import {
  ArrowUpDown,
  BarChart3,
  Download,
  FileSpreadsheet,
  FileText,
  Printer,
  Search,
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

import { reportService } from '@/services/reportService';
import { extractErrorMessage } from '@/services/apiClient';
import { useAuthStore } from '@/store/authStore';

const REPORT_TABS = [
  { id: 'sales', label: 'Sales' },
  { id: 'purchases', label: 'Purchases' },
  { id: 'inventory', label: 'Inventory' },
  { id: 'customers', label: 'Customers' },
  { id: 'suppliers', label: 'Suppliers' },
  { id: 'accounting', label: 'Accounting' },
  { id: 'expenses', label: 'Expenses' },
  { id: 'hr', label: 'HR' },
  { id: 'payroll', label: 'Payroll' },
  { id: 'profitability', label: 'Profitability' },
];

const PIE_COLORS = ['#1e3a8a', '#2563eb', '#10b981', '#f59e0b', '#e11d48', '#7c3aed'];

export default function ReportsPage() {
  const { activeCompany, hasPermission } = useAuthStore();
  const symbol = activeCompany?.currency_symbol || '₹';

  const [reportType, setReportType] = useState('sales');
  const [meta, setMeta] = useState({ departments: [], product_categories: [], expense_categories: [] });
  const [report, setReport] = useState(null);
  const [loading, setLoading] = useState(false);

  const [startDate, setStartDate] = useState(dayjs().startOf('month').format('YYYY-MM-DD'));
  const [endDate, setEndDate] = useState(dayjs().format('YYYY-MM-DD'));
  const [departmentId, setDepartmentId] = useState('');
  const [categoryId, setCategoryId] = useState('');
  const [search, setSearch] = useState('');
  const [sortBy, setSortBy] = useState('');
  const [sortDir, setSortDir] = useState('desc');

  const [trendChartMode, setTrendChartMode] = useState('bar');
  const [distChartMode, setDistChartMode] = useState('donut');

  useEffect(() => {
    reportService
      .getMetadata()
      .then((res) => setMeta(res?.filters || { departments: [], product_categories: [], expense_categories: [] }))
      .catch(() => {});
  }, [activeCompany?.id]);

  const loadReport = useCallback(async () => {
    setLoading(true);
    try {
      const res = await reportService.getReport(reportType, {
        start_date: startDate,
        end_date: endDate,
        department_id: departmentId || undefined,
        category_id: categoryId || undefined,
        search: search || undefined,
        sort_by: sortBy || undefined,
        sort_dir: sortDir,
      });
      setReport(res);
    } catch (err) {
      toast.error(extractErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [reportType, startDate, endDate, departmentId, categoryId, search, sortBy, sortDir, activeCompany?.id]);

  useEffect(() => {
    loadReport();
  }, [loadReport]);

  const filterParams = {
    start_date: startDate,
    end_date: endDate,
    department_id: departmentId || undefined,
    category_id: categoryId || undefined,
    search: search || undefined,
    sort_by: sortBy || undefined,
    sort_dir: sortDir,
  };

  const categoriesForReport =
    reportType === 'expenses' ? meta.expense_categories || [] : meta.product_categories || [];

  const handleSort = (colKey) => {
    if (sortBy === colKey) {
      setSortDir((d) => (d === 'desc' ? 'asc' : 'desc'));
    } else {
      setSortBy(colKey);
      setSortDir('desc');
    }
  };

  const formatCell = (val, type) => {
    if (val === null || val === undefined || val === '') return '—';
    if (type === 'currency') return `${symbol}${Number(val).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
    if (type === 'number') return Number(val).toLocaleString('en-IN');
    return String(val);
  };

  return (
    <div className="space-y-5">
      {/* Report Type Selector & Export Toolbar */}
      <div className="erp-card p-4 space-y-3 no-print">
        <div className="flex flex-col xl:flex-row xl:items-center justify-between gap-3">
          <div className="flex flex-wrap gap-1.5">
            {REPORT_TABS.map((t) => (
              <button
                key={t.id}
                type="button"
                onClick={() => {
                  setReportType(t.id);
                  setCategoryId('');
                  setSortBy('');
                }}
                className={`rounded-xl px-3 py-1.5 text-xs font-semibold cursor-pointer ${
                  reportType === t.id ? 'erp-gradient-navy text-white' : 'bg-slate-100 dark:bg-slate-800'
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {hasPermission('reports', 'export') && (
              <>
                <button
                  type="button"
                  onClick={() => reportService.exportReport(reportType, 'xlsx', filterParams)}
                  className="inline-flex items-center gap-1 rounded-xl border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-xs font-semibold cursor-pointer"
                >
                  <FileSpreadsheet className="h-3.5 w-3.5 text-emerald-600" /> Excel
                </button>
                <button
                  type="button"
                  onClick={() => reportService.exportReport(reportType, 'csv', filterParams)}
                  className="inline-flex items-center gap-1 rounded-xl border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-xs font-semibold cursor-pointer"
                >
                  <Download className="h-3.5 w-3.5 text-blue-600" /> CSV
                </button>
              </>
            )}
            {(hasPermission('reports', 'export') || hasPermission('reports', 'print')) && (
              <button
                type="button"
                onClick={() => reportService.exportReport(reportType, 'pdf', filterParams)}
                className="inline-flex items-center gap-1 rounded-xl border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-xs font-semibold cursor-pointer"
              >
                <FileText className="h-3.5 w-3.5 text-rose-600" /> PDF
              </button>
            )}
            {hasPermission('reports', 'print') && (
              <button
                type="button"
                onClick={() => window.print()}
                className="inline-flex items-center gap-1 erp-gradient-navy text-white rounded-xl px-3.5 py-1.5 text-xs font-semibold cursor-pointer"
              >
                <Printer className="h-3.5 w-3.5" /> Print
              </button>
            )}
          </div>
        </div>

        {/* Date, Department, Category, Search Filters */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-2.5 pt-2 border-t border-slate-100 dark:border-slate-800">
          <input type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} className="rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-1.5 text-xs" />
          <input type="date" value={endDate} onChange={(e) => setEndDate(e.target.value)} className="rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-1.5 text-xs" />
          <select value={departmentId} onChange={(e) => setDepartmentId(e.target.value)} className="rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-1.5 text-xs">
            <option value="">All Departments</option>
            {(meta.departments || []).map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
          </select>
          <select value={categoryId} onChange={(e) => setCategoryId(e.target.value)} className="rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-1.5 text-xs">
            <option value="">All Categories</option>
            {categoriesForReport.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
          <div className="relative">
            <Search className="h-3.5 w-3.5 absolute left-3 top-2.5 text-slate-400" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search results..."
              className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 pl-8 pr-3 py-1.5 text-xs"
            />
          </div>
        </div>
      </div>

      {/* Report Header & KPI Cards */}
      {report && (
        <>
          <div className="flex items-center justify-between">
            <h2 className="text-base font-bold flex items-center gap-2">
              <BarChart3 className="h-4 w-4 text-blue-600" /> {report.title}
            </h2>
            <span className="text-xs text-slate-500">
              {report.start_date} → {report.end_date} ({report.rows.length} rows)
            </span>
          </div>

          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
            {report.kpis.map((k) => (
              <div key={k.label} className="erp-card p-4">
                <p className="text-xs text-slate-500">{k.label}</p>
                <p className="text-xl font-bold mt-1">
                  {k.is_currency
                    ? `${symbol}${Number(k.value).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
                    : Number(k.value).toLocaleString('en-IN')}
                </p>
              </div>
            ))}
          </div>

          {/* Interactive Recharts Visualizations (Bar, Line, Area, Pie, Donut) */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
            <div className="erp-card p-5 lg:col-span-2">
              <div className="flex items-center justify-between mb-3">
                <h3 className="font-bold text-sm">Primary Analytical Visualization</h3>
                <div className="flex gap-1 no-print">
                  {[
                    { id: 'bar', label: 'Bar' },
                    { id: 'line', label: 'Line' },
                    { id: 'area', label: 'Area' },
                  ].map((m) => (
                    <button
                      key={m.id}
                      type="button"
                      onClick={() => setTrendChartMode(m.id)}
                      className={`rounded-lg px-2.5 py-1 text-xs font-semibold cursor-pointer ${
                        trendChartMode === m.id ? 'bg-blue-600 text-white' : 'bg-slate-100 dark:bg-slate-800'
                      }`}
                    >
                      {m.label}
                    </button>
                  ))}
                </div>
              </div>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  {trendChartMode === 'bar' ? (
                    <BarChart data={report.charts.bar_data}>
                      <CartesianGrid strokeDasharray="3 3" opacity={0.15} />
                      <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                      <YAxis tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Legend />
                      <Bar dataKey="primary" name="Primary" fill="#1e3a8a" radius={[6, 6, 0, 0]} />
                      <Bar dataKey="secondary" name="Secondary" fill="#10b981" radius={[6, 6, 0, 0]} />
                    </BarChart>
                  ) : trendChartMode === 'line' ? (
                    <LineChart data={report.charts.line_data}>
                      <CartesianGrid strokeDasharray="3 3" opacity={0.15} />
                      <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                      <YAxis tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Legend />
                      <Line type="monotone" dataKey="primary" name="Primary" stroke="#1e3a8a" strokeWidth={2.5} />
                      <Line type="monotone" dataKey="secondary" name="Secondary" stroke="#10b981" strokeWidth={2.5} />
                    </LineChart>
                  ) : (
                    <AreaChart data={report.charts.area_data}>
                      <CartesianGrid strokeDasharray="3 3" opacity={0.15} />
                      <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                      <YAxis tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Legend />
                      <Area type="monotone" dataKey="primary" name="Primary" stroke="#1e3a8a" fill="#1e3a8a33" />
                      <Area type="monotone" dataKey="secondary" name="Secondary" stroke="#10b981" fill="#10b98133" />
                    </AreaChart>
                  )}
                </ResponsiveContainer>
              </div>
            </div>

            <div className="erp-card p-5">
              <div className="flex items-center justify-between mb-3">
                <h3 className="font-bold text-sm">Composition Share</h3>
                <div className="flex gap-1 no-print">
                  {[
                    { id: 'donut', label: 'Donut' },
                    { id: 'pie', label: 'Pie' },
                  ].map((m) => (
                    <button
                      key={m.id}
                      type="button"
                      onClick={() => setDistChartMode(m.id)}
                      className={`rounded-lg px-2.5 py-1 text-xs font-semibold cursor-pointer ${
                        distChartMode === m.id ? 'bg-blue-600 text-white' : 'bg-slate-100 dark:bg-slate-800'
                      }`}
                    >
                      {m.label}
                    </button>
                  ))}
                </div>
              </div>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={distChartMode === 'donut' ? report.charts.donut_data : report.charts.pie_data}
                      dataKey="value"
                      nameKey="name"
                      cx="50%"
                      cy="50%"
                      innerRadius={distChartMode === 'donut' ? 48 : 0}
                      outerRadius={80}
                      paddingAngle={2}
                    >
                      {(report.charts.pie_data || []).map((_, idx) => (
                        <Cell key={idx} fill={PIE_COLORS[idx % PIE_COLORS.length]} />
                      ))}
                    </Pie>
                    <Tooltip />
                    <Legend />
                  </PieChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          {/* Sortable Data Table */}
          <div className="erp-card overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 dark:bg-slate-800/70 text-xs uppercase text-slate-500 border-b border-slate-200 dark:border-slate-800">
                <tr>
                  {report.columns.map((col) => (
                    <th
                      key={col.key}
                      onClick={() => handleSort(col.key)}
                      className={`px-4 py-3 cursor-pointer select-none ${
                        col.type !== 'text' ? 'text-right' : ''
                      }`}
                    >
                      <span className="inline-flex items-center gap-1">
                        {col.label}
                        <ArrowUpDown className="h-3 w-3 opacity-60" />
                      </span>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {loading && (
                  <tr>
                    <td colSpan={report.columns.length} className="px-4 py-8 text-center text-xs text-slate-400">
                      Loading report data...
                    </td>
                  </tr>
                )}
                {!loading &&
                  report.rows.map((row, rIdx) => (
                    <tr key={rIdx} className="hover:bg-slate-50/70 dark:hover:bg-slate-800/30">
                      {report.columns.map((col) => (
                        <td
                          key={col.key}
                          className={`px-4 py-2.5 text-xs ${
                            col.type !== 'text' ? 'text-right font-mono font-semibold' : ''
                          }`}
                        >
                          {formatCell(row[col.key], col.type)}
                        </td>
                      ))}
                    </tr>
                  ))}
                {!loading && report.rows.length === 0 && (
                  <tr>
                    <td colSpan={report.columns.length} className="px-4 py-8 text-center text-sm text-slate-400">
                      No matching records for the selected criteria.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}
