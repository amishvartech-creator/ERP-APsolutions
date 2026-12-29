import { useCallback, useEffect, useState } from 'react';
import dayjs from 'dayjs';
import toast from 'react-hot-toast';
import {
  CheckCircle2,
  CreditCard,
  FileDown,
  FileText,
  Mail,
  Plus,
  RotateCcw,
  ShoppingCart,
  Truck,
} from 'lucide-react';

import { salesService } from '@/services/tradeService';
import { customerService, productService } from '@/services/masterService';
import { inventoryService } from '@/services/inventoryService';
import { extractErrorMessage } from '@/services/apiClient';
import { useAuthStore } from '@/store/authStore';
import Modal from '@/components/common/Modal';
import TradeLineItemsEditor from '@/components/forms/TradeLineItemsEditor';

export default function SalesPage() {
  const { activeCompany, hasPermission } = useAuthStore();
  const symbol = activeCompany?.currency_symbol || '₹';

  const [tab, setTab] = useState('invoices');
  const [invoices, setInvoices] = useState([]);
  const [quotations, setQuotations] = useState([]);
  const [orders, setOrders] = useState([]);
  const [challans, setChallans] = useState([]);
  const [payments, setPayments] = useState([]);
  const [returns, setReturns] = useState([]);

  const [customers, setCustomers] = useState([]);
  const [products, setProducts] = useState([]);
  const [warehouses, setWarehouses] = useState([]);

  const [docModal, setDocModal] = useState(null); // 'INVOICE' | 'QUO' | 'SO' | 'RETURN' | null
  const [customerId, setCustomerId] = useState('');
  const [warehouseId, setWarehouseId] = useState('');
  const [docDate, setDocDate] = useState(dayjs().format('YYYY-MM-DD'));
  const [notes, setNotes] = useState('');
  const [lineItems, setLineItems] = useState([]);

  const [recModal, setRecModal] = useState(null);
  const [recAmount, setRecAmount] = useState('');
  const [recMethod, setRecMethod] = useState('BANK_TRANSFER');

  const loadData = useCallback(async () => {
    try {
      const [custRes, prodRes, whRes] = await Promise.all([
        customerService.list({ page_size: 100 }),
        productService.list({ page_size: 100 }),
        inventoryService.listWarehouses(),
      ]);
      setCustomers(custRes.items || []);
      setProducts(prodRes.items || []);
      setWarehouses(whRes || []);

      if (tab === 'invoices') setInvoices(await salesService.listInvoices());
      if (tab === 'quotations') setQuotations(await salesService.listQuotations());
      if (tab === 'orders') setOrders(await salesService.listOrders());
      if (tab === 'challans') setChallans(await salesService.listChallans());
      if (tab === 'payments') setPayments(await salesService.listPayments());
      if (tab === 'returns') setReturns(await salesService.listReturns());
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  }, [tab, activeCompany?.id]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const openCreateDoc = (type) => {
    const firstProd = products[0];
    setCustomerId(customers[0]?.id ? String(customers[0].id) : '');
    setWarehouseId(warehouses[0]?.id ? String(warehouses[0].id) : '');
    setDocDate(dayjs().format('YYYY-MM-DD'));
    setNotes('');
    setLineItems([
      {
        product_id: firstProd ? String(firstProd.id) : '',
        quantity: '1',
        unit_price: firstProd ? String(firstProd.selling_price) : '0',
        discount_percent: '0',
        gst_rate: firstProd ? String(firstProd.gst_rate) : '18',
      },
    ]);
    setDocModal(type);
  };

  const handleSubmitDoc = async (e) => {
    e.preventDefault();
    const mappedItems = lineItems.map((ln) => ({
      product_id: Number(ln.product_id),
      quantity: Number(ln.quantity),
      unit_price: Number(ln.unit_price),
      discount_percent: Number(ln.discount_percent || 0),
      gst_rate: Number(ln.gst_rate || 18),
    }));
    try {
      if (docModal === 'QUO') {
        await salesService.createQuotation({ quotation_date: docDate, customer_id: Number(customerId), notes, items: mappedItems });
        toast.success('Sales Quotation created');
      } else if (docModal === 'SO') {
        await salesService.createOrder({
          order_date: docDate,
          customer_id: Number(customerId),
          warehouse_id: Number(warehouseId),
          notes,
          items: mappedItems,
        });
        toast.success('Sales Order created');
      } else if (docModal === 'INVOICE') {
        await salesService.createInvoice({
          invoice_date: docDate,
          customer_id: Number(customerId),
          warehouse_id: Number(warehouseId),
          deduct_stock: true,
          notes,
          items: mappedItems,
        });
        toast.success('Sales Invoice posted & stock deducted!');
      } else if (docModal === 'RETURN') {
        await salesService.createReturn({
          return_date: docDate,
          customer_id: Number(customerId),
          warehouse_id: Number(warehouseId),
          reason: notes || 'Sales return',
          items: mappedItems,
        });
        toast.success('Sales Return posted & Credit Note issued');
      }
      setDocModal(null);
      loadData();
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  const handleDispatchChallan = async (so) => {
    const remaining = (so.items || [])
      .filter((it) => Number(it.quantity) > Number(it.delivered_quantity))
      .map((it) => ({
        sales_item_id: it.id,
        quantity: Number(it.quantity) - Number(it.delivered_quantity),
      }));
    if (remaining.length === 0) return;
    try {
      await salesService.createChallan({
        challan_date: dayjs().format('YYYY-MM-DD'),
        sales_order_id: so.id,
        items: remaining,
      });
      toast.success(`Delivery Challan dispatched for ${so.so_number}`);
      loadData();
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  const handleReceivePayment = async (e) => {
    e.preventDefault();
    if (!recModal) return;
    try {
      await salesService.createPayment({
        payment_date: dayjs().format('YYYY-MM-DD'),
        customer_id: recModal.customer_id,
        invoice_id: recModal.id,
        amount: Number(recAmount),
        payment_method: recMethod,
      });
      toast.success('Customer receipt recorded');
      setRecModal(null);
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
            { id: 'invoices', label: 'Sales Invoices', icon: FileText },
            { id: 'quotations', label: 'Quotations', icon: FileText },
            { id: 'orders', label: 'Sales Orders', icon: ShoppingCart },
            { id: 'challans', label: 'Delivery Challans', icon: Truck },
            { id: 'payments', label: 'Customer Receipts', icon: CreditCard },
            { id: 'returns', label: 'Sales Returns', icon: RotateCcw },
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

        {hasPermission('sales', 'create') && (
          <div className="flex flex-wrap gap-2">
            <button type="button" onClick={() => openCreateDoc('QUO')} className="rounded-xl border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-xs font-semibold cursor-pointer">+ Quote</button>
            <button type="button" onClick={() => openCreateDoc('SO')} className="rounded-xl border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-xs font-semibold cursor-pointer">+ Sales Order</button>
            <button type="button" onClick={() => openCreateDoc('INVOICE')} className="inline-flex items-center gap-1 erp-gradient-navy text-white rounded-xl px-3.5 py-1.5 text-xs font-semibold cursor-pointer">
              <Plus className="h-3.5 w-3.5" /> New Invoice
            </button>
            <button type="button" onClick={() => openCreateDoc('RETURN')} className="rounded-xl bg-amber-600 text-white px-3 py-1.5 text-xs font-semibold cursor-pointer">+ Return</button>
          </div>
        )}
      </div>

      {tab === 'invoices' && (
        <div className="erp-card overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 dark:bg-slate-800/70 text-xs uppercase text-slate-500 border-b border-slate-200 dark:border-slate-800">
              <tr>
                <th className="px-4 py-3">Invoice #</th>
                <th className="px-4 py-3">Date</th>
                <th className="px-4 py-3">Customer</th>
                <th className="px-4 py-3">GST Type</th>
                <th className="px-4 py-3">Grand Total</th>
                <th className="px-4 py-3">Balance Due</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {invoices.map((inv) => (
                <tr key={inv.id}>
                  <td className="px-4 py-3 font-mono text-xs font-bold">{inv.invoice_number}</td>
                  <td className="px-4 py-3">{inv.invoice_date}</td>
                  <td className="px-4 py-3 font-semibold">{inv.customer_name}</td>
                  <td className="px-4 py-3 text-xs">{inv.supply_type}</td>
                  <td className="px-4 py-3 font-bold">{symbol}{Number(inv.grand_total).toFixed(2)}</td>
                  <td className="px-4 py-3 font-bold text-blue-700 dark:text-blue-400">{symbol}{Number(inv.balance_due).toFixed(2)}</td>
                  <td className="px-4 py-3"><span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-semibold">{inv.payment_status}</span></td>
                  <td className="px-4 py-3 flex flex-wrap gap-1.5">
                    {hasPermission('sales', 'print') && (
                      <button
                        type="button"
                        onClick={() => salesService.openInvoicePdf(inv.id, inv.invoice_number)}
                        title="Download PDF"
                        className="inline-flex items-center gap-1 rounded-lg border border-slate-200 dark:border-slate-700 px-2 py-1 text-xs font-semibold cursor-pointer"
                      >
                        <FileDown className="h-3.5 w-3.5" /> PDF
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={async () => {
                        try {
                          const res = await salesService.emailInvoice(inv.id);
                          toast.success(res.message);
                        } catch (err) {
                          toast.error(extractErrorMessage(err));
                        }
                      }}
                      title="Email Invoice"
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-200 dark:border-slate-700 px-2 py-1 text-xs font-semibold cursor-pointer"
                    >
                      <Mail className="h-3.5 w-3.5" /> Email
                    </button>
                    {Number(inv.balance_due) > 0 && (
                      <button
                        type="button"
                        onClick={() => {
                          setRecModal(inv);
                          setRecAmount(String(inv.balance_due));
                        }}
                        className="rounded-lg bg-emerald-600 text-white px-2.5 py-1 text-xs font-semibold cursor-pointer"
                      >
                        Receive
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === 'quotations' && (
        <div className="erp-card overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 dark:bg-slate-800/70 text-xs uppercase text-slate-500 border-b border-slate-200 dark:border-slate-800">
              <tr>
                <th className="px-4 py-3">Quotation #</th>
                <th className="px-4 py-3">Date</th>
                <th className="px-4 py-3">Customer</th>
                <th className="px-4 py-3">Total</th>
                <th className="px-4 py-3">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {quotations.map((q) => (
                <tr key={q.id}>
                  <td className="px-4 py-3 font-mono text-xs font-bold">{q.quotation_number}</td>
                  <td className="px-4 py-3">{q.quotation_date}</td>
                  <td className="px-4 py-3">{q.customer_name}</td>
                  <td className="px-4 py-3 font-bold">{symbol}{Number(q.total_amount).toFixed(2)}</td>
                  <td className="px-4 py-3"><span className="rounded-full bg-blue-50 text-blue-700 px-2.5 py-0.5 text-xs font-semibold">{q.status}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === 'orders' && (
        <div className="erp-card overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 dark:bg-slate-800/70 text-xs uppercase text-slate-500 border-b border-slate-200 dark:border-slate-800">
              <tr>
                <th className="px-4 py-3">SO #</th>
                <th className="px-4 py-3">Date</th>
                <th className="px-4 py-3">Customer</th>
                <th className="px-4 py-3">Total</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {orders.map((so) => (
                <tr key={so.id}>
                  <td className="px-4 py-3 font-mono text-xs font-bold">{so.so_number}</td>
                  <td className="px-4 py-3">{so.order_date}</td>
                  <td className="px-4 py-3 font-semibold">{so.customer_name}</td>
                  <td className="px-4 py-3 font-bold">{symbol}{Number(so.total_amount).toFixed(2)}</td>
                  <td className="px-4 py-3"><span className="rounded-full bg-blue-50 text-blue-700 px-2.5 py-0.5 text-xs font-semibold">{so.status}</span></td>
                  <td className="px-4 py-3 flex gap-2">
                    {so.status === 'DRAFT' && (
                      <button
                        type="button"
                        onClick={async () => {
                          await salesService.confirmOrder(so.id);
                          toast.success('Sales Order confirmed');
                          loadData();
                        }}
                        className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 text-white px-2.5 py-1 text-xs font-semibold cursor-pointer"
                      >
                        <CheckCircle2 className="h-3.5 w-3.5" /> Confirm
                      </button>
                    )}
                    {(so.status === 'CONFIRMED' || so.status === 'PARTIALLY_DELIVERED') && (
                      <button
                        type="button"
                        onClick={() => handleDispatchChallan(so)}
                        className="inline-flex items-center gap-1 rounded-lg bg-blue-600 text-white px-2.5 py-1 text-xs font-semibold cursor-pointer"
                      >
                        <Truck className="h-3.5 w-3.5" /> Dispatch Challan
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === 'challans' && (
        <div className="erp-card overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 dark:bg-slate-800/70 text-xs uppercase text-slate-500 border-b border-slate-200 dark:border-slate-800">
              <tr>
                <th className="px-4 py-3">Challan #</th>
                <th className="px-4 py-3">Date</th>
                <th className="px-4 py-3">SO #</th>
                <th className="px-4 py-3">Customer</th>
                <th className="px-4 py-3">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {challans.map((c) => (
                <tr key={c.id}>
                  <td className="px-4 py-3 font-mono text-xs font-bold">{c.challan_number}</td>
                  <td className="px-4 py-3">{c.challan_date}</td>
                  <td className="px-4 py-3 font-mono text-xs">{c.so_number}</td>
                  <td className="px-4 py-3">{c.customer_name}</td>
                  <td className="px-4 py-3"><span className="rounded-full bg-emerald-50 text-emerald-700 px-2.5 py-0.5 text-xs font-semibold">{c.status}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === 'payments' && (
        <div className="erp-card overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 dark:bg-slate-800/70 text-xs uppercase text-slate-500 border-b border-slate-200 dark:border-slate-800">
              <tr>
                <th className="px-4 py-3">Receipt #</th>
                <th className="px-4 py-3">Date</th>
                <th className="px-4 py-3">Customer</th>
                <th className="px-4 py-3">Method</th>
                <th className="px-4 py-3">Amount</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {payments.map((p) => (
                <tr key={p.id}>
                  <td className="px-4 py-3 font-mono text-xs font-bold">{p.payment_number}</td>
                  <td className="px-4 py-3">{p.payment_date}</td>
                  <td className="px-4 py-3">{p.customer_name}</td>
                  <td className="px-4 py-3">{p.payment_method}</td>
                  <td className="px-4 py-3 font-bold text-emerald-600">{symbol}{Number(p.amount).toFixed(2)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === 'returns' && (
        <div className="erp-card overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 dark:bg-slate-800/70 text-xs uppercase text-slate-500 border-b border-slate-200 dark:border-slate-800">
              <tr>
                <th className="px-4 py-3">Return #</th>
                <th className="px-4 py-3">Date</th>
                <th className="px-4 py-3">Customer</th>
                <th className="px-4 py-3">Total</th>
                <th className="px-4 py-3">Reason</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {returns.map((r) => (
                <tr key={r.id}>
                  <td className="px-4 py-3 font-mono text-xs font-bold">{r.return_number}</td>
                  <td className="px-4 py-3">{r.return_date}</td>
                  <td className="px-4 py-3">{r.customer_name}</td>
                  <td className="px-4 py-3 font-bold">{symbol}{Number(r.total_amount).toFixed(2)}</td>
                  <td className="px-4 py-3">{r.reason || '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <Modal
        open={Boolean(docModal)}
        onClose={() => setDocModal(null)}
        title={`Create ${docModal === 'INVOICE' ? 'GST Sales Invoice' : docModal === 'QUO' ? 'Sales Quotation' : docModal === 'SO' ? 'Sales Order' : 'Sales Return'}`}
        size="xl"
      >
        <form onSubmit={handleSubmitDoc} className="space-y-4">
          <div className="grid sm:grid-cols-3 gap-3">
            <div>
              <label className="block text-xs font-semibold mb-1">Date *</label>
              <input required type="date" value={docDate} onChange={(e) => setDocDate(e.target.value)} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            </div>
            <div>
              <label className="block text-xs font-semibold mb-1">Customer *</label>
              <select required value={customerId} onChange={(e) => setCustomerId(e.target.value)} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm">
                {customers.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
              </select>
            </div>
            {docModal !== 'QUO' && (
              <div>
                <label className="block text-xs font-semibold mb-1">Warehouse *</label>
                <select required value={warehouseId} onChange={(e) => setWarehouseId(e.target.value)} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm">
                  {warehouses.map((w) => <option key={w.id} value={w.id}>{w.name}</option>)}
                </select>
              </div>
            )}
          </div>

          <TradeLineItemsEditor items={lineItems} setItems={setLineItems} products={products} priceMode="selling" currencySymbol={symbol} />

          <input placeholder="Notes / Reason" value={notes} onChange={(e) => setNotes(e.target.value)} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />

          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setDocModal(null)} className="rounded-xl border border-slate-300 px-4 py-2 text-sm cursor-pointer">Cancel</button>
            <button type="submit" className="erp-gradient-navy text-white rounded-xl px-5 py-2 text-sm font-semibold cursor-pointer">Submit</button>
          </div>
        </form>
      </Modal>

      <Modal open={Boolean(recModal)} onClose={() => setRecModal(null)} title={`Receive Payment — ${recModal?.invoice_number || ''}`} size="md">
        <form onSubmit={handleReceivePayment} className="space-y-3.5">
          <div>
            <label className="block text-xs font-semibold mb-1">Amount *</label>
            <input required type="number" step="0.01" max={recModal?.balance_due} value={recAmount} onChange={(e) => setRecAmount(e.target.value)} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">Payment Method</label>
            <select value={recMethod} onChange={(e) => setRecMethod(e.target.value)} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm">
              <option value="BANK_TRANSFER">Bank Transfer</option>
              <option value="UPI">UPI</option>
              <option value="CASH">Cash</option>
              <option value="CARD">Card</option>
            </select>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setRecModal(null)} className="rounded-xl border border-slate-300 px-4 py-2 text-sm cursor-pointer">Cancel</button>
            <button type="submit" className="erp-gradient-navy text-white rounded-xl px-5 py-2 text-sm font-semibold cursor-pointer">Record Receipt</button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
