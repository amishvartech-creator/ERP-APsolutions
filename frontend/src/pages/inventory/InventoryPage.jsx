import { useCallback, useEffect, useMemo, useState } from 'react';
import dayjs from 'dayjs';
import toast from 'react-hot-toast';
import {
  AlertTriangle,
  ArrowDownToLine,
  ArrowLeftRight,
  ArrowUpFromLine,
  Boxes,
  Download,
  History,
  Layers,
  Plus,
  Search,
  SlidersHorizontal,
  Trash2,
  Warehouse as WarehouseIcon,
} from 'lucide-react';

import { inventoryService } from '@/services/inventoryService';
import { productService } from '@/services/masterService';
import { extractErrorMessage } from '@/services/apiClient';
import { useAuthStore } from '@/store/authStore';
import DataTable from '@/components/tables/DataTable';
import Modal from '@/components/common/Modal';

export default function InventoryPage() {
  const { activeCompany, hasPermission } = useAuthStore();
  const symbol = activeCompany?.currency_symbol || '₹';

  const [tab, setTab] = useState('valuation');
  const [warehouses, setWarehouses] = useState([]);
  const [products, setProducts] = useState([]);
  const [valuation, setValuation] = useState({ total_skus: 0, total_units: 0, total_valuation: 0, low_stock_items: 0, items: [] });
  const [transfers, setTransfers] = useState([]);
  const [adjustments, setAdjustments] = useState([]);
  const [batches, setBatches] = useState([]);
  const [history, setHistory] = useState({ items: [], total: 0 });
  const [loading, setLoading] = useState(true);

  const [search, setSearch] = useState('');
  const [warehouseFilter, setWarehouseFilter] = useState('');
  const [expiryDays, setExpiryDays] = useState('30');

  const [moveModal, setMoveModal] = useState(null); // 'IN' | 'OUT' | null
  const [moveForm, setMoveForm] = useState({ product_id: '', warehouse_id: '', quantity: '1', unit_cost: '', batch_number: '', expiry_date: '', notes: '' });

  const [transferModal, setTransferModal] = useState(false);
  const [transferForm, setTransferForm] = useState({
    transfer_date: dayjs().format('YYYY-MM-DD'),
    from_warehouse_id: '',
    to_warehouse_id: '',
    product_id: '',
    quantity: '1',
    notes: '',
  });

  const [adjModal, setAdjModal] = useState(false);
  const [adjForm, setAdjForm] = useState({
    adjustment_date: dayjs().format('YYYY-MM-DD'),
    warehouse_id: '',
    product_id: '',
    quantity_change: '1',
    reason: 'Physical Audit Adjustment',
    notes: '',
  });

  const [whModal, setWhModal] = useState(false);
  const [whForm, setWhForm] = useState({ code: '', name: '', city: '', state: '', address: '', is_default: false });

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const [whList, prodList, valRes] = await Promise.all([
        inventoryService.listWarehouses(),
        productService.list({ page_size: 100 }),
        inventoryService.getValuation({ warehouse_id: warehouseFilter || undefined }),
      ]);
      setWarehouses(whList || []);
      setProducts(prodList.items || []);
      setValuation(valRes);

      if (tab === 'transfers') setTransfers(await inventoryService.listTransfers());
      if (tab === 'adjustments') setAdjustments(await inventoryService.listAdjustments());
      if (tab === 'batches') {
        setBatches(
          await inventoryService.listBatches({
            expiring_within_days: expiryDays === 'all' ? undefined : Number(expiryDays),
          })
        );
      }
      if (tab === 'history') setHistory(await inventoryService.listHistory({ page_size: 50 }));
    } catch (err) {
      toast.error(extractErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [tab, warehouseFilter, expiryDays, activeCompany?.id]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const filteredStockItems = useMemo(() => {
    const q = search.trim().toLowerCase();
    return (valuation.items || []).filter(
      (i) =>
        !q ||
        i.product_name.toLowerCase().includes(q) ||
        i.sku.toLowerCase().includes(q) ||
        (i.barcode || '').toLowerCase().includes(q)
    );
  }, [valuation.items, search]);

  const handleDirectMovement = async (e) => {
    e.preventDefault();
    try {
      const payload = {
        product_id: Number(moveForm.product_id),
        warehouse_id: Number(moveForm.warehouse_id),
        quantity: Number(moveForm.quantity),
        unit_cost: moveForm.unit_cost ? Number(moveForm.unit_cost) : null,
        batch_number: moveForm.batch_number || null,
        expiry_date: moveForm.expiry_date || null,
        notes: moveForm.notes || null,
      };
      if (moveModal === 'IN') {
        await inventoryService.stockIn(payload);
        toast.success('Stock In recorded');
      } else {
        await inventoryService.stockOut(payload);
        toast.success('Stock Out recorded');
      }
      setMoveModal(null);
      loadAll();
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  const handleCreateTransfer = async (e) => {
    e.preventDefault();
    try {
      await inventoryService.createTransfer({
        transfer_date: transferForm.transfer_date,
        from_warehouse_id: Number(transferForm.from_warehouse_id),
        to_warehouse_id: Number(transferForm.to_warehouse_id),
        notes: transferForm.notes || null,
        items: [{ product_id: Number(transferForm.product_id), quantity: Number(transferForm.quantity) }],
      });
      toast.success('Stock transfer completed');
      setTransferModal(false);
      loadAll();
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  const handleCreateAdjustment = async (e) => {
    e.preventDefault();
    try {
      await inventoryService.createAdjustment({
        adjustment_date: adjForm.adjustment_date,
        warehouse_id: Number(adjForm.warehouse_id),
        reason: adjForm.reason,
        notes: adjForm.notes || null,
        items: [{ product_id: Number(adjForm.product_id), quantity_change: Number(adjForm.quantity_change) }],
      });
      toast.success('Stock adjustment posted');
      setAdjModal(false);
      loadAll();
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  const handleCreateWarehouse = async (e) => {
    e.preventDefault();
    try {
      await inventoryService.createWarehouse(whForm);
      toast.success('Warehouse added');
      setWhModal(false);
      setWhForm({ code: '', name: '', city: '', state: '', address: '', is_default: false });
      loadAll();
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  const stockColumns = useMemo(
    () => [
      { accessorKey: 'sku', header: 'SKU', cell: ({ row }) => <span className="font-mono text-xs font-bold">{row.original.sku}</span> },
      { accessorKey: 'product_name', header: 'Product', cell: ({ row }) => <span className="font-semibold">{row.original.product_name}</span> },
      { accessorKey: 'warehouse_name', header: 'Warehouse' },
      {
        accessorKey: 'quantity_on_hand',
        header: 'On Hand',
        cell: ({ row }) => (
          <span className={`font-bold ${row.original.is_low_stock ? 'text-rose-600' : ''}`}>
            {Number(row.original.quantity_on_hand)}
            {row.original.is_low_stock && ' (Low)'}
          </span>
        ),
      },
      { accessorKey: 'average_cost', header: 'Avg Cost', cell: ({ row }) => `${symbol}${Number(row.original.average_cost).toFixed(2)}` },
      { accessorKey: 'stock_value', header: 'Valuation', cell: ({ row }) => <span className="font-bold">{symbol}{Number(row.original.stock_value).toFixed(2)}</span> },
    ],
    [symbol]
  );

  const openMoveModal = (dir) => {
    setMoveForm({
      product_id: products[0]?.id ? String(products[0].id) : '',
      warehouse_id: warehouses[0]?.id ? String(warehouses[0].id) : '',
      quantity: '1',
      unit_cost: '',
      batch_number: '',
      expiry_date: '',
      notes: '',
    });
    setMoveModal(dir);
  };

  return (
    <div className="space-y-5">
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="erp-card p-4">
          <p className="text-xs text-slate-500 uppercase font-semibold">Total Stock Value</p>
          <p className="mt-1 text-xl font-extrabold text-blue-700 dark:text-blue-400">
            {symbol}{Number(valuation.total_valuation || 0).toLocaleString('en-IN', { minimumFractionDigits: 2 })}
          </p>
        </div>
        <div className="erp-card p-4">
          <p className="text-xs text-slate-500 uppercase font-semibold">Total Units</p>
          <p className="mt-1 text-xl font-extrabold">{Number(valuation.total_units || 0)}</p>
        </div>
        <div className="erp-card p-4">
          <p className="text-xs text-slate-500 uppercase font-semibold">Active Warehouses</p>
          <p className="mt-1 text-xl font-extrabold">{warehouses.length}</p>
        </div>
        <div className="erp-card p-4">
          <p className="text-xs text-slate-500 uppercase font-semibold">Low Stock Alerts</p>
          <p className={`mt-1 text-xl font-extrabold ${valuation.low_stock_items > 0 ? 'text-rose-600' : 'text-emerald-600'}`}>
            {valuation.low_stock_items}
          </p>
        </div>
      </div>

      <div className="erp-card p-4 flex flex-col xl:flex-row xl:items-center justify-between gap-3">
        <div className="flex flex-wrap gap-1.5">
          {[
            { id: 'valuation', label: 'Stock & Valuation', icon: Boxes },
            { id: 'transfers', label: 'Transfers', icon: ArrowLeftRight },
            { id: 'adjustments', label: 'Adjustments', icon: SlidersHorizontal },
            { id: 'batches', label: 'Batches & Expiry', icon: Layers },
            { id: 'history', label: 'Inventory History', icon: History },
            { id: 'warehouses', label: 'Warehouses', icon: WarehouseIcon },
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

        {hasPermission('inventory', 'create') && (
          <div className="flex flex-wrap gap-2">
            <button type="button" onClick={() => openMoveModal('IN')} className="inline-flex items-center gap-1 rounded-xl bg-emerald-600 text-white px-3 py-1.5 text-xs font-semibold cursor-pointer">
              <ArrowDownToLine className="h-3.5 w-3.5" /> Stock In
            </button>
            <button type="button" onClick={() => openMoveModal('OUT')} className="inline-flex items-center gap-1 rounded-xl bg-amber-600 text-white px-3 py-1.5 text-xs font-semibold cursor-pointer">
              <ArrowUpFromLine className="h-3.5 w-3.5" /> Stock Out
            </button>
            <button
              type="button"
              onClick={() => {
                setTransferForm({
                  transfer_date: dayjs().format('YYYY-MM-DD'),
                  from_warehouse_id: warehouses[0]?.id ? String(warehouses[0].id) : '',
                  to_warehouse_id: warehouses[1]?.id ? String(warehouses[1].id) : '',
                  product_id: products[0]?.id ? String(products[0].id) : '',
                  quantity: '1',
                  notes: '',
                });
                setTransferModal(true);
              }}
              className="inline-flex items-center gap-1 rounded-xl erp-gradient-navy text-white px-3 py-1.5 text-xs font-semibold cursor-pointer"
            >
              <ArrowLeftRight className="h-3.5 w-3.5" /> Transfer
            </button>
            <button
              type="button"
              onClick={() => {
                setAdjForm({
                  adjustment_date: dayjs().format('YYYY-MM-DD'),
                  warehouse_id: warehouses[0]?.id ? String(warehouses[0].id) : '',
                  product_id: products[0]?.id ? String(products[0].id) : '',
                  quantity_change: '1',
                  reason: 'Physical Audit Adjustment',
                  notes: '',
                });
                setAdjModal(true);
              }}
              className="inline-flex items-center gap-1 rounded-xl border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-xs font-semibold cursor-pointer"
            >
              <SlidersHorizontal className="h-3.5 w-3.5" /> Adjust
            </button>
          </div>
        )}
      </div>

      {tab === 'valuation' && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-2">
              <div className="relative">
                <Search className="h-4 w-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search SKU, product..." className="rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 pl-9 pr-3 py-1.5 text-sm" />
              </div>
              <select value={warehouseFilter} onChange={(e) => setWarehouseFilter(e.target.value)} className="rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-1.5 text-xs">
                <option value="">All Warehouses</option>
                {warehouses.map((w) => <option key={w.id} value={w.id}>{w.name}</option>)}
              </select>
            </div>
            {hasPermission('inventory', 'export') && (
              <button type="button" onClick={() => inventoryService.exportValuationExcel()} className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-xs font-semibold cursor-pointer">
                <Download className="h-3.5 w-3.5" /> Export Valuation
              </button>
            )}
          </div>
          <DataTable data={filteredStockItems} columns={stockColumns} loading={loading} />
        </div>
      )}

      {tab === 'transfers' && (
        <div className="erp-card overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 dark:bg-slate-800/70 text-xs uppercase text-slate-500 border-b border-slate-200 dark:border-slate-800">
              <tr>
                <th className="px-4 py-3">Transfer #</th>
                <th className="px-4 py-3">Date</th>
                <th className="px-4 py-3">From Warehouse</th>
                <th className="px-4 py-3">To Warehouse</th>
                <th className="px-4 py-3">Items</th>
                <th className="px-4 py-3">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {transfers.map((t) => (
                <tr key={t.id}>
                  <td className="px-4 py-3 font-mono text-xs font-bold">{t.transfer_number}</td>
                  <td className="px-4 py-3">{t.transfer_date}</td>
                  <td className="px-4 py-3">{t.from_warehouse_name}</td>
                  <td className="px-4 py-3">{t.to_warehouse_name}</td>
                  <td className="px-4 py-3">{t.items_count}</td>
                  <td className="px-4 py-3"><span className="rounded-full bg-emerald-50 text-emerald-700 px-2.5 py-0.5 text-xs font-semibold">{t.status}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === 'adjustments' && (
        <div className="erp-card overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 dark:bg-slate-800/70 text-xs uppercase text-slate-500 border-b border-slate-200 dark:border-slate-800">
              <tr>
                <th className="px-4 py-3">Adjustment #</th>
                <th className="px-4 py-3">Date</th>
                <th className="px-4 py-3">Warehouse</th>
                <th className="px-4 py-3">Reason</th>
                <th className="px-4 py-3">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {adjustments.map((a) => (
                <tr key={a.id}>
                  <td className="px-4 py-3 font-mono text-xs font-bold">{a.adjustment_number}</td>
                  <td className="px-4 py-3">{a.adjustment_date}</td>
                  <td className="px-4 py-3">{a.warehouse_name}</td>
                  <td className="px-4 py-3">{a.reason}</td>
                  <td className="px-4 py-3"><span className="rounded-full bg-blue-50 text-blue-700 px-2.5 py-0.5 text-xs font-semibold">{a.status}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === 'batches' && (
        <div className="space-y-3">
          <div className="flex items-center gap-2">
            <select value={expiryDays} onChange={(e) => setExpiryDays(e.target.value)} className="rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-1.5 text-xs font-medium">
              <option value="30">Expiring within 30 days</option>
              <option value="90">Expiring within 90 days</option>
              <option value="all">All Active Batches</option>
            </select>
          </div>
          <div className="erp-card overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 dark:bg-slate-800/70 text-xs uppercase text-slate-500 border-b border-slate-200 dark:border-slate-800">
                <tr>
                  <th className="px-4 py-3">Batch #</th>
                  <th className="px-4 py-3">Product</th>
                  <th className="px-4 py-3">Warehouse</th>
                  <th className="px-4 py-3">Expiry Date</th>
                  <th className="px-4 py-3">Qty</th>
                  <th className="px-4 py-3">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {batches.map((b) => (
                  <tr key={b.id}>
                    <td className="px-4 py-3 font-mono text-xs font-bold">{b.batch_number}</td>
                    <td className="px-4 py-3">{b.product_name} ({b.sku})</td>
                    <td className="px-4 py-3">{b.warehouse_name}</td>
                    <td className="px-4 py-3">{b.expiry_date || '—'}</td>
                    <td className="px-4 py-3 font-semibold">{Number(b.quantity)}</td>
                    <td className="px-4 py-3">
                      <span className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                        b.expiry_status === 'EXPIRED' ? 'bg-rose-50 text-rose-700' :
                        b.expiry_status === 'EXPIRING_SOON' ? 'bg-amber-50 text-amber-700' : 'bg-emerald-50 text-emerald-700'
                      }`}>
                        {b.expiry_status !== 'OK' && <AlertTriangle className="h-3 w-3" />}
                        {b.expiry_status}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {tab === 'history' && (
        <div className="space-y-3">
          <div className="flex justify-end">
            {hasPermission('inventory', 'export') && (
              <button type="button" onClick={() => inventoryService.exportHistoryExcel()} className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-xs font-semibold cursor-pointer">
                <Download className="h-3.5 w-3.5" /> Export History
              </button>
            )}
          </div>
          <div className="erp-card overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 dark:bg-slate-800/70 uppercase text-slate-500 border-b border-slate-200 dark:border-slate-800">
                <tr>
                  <th className="px-3 py-2.5">Date</th>
                  <th className="px-3 py-2.5">Type</th>
                  <th className="px-3 py-2.5">Reference</th>
                  <th className="px-3 py-2.5">Product</th>
                  <th className="px-3 py-2.5">Warehouse</th>
                  <th className="px-3 py-2.5 text-right">Qty Change</th>
                  <th className="px-3 py-2.5 text-right">Balance After</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {(history.items || []).map((tx) => (
                  <tr key={tx.id}>
                    <td className="px-3 py-2.5 text-slate-500">{dayjs(tx.created_at).format('DD MMM, HH:mm')}</td>
                    <td className="px-3 py-2.5 font-semibold">{tx.transaction_type}</td>
                    <td className="px-3 py-2.5 font-mono">{tx.reference_number || '—'}</td>
                    <td className="px-3 py-2.5">{tx.product_name}</td>
                    <td className="px-3 py-2.5">{tx.warehouse_name}</td>
                    <td className={`px-3 py-2.5 text-right font-bold ${Number(tx.quantity_change) >= 0 ? 'text-emerald-600' : 'text-rose-600'}`}>
                      {Number(tx.quantity_change) > 0 ? `+${Number(tx.quantity_change)}` : Number(tx.quantity_change)}
                    </td>
                    <td className="px-3 py-2.5 text-right font-semibold">{Number(tx.balance_after)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {tab === 'warehouses' && (
        <div className="space-y-4">
          {hasPermission('inventory', 'create') && (
            <div className="flex justify-end">
              <button type="button" onClick={() => setWhModal(true)} className="inline-flex items-center gap-1.5 erp-gradient-navy text-white rounded-xl px-4 py-2 text-xs font-semibold cursor-pointer">
                <Plus className="h-4 w-4" /> Add Warehouse
              </button>
            </div>
          )}
          <div className="grid md:grid-cols-3 gap-4">
            {warehouses.map((w) => (
              <div key={w.id} className="erp-card p-5 flex items-start justify-between">
                <div>
                  <span className="font-mono text-xs font-bold text-blue-700 dark:text-blue-400">{w.code}</span>
                  <h3 className="font-bold text-slate-900 dark:text-white mt-0.5">{w.name}</h3>
                  <p className="text-xs text-slate-500 mt-1">{[w.city, w.state].filter(Boolean).join(', ') || 'No address'}</p>
                  {w.is_default && <span className="inline-block mt-2 rounded-full bg-emerald-50 text-emerald-700 px-2.5 py-0.5 text-[11px] font-semibold">Default Warehouse</span>}
                </div>
                {!w.is_default && hasPermission('inventory', 'delete') && (
                  <button
                    type="button"
                    onClick={async () => {
                      try {
                        await inventoryService.deleteWarehouse(w.id);
                        toast.success('Warehouse deleted');
                        loadAll();
                      } catch (err) {
                        toast.error(extractErrorMessage(err));
                      }
                    }}
                    className="text-slate-400 hover:text-rose-600 cursor-pointer"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      <Modal open={Boolean(moveModal)} onClose={() => setMoveModal(null)} title={moveModal === 'IN' ? 'Stock In Entry' : 'Stock Out Entry'}>
        <form onSubmit={handleDirectMovement} className="grid sm:grid-cols-2 gap-3.5">
          <div>
            <label className="block text-xs font-semibold mb-1">Product *</label>
            <select required value={moveForm.product_id} onChange={(e) => setMoveForm({ ...moveForm, product_id: e.target.value })} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm">
              {products.map((p) => <option key={p.id} value={p.id}>{p.name} ({p.sku})</option>)}
            </select>
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">Warehouse *</label>
            <select required value={moveForm.warehouse_id} onChange={(e) => setMoveForm({ ...moveForm, warehouse_id: e.target.value })} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm">
              {warehouses.map((w) => <option key={w.id} value={w.id}>{w.name}</option>)}
            </select>
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">Quantity *</label>
            <input required type="number" min="0.0001" step="0.0001" value={moveForm.quantity} onChange={(e) => setMoveForm({ ...moveForm, quantity: e.target.value })} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          {moveModal === 'IN' && (
            <div>
              <label className="block text-xs font-semibold mb-1">Unit Cost</label>
              <input type="number" step="0.01" value={moveForm.unit_cost} onChange={(e) => setMoveForm({ ...moveForm, unit_cost: e.target.value })} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            </div>
          )}
          <div>
            <label className="block text-xs font-semibold mb-1">Batch Number (Optional)</label>
            <input value={moveForm.batch_number} onChange={(e) => setMoveForm({ ...moveForm, batch_number: e.target.value })} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          {moveModal === 'IN' && (
            <div>
              <label className="block text-xs font-semibold mb-1">Expiry Date (Optional)</label>
              <input type="date" value={moveForm.expiry_date} onChange={(e) => setMoveForm({ ...moveForm, expiry_date: e.target.value })} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            </div>
          )}
          <div className="sm:col-span-2">
            <label className="block text-xs font-semibold mb-1">Notes</label>
            <input value={moveForm.notes} onChange={(e) => setMoveForm({ ...moveForm, notes: e.target.value })} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          <div className="sm:col-span-2 flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setMoveModal(null)} className="rounded-xl border border-slate-300 px-4 py-2 text-sm cursor-pointer">Cancel</button>
            <button type="submit" className="erp-gradient-navy text-white rounded-xl px-5 py-2 text-sm font-semibold cursor-pointer">Confirm {moveModal}</button>
          </div>
        </form>
      </Modal>

      <Modal open={transferModal} onClose={() => setTransferModal(false)} title="Stock Transfer Between Warehouses">
        <form onSubmit={handleCreateTransfer} className="grid sm:grid-cols-2 gap-3.5">
          <div>
            <label className="block text-xs font-semibold mb-1">Transfer Date</label>
            <input required type="date" value={transferForm.transfer_date} onChange={(e) => setTransferForm({ ...transferForm, transfer_date: e.target.value })} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">Product *</label>
            <select required value={transferForm.product_id} onChange={(e) => setTransferForm({ ...transferForm, product_id: e.target.value })} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm">
              {products.map((p) => <option key={p.id} value={p.id}>{p.name} ({p.sku})</option>)}
            </select>
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">From Warehouse *</label>
            <select required value={transferForm.from_warehouse_id} onChange={(e) => setTransferForm({ ...transferForm, from_warehouse_id: e.target.value })} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm">
              {warehouses.map((w) => <option key={w.id} value={w.id}>{w.name}</option>)}
            </select>
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">To Warehouse *</label>
            <select required value={transferForm.to_warehouse_id} onChange={(e) => setTransferForm({ ...transferForm, to_warehouse_id: e.target.value })} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm">
              <option value="">Select destination</option>
              {warehouses.map((w) => <option key={w.id} value={w.id}>{w.name}</option>)}
            </select>
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">Quantity *</label>
            <input required type="number" min="0.0001" step="0.0001" value={transferForm.quantity} onChange={(e) => setTransferForm({ ...transferForm, quantity: e.target.value })} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">Notes</label>
            <input value={transferForm.notes} onChange={(e) => setTransferForm({ ...transferForm, notes: e.target.value })} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          <div className="sm:col-span-2 flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setTransferModal(false)} className="rounded-xl border border-slate-300 px-4 py-2 text-sm cursor-pointer">Cancel</button>
            <button type="submit" className="erp-gradient-navy text-white rounded-xl px-5 py-2 text-sm font-semibold cursor-pointer">Execute Transfer</button>
          </div>
        </form>
      </Modal>

      <Modal open={adjModal} onClose={() => setAdjModal(false)} title="Post Stock Adjustment">
        <form onSubmit={handleCreateAdjustment} className="grid sm:grid-cols-2 gap-3.5">
          <div>
            <label className="block text-xs font-semibold mb-1">Date</label>
            <input required type="date" value={adjForm.adjustment_date} onChange={(e) => setAdjForm({ ...adjForm, adjustment_date: e.target.value })} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">Warehouse *</label>
            <select required value={adjForm.warehouse_id} onChange={(e) => setAdjForm({ ...adjForm, warehouse_id: e.target.value })} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm">
              {warehouses.map((w) => <option key={w.id} value={w.id}>{w.name}</option>)}
            </select>
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">Product *</label>
            <select required value={adjForm.product_id} onChange={(e) => setAdjForm({ ...adjForm, product_id: e.target.value })} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm">
              {products.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">Qty Change (+ or -) *</label>
            <input required type="number" step="0.0001" value={adjForm.quantity_change} onChange={(e) => setAdjForm({ ...adjForm, quantity_change: e.target.value })} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          <div className="sm:col-span-2">
            <label className="block text-xs font-semibold mb-1">Reason *</label>
            <input required value={adjForm.reason} onChange={(e) => setAdjForm({ ...adjForm, reason: e.target.value })} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          <div className="sm:col-span-2 flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setAdjModal(false)} className="rounded-xl border border-slate-300 px-4 py-2 text-sm cursor-pointer">Cancel</button>
            <button type="submit" className="erp-gradient-navy text-white rounded-xl px-5 py-2 text-sm font-semibold cursor-pointer">Post Adjustment</button>
          </div>
        </form>
      </Modal>

      <Modal open={whModal} onClose={() => setWhModal(false)} title="Add Warehouse" size="md">
        <form onSubmit={handleCreateWarehouse} className="space-y-3">
          <input required placeholder="Code (e.g. WH-DEL)" value={whForm.code} onChange={(e) => setWhForm({ ...whForm, code: e.target.value })} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          <input required placeholder="Warehouse Name" value={whForm.name} onChange={(e) => setWhForm({ ...whForm, name: e.target.value })} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          <div className="grid grid-cols-2 gap-2">
            <input placeholder="City" value={whForm.city} onChange={(e) => setWhForm({ ...whForm, city: e.target.value })} className="rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            <input placeholder="State" value={whForm.state} onChange={(e) => setWhForm({ ...whForm, state: e.target.value })} className="rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          <label className="inline-flex items-center gap-2 text-xs font-medium cursor-pointer">
            <input type="checkbox" checked={whForm.is_default} onChange={(e) => setWhForm({ ...whForm, is_default: e.target.checked })} /> Set as default warehouse
          </label>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setWhModal(false)} className="rounded-xl border border-slate-300 px-4 py-2 text-sm cursor-pointer">Cancel</button>
            <button type="submit" className="erp-gradient-navy text-white rounded-xl px-5 py-2 text-sm font-semibold cursor-pointer">Save Warehouse</button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
