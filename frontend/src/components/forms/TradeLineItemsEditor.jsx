import { Plus, Trash2 } from 'lucide-react';

export default function TradeLineItemsEditor({
  items,
  setItems,
  products,
  priceMode = 'selling',
  currencySymbol = '₹',
}) {
  const handleProductChange = (idx, prodId) => {
    const prod = products.find((p) => p.id === Number(prodId));
    const next = [...items];
    next[idx] = {
      ...next[idx],
      product_id: prodId,
      unit_price: prod
        ? String(priceMode === 'purchase' ? prod.purchase_price : prod.selling_price)
        : next[idx].unit_price,
      gst_rate: prod ? String(prod.gst_rate) : next[idx].gst_rate,
    };
    setItems(next);
  };

  const updateField = (idx, field, val) => {
    const next = [...items];
    next[idx] = { ...next[idx], [field]: val };
    setItems(next);
  };

  const addLine = () => {
    const first = products[0];
    setItems([
      ...items,
      {
        product_id: first ? String(first.id) : '',
        quantity: '1',
        unit_price: first
          ? String(priceMode === 'purchase' ? first.purchase_price : first.selling_price)
          : '0',
        discount_percent: '0',
        gst_rate: first ? String(first.gst_rate) : '18',
      },
    ]);
  };

  const removeLine = (idx) => {
    if (items.length <= 1) return;
    setItems(items.filter((_, i) => i !== idx));
  };

  const summary = items.reduce(
    (acc, ln) => {
      const qty = Number(ln.quantity || 0);
      const rate = Number(ln.unit_price || 0);
      const discPct = Number(ln.discount_percent || 0);
      const gstPct = Number(ln.gst_rate || 0);
      const gross = qty * rate;
      const disc = (gross * discPct) / 100;
      const taxable = gross - disc;
      const tax = (taxable * gstPct) / 100;
      return {
        taxable: acc.taxable + taxable,
        tax: acc.tax + tax,
        total: acc.total + taxable + tax,
      };
    },
    { taxable: 0, tax: 0, total: 0 }
  );

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between">
        <span className="text-xs font-bold uppercase tracking-wider text-slate-500">
          Line Items
        </span>
        <button
          type="button"
          onClick={addLine}
          className="inline-flex items-center gap-1 text-xs font-semibold text-blue-700 dark:text-blue-400 hover:underline cursor-pointer"
        >
          <Plus className="h-3.5 w-3.5" /> Add Item
        </button>
      </div>

      <div className="space-y-2">
        {items.map((ln, idx) => (
          <div
            key={idx}
            className="grid grid-cols-12 gap-2 items-center rounded-xl border border-slate-200 dark:border-slate-700 p-2.5 bg-slate-50/70 dark:bg-slate-800/40"
          >
            <select
              value={ln.product_id}
              onChange={(e) => handleProductChange(idx, e.target.value)}
              className="col-span-12 sm:col-span-4 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-2.5 py-1.5 text-xs"
            >
              {products.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name} ({p.sku})
                </option>
              ))}
            </select>
            <input
              type="number"
              min="0.0001"
              step="0.01"
              placeholder="Qty"
              value={ln.quantity}
              onChange={(e) => updateField(idx, 'quantity', e.target.value)}
              className="col-span-4 sm:col-span-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-2.5 py-1.5 text-xs"
            />
            <input
              type="number"
              min="0"
              step="0.01"
              placeholder="Rate"
              value={ln.unit_price}
              onChange={(e) => updateField(idx, 'unit_price', e.target.value)}
              className="col-span-4 sm:col-span-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-2.5 py-1.5 text-xs"
            />
            <input
              type="number"
              min="0"
              max="100"
              step="0.01"
              placeholder="Disc %"
              value={ln.discount_percent}
              onChange={(e) => updateField(idx, 'discount_percent', e.target.value)}
              className="col-span-2 sm:col-span-1 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-2 py-1.5 text-xs"
            />
            <input
              type="number"
              min="0"
              max="100"
              step="0.01"
              placeholder="GST %"
              value={ln.gst_rate}
              onChange={(e) => updateField(idx, 'gst_rate', e.target.value)}
              className="col-span-2 sm:col-span-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-2 py-1.5 text-xs"
            />
            <button
              type="button"
              onClick={() => removeLine(idx)}
              disabled={items.length <= 1}
              className="col-span-12 sm:col-span-1 flex justify-center text-slate-400 hover:text-rose-600 disabled:opacity-30 cursor-pointer"
            >
              <Trash2 className="h-4 w-4" />
            </button>
          </div>
        ))}
      </div>

      <div className="flex flex-wrap justify-end gap-6 rounded-xl bg-blue-50/70 dark:bg-blue-950/30 px-4 py-2.5 text-xs">
        <span>Taxable: <strong>{currencySymbol}{summary.taxable.toFixed(2)}</strong></span>
        <span>GST: <strong>{currencySymbol}{summary.tax.toFixed(2)}</strong></span>
        <span className="text-sm font-extrabold text-blue-700 dark:text-blue-300">
          Est. Total: {currencySymbol}{summary.total.toFixed(2)}
        </span>
      </div>
    </div>
  );
}
