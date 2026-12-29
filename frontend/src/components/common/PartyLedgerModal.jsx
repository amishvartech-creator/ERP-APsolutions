import Modal from './Modal';

export default function PartyLedgerModal({ open, onClose, title, ledgerData, currencySymbol = '₹' }) {
  const entries = ledgerData?.entries || [];
  const closing = Number(ledgerData?.closing_balance || 0);

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={title}
      subtitle={`Closing Balance: ${currencySymbol}${closing.toLocaleString('en-IN', { minimumFractionDigits: 2 })}`}
      size="xl"
    >
      <div className="overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="bg-slate-50 dark:bg-slate-800 border-b border-slate-200 dark:border-slate-700 text-slate-500 uppercase">
            <tr>
              <th className="px-3 py-2.5">Date</th>
              <th className="px-3 py-2.5">Voucher Type</th>
              <th className="px-3 py-2.5">Reference</th>
              <th className="px-3 py-2.5">Description</th>
              <th className="px-3 py-2.5 text-right">Debit</th>
              <th className="px-3 py-2.5 text-right">Credit</th>
              <th className="px-3 py-2.5 text-right">Running Balance</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
            {entries.map((row, idx) => (
              <tr key={idx}>
                <td className="px-3 py-2.5 text-slate-500">{row.entry_date || '—'}</td>
                <td className="px-3 py-2.5 font-semibold">{row.voucher_type}</td>
                <td className="px-3 py-2.5">{row.reference}</td>
                <td className="px-3 py-2.5 text-slate-600 dark:text-slate-300">{row.description}</td>
                <td className="px-3 py-2.5 text-right">
                  {Number(row.debit) > 0 ? `${currencySymbol}${Number(row.debit).toFixed(2)}` : '—'}
                </td>
                <td className="px-3 py-2.5 text-right">
                  {Number(row.credit) > 0 ? `${currencySymbol}${Number(row.credit).toFixed(2)}` : '—'}
                </td>
                <td className="px-3 py-2.5 text-right font-bold">
                  {currencySymbol}
                  {Number(row.running_balance).toFixed(2)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Modal>
  );
}
