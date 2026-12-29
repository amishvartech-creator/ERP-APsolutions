import { useCallback, useEffect, useState } from 'react';
import dayjs from 'dayjs';
import toast from 'react-hot-toast';
import {
  BookOpen,
  Calculator,
  CheckCircle2,
  Download,
  FileSpreadsheet,
  Landmark,
  Plus,
  RotateCcw,
  Scale,
  Trash2,
  Wallet,
} from 'lucide-react';

import { accountingService } from '@/services/accountingService';
import { extractErrorMessage } from '@/services/apiClient';
import { useAuthStore } from '@/store/authStore';
import Modal from '@/components/common/Modal';

export default function AccountingPage() {
  const { activeCompany, hasPermission } = useAuthStore();
  const symbol = activeCompany?.currency_symbol || '₹';

  const [tab, setTab] = useState('coa');
  const [accounts, setAccounts] = useState([]);
  const [journals, setJournals] = useState([]);
  const [ledgerMode, setLedgerMode] = useState('general');
  const [selectedAccountId, setSelectedAccountId] = useState('');
  const [ledgerData, setLedgerData] = useState({ opening_balance: 0, closing_balance: 0, entries: [] });
  const [arAp, setArAp] = useState({ total_receivables: 0, total_payables: 0, receivables: [], payables: [] });
  const [reconData, setReconData] = useState({ history: [], unreconciled_entries: [] });

  const [reportType, setReportType] = useState('trial_balance');
  const [startDate, setStartDate] = useState(dayjs().startOf('month').format('YYYY-MM-DD'));
  const [endDate, setEndDate] = useState(dayjs().format('YYYY-MM-DD'));
  const [reportData, setReportData] = useState(null);

  const [acctModal, setAcctModal] = useState(false);
  const [acctForm, setAcctForm] = useState({ code: '', name: '', account_type: 'EXPENSE', sub_type: 'OPERATING_EXPENSE', opening_balance: '0' });

  const [voucherModal, setVoucherModal] = useState(false);
  const [voucherForm, setVoucherForm] = useState({
    entry_date: dayjs().format('YYYY-MM-DD'),
    voucher_type: 'JOURNAL',
    narration: '',
    lines: [
      { account_id: '', debit_amount: '0', credit_amount: '0', description: '' },
      { account_id: '', debit_amount: '0', credit_amount: '0', description: '' },
    ],
  });

  const [reconForm, setReconForm] = useState({
    bank_account_id: '',
    statement_date: dayjs().format('YYYY-MM-DD'),
    statement_balance: '0',
    checkedIds: [],
  });

  const loadTab = useCallback(async () => {
    try {
      const accts = await accountingService.listAccounts();
      setAccounts(accts || []);
      const bankAccts = accts.filter((a) => a.sub_type === 'BANK' || a.sub_type === 'CASH');
      if (!reconForm.bank_account_id && bankAccts[0]) {
        setReconForm((prev) => ({ ...prev, bank_account_id: String(bankAccts[0].id) }));
      }

      if (tab === 'journals') {
        setJournals(await accountingService.listJournals());
      } else if (tab === 'ledgers') {
        if (ledgerMode === 'cash') setLedgerData(await accountingService.getCashBook({ start_date: startDate, end_date: endDate }));
        else if (ledgerMode === 'bank') setLedgerData(await accountingService.getBankBook({ start_date: startDate, end_date: endDate }));
        else setLedgerData(await accountingService.getGeneralLedger({ account_id: selectedAccountId || undefined, start_date: startDate, end_date: endDate }));
      } else if (tab === 'arap') {
        setArAp(await accountingService.getArAp());
      } else if (tab === 'reconciliation') {
        setReconData(await accountingService.getBankReconciliation());
      } else if (tab === 'reports') {
        if (reportType === 'trial_balance') setReportData(await accountingService.getTrialBalance(endDate));
        else if (reportType === 'profit_loss') setReportData(await accountingService.getProfitLoss(startDate, endDate));
        else if (reportType === 'balance_sheet') setReportData(await accountingService.getBalanceSheet(endDate));
        else setReportData(await accountingService.getCashFlow(startDate, endDate));
      }
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  }, [tab, ledgerMode, selectedAccountId, reportType, startDate, endDate, activeCompany?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    loadTab();
  }, [loadTab]);

  const openVoucherModal = () => {
    const a1 = accounts[0]?.id ? String(accounts[0].id) : '';
    const a2 = accounts[1]?.id ? String(accounts[1].id) : a1;
    setVoucherForm({
      entry_date: dayjs().format('YYYY-MM-DD'),
      voucher_type: 'JOURNAL',
      narration: '',
      lines: [
        { account_id: a1, debit_amount: '0', credit_amount: '0', description: '' },
        { account_id: a2, debit_amount: '0', credit_amount: '0', description: '' },
      ],
    });
    setVoucherModal(true);
  };

  const totalDr = voucherForm.lines.reduce((s, l) => s + Number(l.debit_amount || 0), 0);
  const totalCr = voucherForm.lines.reduce((s, l) => s + Number(l.credit_amount || 0), 0);
  const isVoucherBalanced = totalDr > 0 && Math.abs(totalDr - totalCr) < 0.005;

  const handleCreateAccount = async (e) => {
    e.preventDefault();
    try {
      await accountingService.createAccount({ ...acctForm, opening_balance: Number(acctForm.opening_balance || 0) });
      toast.success('Account added to Chart of Accounts');
      setAcctModal(false);
      loadTab();
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  const handleCreateVoucher = async (e) => {
    e.preventDefault();
    try {
      await accountingService.createVoucher({
        entry_date: voucherForm.entry_date,
        voucher_type: voucherForm.voucher_type,
        narration: voucherForm.narration,
        lines: voucherForm.lines.map((l) => ({
          account_id: Number(l.account_id),
          debit_amount: Number(l.debit_amount || 0),
          credit_amount: Number(l.credit_amount || 0),
          description: l.description || null,
        })),
      });
      toast.success(`${voucherForm.voucher_type} voucher posted`);
      setVoucherModal(false);
      loadTab();
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  const handleSubmitReconciliation = async (e) => {
    e.preventDefault();
    try {
      const res = await accountingService.submitBankReconciliation({
        bank_account_id: Number(reconForm.bank_account_id),
        statement_date: reconForm.statement_date,
        statement_balance: Number(reconForm.statement_balance),
        reconciled_journal_ids: reconForm.checkedIds,
      });
      toast.success(`Reconciliation saved (${res.status})`);
      setReconForm((prev) => ({ ...prev, checkedIds: [] }));
      loadTab();
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  return (
    <div className="space-y-5">
      <div className="erp-card p-4 flex flex-col xl:flex-row xl:items-center justify-between gap-3">
        <div className="flex flex-wrap gap-1.5">
          {[
            { id: 'coa', label: 'Chart of Accounts', icon: Calculator },
            { id: 'journals', label: 'Vouchers & Journals', icon: FileSpreadsheet },
            { id: 'ledgers', label: 'GL / Cash / Bank Book', icon: BookOpen },
            { id: 'arap', label: 'AR & AP', icon: Wallet },
            { id: 'reconciliation', label: 'Bank Reconciliation', icon: Landmark },
            { id: 'reports', label: 'Financial Statements', icon: Scale },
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

        {hasPermission('accounting', 'create') && (
          <div className="flex gap-2">
            <button type="button" onClick={() => setAcctModal(true)} className="rounded-xl border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-xs font-semibold cursor-pointer">+ Account</button>
            <button type="button" onClick={openVoucherModal} className="inline-flex items-center gap-1 erp-gradient-navy text-white rounded-xl px-4 py-1.5 text-xs font-semibold cursor-pointer">
              <Plus className="h-3.5 w-3.5" /> Post Voucher
            </button>
          </div>
        )}
      </div>

      {tab === 'coa' && (
        <div className="erp-card overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 dark:bg-slate-800/70 text-xs uppercase text-slate-500 border-b border-slate-200 dark:border-slate-800">
              <tr>
                <th className="px-4 py-3">Code</th>
                <th className="px-4 py-3">Account Name</th>
                <th className="px-4 py-3">Type</th>
                <th className="px-4 py-3">Normal</th>
                <th className="px-4 py-3 text-right">Current Balance</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {accounts.map((a) => (
                <tr key={a.id}>
                  <td className="px-4 py-2.5 font-mono text-xs font-bold">{a.code}</td>
                  <td className="px-4 py-2.5 font-semibold">{a.name}</td>
                  <td className="px-4 py-2.5 text-xs">{a.account_type}</td>
                  <td className="px-4 py-2.5 text-xs">{a.normal_balance}</td>
                  <td className="px-4 py-2.5 text-right font-bold">{symbol}{Number(a.current_balance).toFixed(2)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === 'journals' && (
        <div className="space-y-3">
          {journals.map((j) => (
            <div key={j.id} className="erp-card p-4 space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <span className="font-mono text-xs font-bold text-blue-700 dark:text-blue-400">{j.entry_number}</span>
                  <span className="mx-2 rounded-full bg-slate-100 dark:bg-slate-800 px-2 py-0.5 text-[11px] font-semibold">{j.voucher_type}</span>
                  <span className="text-xs text-slate-500">{j.entry_date} · {j.narration}</span>
                </div>
                <div className="flex items-center gap-3 text-xs">
                  <span className="font-bold">DR/CR: {symbol}{Number(j.total_debit).toFixed(2)}</span>
                  {j.status === 'POSTED' && hasPermission('accounting', 'approve') && (
                    <button
                      type="button"
                      onClick={async () => {
                        await accountingService.reverseJournal(j.id);
                        toast.success('Reversal journal posted');
                        loadTab();
                      }}
                      className="inline-flex items-center gap-1 text-amber-600 hover:underline cursor-pointer"
                    >
                      <RotateCcw className="h-3.5 w-3.5" /> Reverse
                    </button>
                  )}
                </div>
              </div>
              <div className="grid sm:grid-cols-2 gap-1.5 text-xs pt-1 border-t border-slate-100 dark:border-slate-800">
                {j.lines.map((ln) => (
                  <div key={ln.id} className="flex justify-between px-2 py-1 rounded bg-slate-50 dark:bg-slate-800/40">
                    <span>{ln.account_label}</span>
                    <span className="font-mono">
                      {Number(ln.debit_amount) > 0 ? `DR ${symbol}${Number(ln.debit_amount).toFixed(2)}` : `CR ${symbol}${Number(ln.credit_amount).toFixed(2)}`}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}

      {tab === 'ledgers' && (
        <div className="space-y-4">
          <div className="erp-card p-4 flex flex-wrap items-center gap-3">
            {['general', 'cash', 'bank'].map((m) => (
              <button key={m} type="button" onClick={() => setLedgerMode(m)} className={`rounded-xl px-3 py-1.5 text-xs font-semibold capitalize cursor-pointer ${ledgerMode === m ? 'erp-gradient-navy text-white' : 'bg-slate-100 dark:bg-slate-800'}`}>
                {m === 'general' ? 'General Ledger' : m === 'cash' ? 'Cash Book' : 'Bank Book'}
              </button>
            ))}
            {ledgerMode === 'general' && (
              <select value={selectedAccountId} onChange={(e) => setSelectedAccountId(e.target.value)} className="rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-1.5 text-xs">
                <option value="">All Accounts</option>
                {accounts.map((a) => <option key={a.id} value={a.id}>{a.code} - {a.name}</option>)}
              </select>
            )}
            <span className="ml-auto text-xs font-bold">Closing Balance: {symbol}{Number(ledgerData.closing_balance || 0).toFixed(2)}</span>
          </div>
          <div className="erp-card overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 dark:bg-slate-800/70 uppercase text-slate-500 border-b border-slate-200 dark:border-slate-800">
                <tr>
                  <th className="px-3 py-2.5">Date</th>
                  <th className="px-3 py-2.5">Entry #</th>
                  <th className="px-3 py-2.5">Account</th>
                  <th className="px-3 py-2.5">Narration</th>
                  <th className="px-3 py-2.5 text-right">Debit</th>
                  <th className="px-3 py-2.5 text-right">Credit</th>
                  <th className="px-3 py-2.5 text-right">Balance</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {(ledgerData.entries || []).map((e, i) => (
                  <tr key={i}>
                    <td className="px-3 py-2.5">{e.entry_date}</td>
                    <td className="px-3 py-2.5 font-mono font-bold">{e.entry_number}</td>
                    <td className="px-3 py-2.5">{e.account_code} - {e.account_name}</td>
                    <td className="px-3 py-2.5">{e.narration}</td>
                    <td className="px-3 py-2.5 text-right">{Number(e.debit) > 0 ? `${symbol}${Number(e.debit).toFixed(2)}` : '—'}</td>
                    <td className="px-3 py-2.5 text-right">{Number(e.credit) > 0 ? `${symbol}${Number(e.credit).toFixed(2)}` : '—'}</td>
                    <td className="px-3 py-2.5 text-right font-bold">{symbol}{Number(e.running_balance).toFixed(2)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {tab === 'arap' && (
        <div className="grid lg:grid-cols-2 gap-6">
          <div className="erp-card p-5 space-y-3">
            <div className="flex justify-between items-center">
              <h3 className="font-bold text-sm">Outstanding Receivables</h3>
              <span className="font-extrabold text-blue-700">{symbol}{Number(arAp.total_receivables || 0).toFixed(2)}</span>
            </div>
            {(arAp.receivables || []).map((r) => (
              <div key={r.id} className="flex justify-between text-xs border-b border-slate-100 dark:border-slate-800 pb-2">
                <span><strong>{r.number}</strong> · {r.party_name}</span>
                <span className="font-bold">{symbol}{Number(r.balance_due).toFixed(2)}</span>
              </div>
            ))}
          </div>
          <div className="erp-card p-5 space-y-3">
            <div className="flex justify-between items-center">
              <h3 className="font-bold text-sm">Outstanding Payables</h3>
              <span className="font-extrabold text-rose-600">{symbol}{Number(arAp.total_payables || 0).toFixed(2)}</span>
            </div>
            {(arAp.payables || []).map((p) => (
              <div key={p.id} className="flex justify-between text-xs border-b border-slate-100 dark:border-slate-800 pb-2">
                <span><strong>{p.number}</strong> · {p.party_name}</span>
                <span className="font-bold">{symbol}{Number(p.balance_due).toFixed(2)}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {tab === 'reconciliation' && (
        <div className="grid lg:grid-cols-12 gap-6">
          <form onSubmit={handleSubmitReconciliation} className="lg:col-span-5 erp-card p-5 space-y-3 h-fit">
            <h3 className="font-bold text-sm">Reconcile Bank Statement</h3>
            <select value={reconForm.bank_account_id} onChange={(e) => setReconForm({ ...reconForm, bank_account_id: e.target.value })} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm">
              {accounts.filter((a) => a.sub_type === 'BANK' || a.sub_type === 'CASH').map((a) => <option key={a.id} value={a.id}>{a.code} - {a.name}</option>)}
            </select>
            <input type="date" value={reconForm.statement_date} onChange={(e) => setReconForm({ ...reconForm, statement_date: e.target.value })} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            <input type="number" step="0.01" placeholder="Statement Closing Balance" value={reconForm.statement_balance} onChange={(e) => setReconForm({ ...reconForm, statement_balance: e.target.value })} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            <button type="submit" className="w-full erp-gradient-navy text-white py-2 rounded-xl text-sm font-semibold cursor-pointer">Save Reconciliation</button>
          </form>
          <div className="lg:col-span-7 erp-card p-5 space-y-3">
            <h3 className="font-bold text-sm">Unreconciled Entries ({reconData.unreconciled_entries.length})</h3>
            {reconData.unreconciled_entries.map((u) => (
              <label key={u.id} className="flex items-center justify-between text-xs border-b border-slate-100 dark:border-slate-800 pb-2 cursor-pointer">
                <span className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={reconForm.checkedIds.includes(u.id)}
                    onChange={(e) => {
                      const next = e.target.checked
                        ? [...reconForm.checkedIds, u.id]
                        : reconForm.checkedIds.filter((id) => id !== u.id);
                      setReconForm({ ...reconForm, checkedIds: next });
                    }}
                  />
                  <strong>{u.entry_number}</strong> ({u.entry_date}) · {u.narration}
                </span>
                <span className="font-bold">{symbol}{Number(u.amount).toFixed(2)}</span>
              </label>
            ))}
          </div>
        </div>
      )}

      {tab === 'reports' && (
        <div className="space-y-4">
          <div className="erp-card p-4 flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap gap-1.5">
              {[
                { id: 'trial_balance', label: 'Trial Balance' },
                { id: 'profit_loss', label: 'Profit & Loss' },
                { id: 'balance_sheet', label: 'Balance Sheet' },
                { id: 'cash_flow', label: 'Cash Flow' },
              ].map((r) => (
                <button key={r.id} type="button" onClick={() => setReportType(r.id)} className={`rounded-xl px-3 py-1.5 text-xs font-semibold cursor-pointer ${reportType === r.id ? 'erp-gradient-navy text-white' : 'bg-slate-100 dark:bg-slate-800'}`}>
                  {r.label}
                </button>
              ))}
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <input type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} className="rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-2.5 py-1 text-xs" />
              <input type="date" value={endDate} onChange={(e) => setEndDate(e.target.value)} className="rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-2.5 py-1 text-xs" />
              {reportType === 'trial_balance' && hasPermission('accounting', 'export') && (
                <button type="button" onClick={() => accountingService.exportTrialBalanceExcel(endDate)} className="inline-flex items-center gap-1 rounded-xl border border-slate-300 dark:border-slate-700 px-3 py-1 text-xs font-semibold cursor-pointer">
                  <Download className="h-3.5 w-3.5" /> Excel
                </button>
              )}
            </div>
          </div>

          {reportData && reportType === 'trial_balance' && (
            <div className="erp-card p-5 space-y-3">
              <div className="flex justify-between items-center">
                <h3 className="font-bold">Trial Balance as of {reportData.as_of_date}</h3>
                <span className={`inline-flex items-center gap-1 rounded-full px-3 py-0.5 text-xs font-semibold ${reportData.is_balanced ? 'bg-emerald-50 text-emerald-700' : 'bg-rose-50 text-rose-700'}`}>
                  <CheckCircle2 className="h-3.5 w-3.5" /> {reportData.is_balanced ? 'Balanced' : 'Unbalanced'}
                </span>
              </div>
              <table className="w-full text-left text-sm">
                <thead className="border-b border-slate-200 dark:border-slate-800 text-xs uppercase text-slate-500">
                  <tr><th className="py-2">Code</th><th className="py-2">Account</th><th className="py-2 text-right">Debit</th><th className="py-2 text-right">Credit</th></tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {(reportData.rows || []).map((r) => (
                    <tr key={r.account_id}>
                      <td className="py-2 font-mono text-xs">{r.code}</td>
                      <td className="py-2">{r.name}</td>
                      <td className="py-2 text-right">{Number(r.debit) > 0 ? `${symbol}${Number(r.debit).toFixed(2)}` : '—'}</td>
                      <td className="py-2 text-right">{Number(r.credit) > 0 ? `${symbol}${Number(r.credit).toFixed(2)}` : '—'}</td>
                    </tr>
                  ))}
                  <tr className="font-extrabold border-t-2 border-slate-300 dark:border-slate-700">
                    <td colSpan={2} className="py-2.5">TOTAL</td>
                    <td className="py-2.5 text-right">{symbol}{Number(reportData.total_debit).toFixed(2)}</td>
                    <td className="py-2.5 text-right">{symbol}{Number(reportData.total_credit).toFixed(2)}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          )}

          {reportData && reportType === 'profit_loss' && (
            <div className="erp-card p-6 grid md:grid-cols-2 gap-6">
              <div>
                <h4 className="font-bold text-sm text-emerald-700 mb-2">Income ({symbol}{Number(reportData.total_income).toFixed(2)})</h4>
                {(reportData.income_items || []).map((i) => (
                  <div key={i.code} className="flex justify-between text-sm py-1 border-b border-slate-100 dark:border-slate-800">
                    <span>{i.code} - {i.name}</span><span>{symbol}{Number(i.amount).toFixed(2)}</span>
                  </div>
                ))}
              </div>
              <div>
                <h4 className="font-bold text-sm text-amber-700 mb-2">Expenses ({symbol}{Number(reportData.total_expenses).toFixed(2)})</h4>
                {(reportData.expense_items || []).map((e) => (
                  <div key={e.code} className="flex justify-between text-sm py-1 border-b border-slate-100 dark:border-slate-800">
                    <span>{e.code} - {e.name}</span><span>{symbol}{Number(e.amount).toFixed(2)}</span>
                  </div>
                ))}
                <div className="mt-4 pt-3 border-t-2 border-slate-200 dark:border-slate-700 flex justify-between font-extrabold text-base">
                  <span>Net Profit</span>
                  <span className="text-blue-700 dark:text-blue-400">{symbol}{Number(reportData.net_profit).toFixed(2)}</span>
                </div>
              </div>
            </div>
          )}

          {reportData && reportType === 'balance_sheet' && (
            <div className="erp-card p-6 space-y-4">
              <div className="flex justify-between items-center">
                <h3 className="font-bold">Balance Sheet as of {reportData.as_of_date}</h3>
                <span className={`rounded-full px-3 py-0.5 text-xs font-semibold ${reportData.is_balanced ? 'bg-emerald-50 text-emerald-700' : 'bg-rose-50 text-rose-700'}`}>
                  {reportData.is_balanced ? 'Assets = Liabilities + Equity' : 'Out of Balance'}
                </span>
              </div>
              <div className="grid md:grid-cols-2 gap-6 text-sm">
                <div>
                  <h4 className="font-bold mb-2">Assets ({symbol}{Number(reportData.total_assets).toFixed(2)})</h4>
                  {(reportData.assets || []).map((a) => <div key={a.code} className="flex justify-between py-1"><span>{a.name}</span><span>{symbol}{Number(a.amount).toFixed(2)}</span></div>)}
                </div>
                <div>
                  <h4 className="font-bold mb-2">Liabilities & Equity ({symbol}{Number(reportData.total_liabilities_and_equity).toFixed(2)})</h4>
                  {(reportData.liabilities || []).map((l) => <div key={l.code} className="flex justify-between py-1"><span>{l.name}</span><span>{symbol}{Number(l.amount).toFixed(2)}</span></div>)}
                  {(reportData.equity || []).map((eq) => <div key={eq.code} className="flex justify-between py-1 font-medium"><span>{eq.name}</span><span>{symbol}{Number(eq.amount).toFixed(2)}</span></div>)}
                </div>
              </div>
            </div>
          )}

          {reportData && reportType === 'cash_flow' && (
            <div className="erp-card p-6 space-y-2 max-w-xl text-sm">
              <h3 className="font-bold text-base mb-3">Cash Flow Statement ({reportData.start_date} to {reportData.end_date})</h3>
              <div className="flex justify-between py-1"><span>Opening Cash & Bank</span><strong>{symbol}{Number(reportData.opening_cash).toFixed(2)}</strong></div>
              <div className="flex justify-between py-1"><span>Operating Cash Inflows</span><span className="text-emerald-600">+{symbol}{Number(reportData.operating_inflows).toFixed(2)}</span></div>
              <div className="flex justify-between py-1"><span>Operating Cash Outflows</span><span className="text-rose-600">-{symbol}{Number(reportData.operating_outflows).toFixed(2)}</span></div>
              <div className="flex justify-between py-1"><span>Investing / Financing Cash</span><span>{symbol}{Number(reportData.investing_and_financing_cash).toFixed(2)}</span></div>
              <div className="flex justify-between py-2 border-t-2 border-slate-200 dark:border-slate-700 font-extrabold text-base">
                <span>Closing Cash & Bank</span><span className="text-blue-700">{symbol}{Number(reportData.closing_cash).toFixed(2)}</span>
              </div>
            </div>
          )}
        </div>
      )}

      <Modal open={acctModal} onClose={() => setAcctModal(false)} title="Add Ledger Account" size="md">
        <form onSubmit={handleCreateAccount} className="space-y-3">
          <input required placeholder="Account Code (e.g. 5230)" value={acctForm.code} onChange={(e) => setAcctForm({ ...acctForm, code: e.target.value })} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          <input required placeholder="Account Name" value={acctForm.name} onChange={(e) => setAcctForm({ ...acctForm, name: e.target.value })} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          <select value={acctForm.account_type} onChange={(e) => setAcctForm({ ...acctForm, account_type: e.target.value })} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm">
            <option value="ASSET">ASSET</option>
            <option value="LIABILITY">LIABILITY</option>
            <option value="EQUITY">EQUITY</option>
            <option value="INCOME">INCOME</option>
            <option value="EXPENSE">EXPENSE</option>
          </select>
          <input type="number" step="0.01" placeholder="Opening Balance" value={acctForm.opening_balance} onChange={(e) => setAcctForm({ ...acctForm, opening_balance: e.target.value })} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setAcctModal(false)} className="rounded-xl border border-slate-300 px-4 py-2 text-sm cursor-pointer">Cancel</button>
            <button type="submit" className="erp-gradient-navy text-white rounded-xl px-5 py-2 text-sm font-semibold cursor-pointer">Create Account</button>
          </div>
        </form>
      </Modal>

      <Modal open={voucherModal} onClose={() => setVoucherModal(false)} title="Post Double-Entry Voucher" size="xl">
        <form onSubmit={handleCreateVoucher} className="space-y-4">
          <div className="grid sm:grid-cols-3 gap-3">
            <select value={voucherForm.voucher_type} onChange={(e) => setVoucherForm({ ...voucherForm, voucher_type: e.target.value })} className="rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm">
              <option value="JOURNAL">Journal Voucher</option>
              <option value="PAYMENT">Payment Voucher</option>
              <option value="RECEIPT">Receipt Voucher</option>
              <option value="CONTRA">Contra Voucher</option>
              <option value="CREDIT_NOTE">Credit Note</option>
              <option value="DEBIT_NOTE">Debit Note</option>
            </select>
            <input type="date" value={voucherForm.entry_date} onChange={(e) => setVoucherForm({ ...voucherForm, entry_date: e.target.value })} className="rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            <input required placeholder="Narration *" value={voucherForm.narration} onChange={(e) => setVoucherForm({ ...voucherForm, narration: e.target.value })} className="rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>

          <div className="space-y-2">
            {voucherForm.lines.map((ln, idx) => (
              <div key={idx} className="grid grid-cols-12 gap-2 items-center">
                <select
                  value={ln.account_id}
                  onChange={(e) => {
                    const next = [...voucherForm.lines];
                    next[idx].account_id = e.target.value;
                    setVoucherForm({ ...voucherForm, lines: next });
                  }}
                  className="col-span-5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-2.5 py-1.5 text-xs"
                >
                  {accounts.map((a) => <option key={a.id} value={a.id}>{a.code} - {a.name}</option>)}
                </select>
                <input
                  type="number"
                  min="0"
                  step="0.01"
                  placeholder="Debit"
                  value={ln.debit_amount}
                  onChange={(e) => {
                    const next = [...voucherForm.lines];
                    next[idx].debit_amount = e.target.value;
                    setVoucherForm({ ...voucherForm, lines: next });
                  }}
                  className="col-span-3 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-2.5 py-1.5 text-xs"
                />
                <input
                  type="number"
                  min="0"
                  step="0.01"
                  placeholder="Credit"
                  value={ln.credit_amount}
                  onChange={(e) => {
                    const next = [...voucherForm.lines];
                    next[idx].credit_amount = e.target.value;
                    setVoucherForm({ ...voucherForm, lines: next });
                  }}
                  className="col-span-3 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-2.5 py-1.5 text-xs"
                />
                <button
                  type="button"
                  disabled={voucherForm.lines.length <= 2}
                  onClick={() => setVoucherForm({ ...voucherForm, lines: voucherForm.lines.filter((_, i) => i !== idx) })}
                  className="col-span-1 text-slate-400 hover:text-rose-600 disabled:opacity-30 cursor-pointer"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </div>
            ))}
            <button
              type="button"
              onClick={() => setVoucherForm({ ...voucherForm, lines: [...voucherForm.lines, { account_id: accounts[0]?.id ? String(accounts[0].id) : '', debit_amount: '0', credit_amount: '0', description: '' }] })}
              className="text-xs font-semibold text-blue-600 hover:underline cursor-pointer"
            >
              + Add Line
            </button>
          </div>

          <div className="flex items-center justify-between rounded-xl bg-slate-100 dark:bg-slate-800 px-4 py-2.5 text-xs">
            <span>Debit: <strong>{symbol}{totalDr.toFixed(2)}</strong> · Credit: <strong>{symbol}{totalCr.toFixed(2)}</strong></span>
            <span className={`font-bold ${isVoucherBalanced ? 'text-emerald-600' : 'text-rose-600'}`}>
              {isVoucherBalanced ? 'Balanced Entry' : 'Debits must equal Credits (> 0)'}
            </span>
          </div>

          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setVoucherModal(false)} className="rounded-xl border border-slate-300 px-4 py-2 text-sm cursor-pointer">Cancel</button>
            <button type="submit" disabled={!isVoucherBalanced} className="erp-gradient-navy text-white rounded-xl px-5 py-2 text-sm font-semibold disabled:opacity-50 cursor-pointer">Post Voucher</button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
