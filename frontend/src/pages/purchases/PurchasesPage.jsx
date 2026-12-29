import { useCallback, useEffect, useState } from 'react';
import dayjs from 'dayjs';
import toast from 'react-hot-toast';
import {
  CheckCircle2,
  ClipboardList,
  CreditCard,
  FileText,
  PackageCheck,
  Plus,
  RotateCcw,
} from 'lucide-react';

import { purchaseService } from '@/services/tradeService';
import { productService, supplierService } from '@/services/masterService';
import { inventoryService } from '@/services/inventoryService';
import { extractErrorMessage } from '@/services/apiClient';
import { useAuthStore } from '@/store/authStore';
import Modal from '@/components/common/Modal';
import TradeLineItemsEditor from '@/components/forms/TradeLineItemsEditor';

export default function PurchasesPage() {
  const { activeCompany, hasPermission } = useAuthStore();
  const symbol = activeCompany?.currency_symbol || '₹';

  const [tab, setTab] = useState('orders');
  const [orders, setOrders] = useState([]);
  const [requisitions, setRequisitions] = useState([]);
  const [grns, setGrns] = useState([]);
  const [bills, setBills] = useState([]);
  const [payments, setPayments] = useState([]);
  const [returns, setReturns] = useState([]);

  const [suppliers, setSuppliers] = useState([]);
  const [products, setProducts] = useState([]);
  const [warehouses, setWarehouses] = useState([]);

  const [docModal, setDocModal] = useState(null); // 'PO' | 'BILL' | 'PR' | 'RETURN' | null
  const [partyId, setPartyId] = useState('');
  const [warehouseId, setWarehouseId] = useState('');
  const [docDate, setDocDate] = useState(dayjs().format('YYYY-MM-DD'));
  const [notes, setNotes] = useState('');
  const [lineItems, setLineItems] = useState([]);

  const [payModal, setPayModal] = useState(null);
  const [payAmount, setPayAmount] = useState('');
  const [payMethod, setPayMethod] = useState('BANK_TRANSFER');

  const loadData = useCallback(async () => {
    try {
      const [suppRes, prodRes, whRes] = await Promise.all([
        supplierService.list({ page_size: 100 }),
        productService.list({ page_size: 100 }),
        inventoryService.listWarehouses(),
      ]);
      setSuppliers(suppRes.items || []);
      setProducts(prodRes.items || []);
      setWarehouses(whRes || []);

      if (tab === 'orders') setOrders(await purchaseService.listOrders());
      if (tab === 'requisitions') setRequisitions(await purchaseService.listRequisitions());
      if (tab === 'grns') setGrns(await purchaseService.listGrns());
      if (tab === 'bills') setBills(await purchaseService.listInvoices());
      if (tab === 'payments') setPayments(await purchaseService.listPayments());
      if (tab === 'returns') setReturns(await purchaseService.listReturns());
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  }, [tab, activeCompany?.id]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const openCreateDoc = (type) => {
    const firstProd = products[0];
    setPartyId(suppliers[0]?.id ? String(suppliers[0].id) : '');
    setWarehouseId(warehouses[0]?.id ? String(warehouses[0].id) : '');
    setDocDate(dayjs().format('YYYY-MM-DD'));
    setNotes('');
    setLineItems([
      {
        product_id: firstProd ? String(firstProd.id) : '',
        quantity: '1',
        unit_price: firstProd ? String(firstProd.purchase_price) : '0',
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
      if (docModal === 'PR') {
        await purchaseService.createRequisition({
          requisition_date: docDate,
          notes,
          items: mappedItems.map((m) => ({ product_id: m.product_id, quantity: m.quantity, estimated_price: m.unit_price })),
        });
        toast.success('Purchase Requisition created');
      } else if (docModal === 'PO') {
        await purchaseService.createOrder({
          po_date: docDate,
          supplier_id: Number(partyId),
          warehouse_id: Number(warehouseId),
          notes,
          items: mappedItems,
        });
        toast.success('Purchase Order created');
      } else if (docModal === 'BILL') {
        await purchaseService.createInvoice({
          bill_date: docDate,
          supplier_id: Number(partyId),
          warehouse_id: Number(warehouseId),
          receive_stock: true,
          notes,
          items: mappedItems,
        });
        toast.success('Purchase Invoice posted & stock updated');
      } else if (docModal === 'RETURN') {
        await purchaseService.createReturn({
          return_date: docDate,
          supplier_id: Number(partyId),
          warehouse_id: Number(warehouseId),
          reason: notes || 'Purchase return',
          items: mappedItems,
        });
        toast.success('Purchase Return posted');
      }
      setDocModal(null);
      loadData();
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  const handleReceiveGrn = async (po) => {
    const remainingItems = (po.items || [])
      .filter((it) => Number(it.quantity) > Number(it.received_quantity))
      .map((it) => ({
        purchase_item_id: it.id,
        received_quantity: Number(it.quantity) - Number(it.received_quantity),
      }));
    if (remainingItems.length === 0) return;
    try {
      await purchaseService.createGrn({
        receipt_date: dayjs().format('YYYY-MM-DD'),
        purchase_order_id: po.id,
        items: remainingItems,
      });
      toast.success(`GRN confirmed for ${po.po_number} — Inventory updated!`);
      loadData();
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  const handlePayBill = async (e) => {
    e.preventDefault();
    if (!payModal) return;
    try {
      await purchaseService.createPayment({
        payment_date: dayjs().format('YYYY-MM-DD'),
        supplier_id: payModal.supplier_id,
        purchase_invoice_id: payModal.id,
        amount: Number(payAmount),
        payment_method: payMethod,
      });
      toast.success('Supplier payment posted');
      setPayModal(null);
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
            { id: 'orders', label: 'Purchase Orders', icon: ClipboardList },
            { id: 'requisitions', label: 'Requisitions', icon: FileText },
            { id: 'grns', label: 'Goods Receipts (GRN)', icon: PackageCheck },
            { id: 'bills', label: 'Purchase Invoices', icon: FileText },
            { id: 'payments', label: 'Supplier Payments', icon: CreditCard },
            { id: 'returns', label: 'Returns', icon: RotateCcw },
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

        {hasPermission('purchases', 'create') && (
          <div className="flex flex-wrap gap-2">
            <button type="button" onClick={() => openCreateDoc('PR')} className="rounded-xl border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-xs font-semibold cursor-pointer">+ Requisition</button>
            <button type="button" onClick={() => openCreateDoc('PO')} className="inline-flex items-center gap-1 erp-gradient-navy text-white rounded-xl px-3.5 py-1.5 text-xs font-semibold cursor-pointer">
              <Plus className="h-3.5 w-3.5" /> New PO
            </button>
            <button type="button" onClick={() => openCreateDoc('BILL')} className="rounded-xl bg-emerald-600 text-white px-3.5 py-1.5 text-xs font-semibold cursor-pointer">+ Purchase Bill</button>
            <button type="button" onClick={() => openCreateDoc('RETURN')} className="rounded-xl bg-amber-600 text-white px-3 py-1.5 text-xs font-semibold cursor-pointer">+ Return</button>
          </div>
        )}
      </div>

      {tab === 'orders' && (
        <div className="erp-card overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 dark:bg-slate-800/70 text-xs uppercase text-slate-500 border-b border-slate-200 dark:border-slate-800">
              <tr>
                <th className="px-4 py-3">PO #</th>
                <th className="px-4 py-3">Date</th>
                <th className="px-4 py-3">Supplier</th>
                <th className="px-4 py-3">Total</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {orders.map((po) => (
                <tr key={po.id}>
                  <td className="px-4 py-3 font-mono text-xs font-bold">{po.po_number}</td>
                  <td className="px-4 py-3">{po.po_date}</td>
                  <td className="px-4 py-3 font-semibold">{po.supplier_name}</td>
                  <td className="px-4 py-3 font-bold">{symbol}{Number(po.total_amount).toFixed(2)}</td>
                  <td className="px-4 py-3"><span className="rounded-full bg-blue-50 text-blue-700 px-2.5 py-0.5 text-xs font-semibold">{po.status}</span></td>
                  <td className="px-4 py-3 flex gap-2">
                    {po.status === 'PENDING_APPROVAL' && hasPermission('purchases', 'approve') && (
                      <button
                        type="button"
                        onClick={async () => {
                          await purchaseService.approveOrder(po.id);
                          toast.success('PO Approved');
                          loadData();
                        }}
                        className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 text-white px-2.5 py-1 text-xs font-semibold cursor-pointer"
                      >
                        <CheckCircle2 className="h-3.5 w-3.5" /> Approve
                      </button>
                    )}
                    {(po.status === 'APPROVED' || po.status === 'PARTIALLY_RECEIVED') && (
                      <button
                        type="button"
                        onClick={() => handleReceiveGrn(po)}
                        className="inline-flex items-center gap-1 rounded-lg bg-blue-600 text-white px-2.5 py-1 text-xs font-semibold cursor-pointer"
                      >
                        <PackageCheck className="h-3.5 w-3.5" /> Receive GRN
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === 'requisitions' && (
        <div className="erp-card overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 dark:bg-slate-800/70 text-xs uppercase text-slate-500 border-b border-slate-200 dark:border-slate-800">
              <tr>
                <th className="px-4 py-3">PR #</th>
                <th className="px-4 py-3">Date</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {requisitions.map((r) => (
                <tr key={r.id}>
                  <td className="px-4 py-3 font-mono text-xs font-bold">{r.requisition_number}</td>
                  <td className="px-4 py-3">{r.requisition_date}</td>
                  <td className="px-4 py-3"><span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-semibold">{r.status}</span></td>
                  <td className="px-4 py-3">
                    {r.status === 'PENDING_APPROVAL' && hasPermission('purchases', 'approve') && (
                      <button
                        type="button"
                        onClick={async () => {
                          await purchaseService.approveRequisition(r.id);
                          toast.success('Requisition approved');
                          loadData();
                        }}
                        className="rounded-lg bg-emerald-600 text-white px-2.5 py-1 text-xs font-semibold cursor-pointer"
                      >
                        Approve
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === 'grns' && (
        <div className="erp-card overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 dark:bg-slate-800/70 text-xs uppercase text-slate-500 border-b border-slate-200 dark:border-slate-800">
              <tr>
                <th className="px-4 py-3">GRN #</th>
                <th className="px-4 py-3">Date</th>
                <th className="px-4 py-3">PO #</th>
                <th className="px-4 py-3">Supplier</th>
                <th className="px-4 py-3">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {grns.map((g) => (
                <tr key={g.id}>
                  <td className="px-4 py-3 font-mono text-xs font-bold">{g.grn_number}</td>
                  <td className="px-4 py-3">{g.receipt_date}</td>
                  <td className="px-4 py-3 font-mono text-xs">{g.po_number}</td>
                  <td className="px-4 py-3">{g.supplier_name}</td>
                  <td className="px-4 py-3"><span className="rounded-full bg-emerald-50 text-emerald-700 px-2.5 py-0.5 text-xs font-semibold">{g.status}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === 'bills' && (
        <div className="erp-card overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 dark:bg-slate-800/70 text-xs uppercase text-slate-500 border-b border-slate-200 dark:border-slate-800">
              <tr>
                <th className="px-4 py-3">Bill #</th>
                <th className="px-4 py-3">Date</th>
                <th className="px-4 py-3">Supplier</th>
                <th className="px-4 py-3">Grand Total</th>
                <th className="px-4 py-3">Balance Due</th>
                <th className="px-4 py-3">Payment Status</th>
                <th className="px-4 py-3">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {bills.map((b) => (
                <tr key={b.id}>
                  <td className="px-4 py-3 font-mono text-xs font-bold">{b.bill_number}</td>
                  <td className="px-4 py-3">{b.bill_date}</td>
                  <td className="px-4 py-3 font-semibold">{b.supplier_name}</td>
                  <td className="px-4 py-3">{symbol}{Number(b.grand_total).toFixed(2)}</td>
                  <td className="px-4 py-3 font-bold text-rose-600">{symbol}{Number(b.balance_due).toFixed(2)}</td>
                  <td className="px-4 py-3"><span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-semibold">{b.payment_status}</span></td>
                  <td className="px-4 py-3">
                    {Number(b.balance_due) > 0 && (
                      <button
                        type="button"
                        onClick={() => {
                          setPayModal(b);
                          setPayAmount(String(b.balance_due));
                        }}
                        className="rounded-lg bg-blue-600 text-white px-2.5 py-1 text-xs font-semibold cursor-pointer"
                      >
                        Pay Bill
                      </button>
                    )}
                  </td>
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
                <th className="px-4 py-3">Payment #</th>
                <th className="px-4 py-3">Date</th>
                <th className="px-4 py-3">Supplier</th>
                <th className="px-4 py-3">Method</th>
                <th className="px-4 py-3">Amount</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {payments.map((p) => (
                <tr key={p.id}>
                  <td className="px-4 py-3 font-mono text-xs font-bold">{p.payment_number}</td>
                  <td className="px-4 py-3">{p.payment_date}</td>
                  <td className="px-4 py-3">{p.supplier_name}</td>
                  <td className="px-4 py-3">{p.payment_method}</td>
                  <td className="px-4 py-3 font-bold">{symbol}{Number(p.amount).toFixed(2)}</td>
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
                <th className="px-4 py-3">Supplier</th>
                <th className="px-4 py-3">Total</th>
                <th className="px-4 py-3">Reason</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {returns.map((r) => (
                <tr key={r.id}>
                  <td className="px-4 py-3 font-mono text-xs font-bold">{r.return_number}</td>
                  <td className="px-4 py-3">{r.return_date}</td>
                  <td className="px-4 py-3">{r.supplier_name}</td>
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
        title={`Create ${docModal === 'PO' ? 'Purchase Order' : docModal === 'BILL' ? 'Purchase Invoice' : docModal === 'PR' ? 'Purchase Requisition' : 'Purchase Return'}`}
        size="xl"
      >
        <form onSubmit={handleSubmitDoc} className="space-y-4">
          <div className="grid sm:grid-cols-3 gap-3">
            <div>
              <label className="block text-xs font-semibold mb-1">Date *</label>
              <input required type="date" value={docDate} onChange={(e) => setDocDate(e.target.value)} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            </div>
            {docModal !== 'PR' && (
              <>
                <div>
                  <label className="block text-xs font-semibold mb-1">Supplier *</label>
                  <select required value={partyId} onChange={(e) => setPartyId(e.target.value)} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm">
                    {suppliers.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-semibold mb-1">Warehouse *</label>
                  <select required value={warehouseId} onChange={(e) => setWarehouseId(e.target.value)} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm">
                    {warehouses.map((w) => <option key={w.id} value={w.id}>{w.name}</option>)}
                  </select>
                </div>
              </>
            )}
          </div>

          <TradeLineItemsEditor items={lineItems} setItems={setLineItems} products={products} priceMode="purchase" currencySymbol={symbol} />

          <input placeholder="Notes / Reason" value={notes} onChange={(e) => setNotes(e.target.value)} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />

          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setDocModal(null)} className="rounded-xl border border-slate-300 px-4 py-2 text-sm cursor-pointer">Cancel</button>
            <button type="submit" className="erp-gradient-navy text-white rounded-xl px-5 py-2 text-sm font-semibold cursor-pointer">Submit</button>
          </div>
        </form>
      </Modal>

      <Modal open={Boolean(payModal)} onClose={() => setPayModal(null)} title={`Pay Bill ${payModal?.bill_number || ''}`} size="md">
        <form onSubmit={handlePayBill} className="space-y-3.5">
          <div>
            <label className="block text-xs font-semibold mb-1">Amount *</label>
            <input required type="number" step="0.01" max={payModal?.balance_due} value={payAmount} onChange={(e) => setPayAmount(e.target.value)} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">Payment Method</label>
            <select value={payMethod} onChange={(e) => setPayMethod(e.target.value)} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm">
              <option value="BANK_TRANSFER">Bank Transfer</option>
              <option value="CASH">Cash</option>
              <option value="UPI">UPI</option>
              <option value="CHEQUE">Cheque</option>
            </select>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setPayModal(null)} className="rounded-xl border border-slate-300 px-4 py-2 text-sm cursor-pointer">Cancel</button>
            <button type="submit" className="erp-gradient-navy text-white rounded-xl px-5 py-2 text-sm font-semibold cursor-pointer">Record Payment</button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
