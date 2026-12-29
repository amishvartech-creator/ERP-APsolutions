import { useCallback, useEffect, useMemo, useState } from 'react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import toast from 'react-hot-toast';
import {
  Barcode,
  Camera,
  Download,
  Edit3,
  Layers,
  Package,
  Plus,
  Ruler,
  Search,
  Trash2,
} from 'lucide-react';

import { productService } from '@/services/masterService';
import { extractErrorMessage } from '@/services/apiClient';
import { useAuthStore } from '@/store/authStore';
import DataTable from '@/components/tables/DataTable';
import Modal from '@/components/common/Modal';
import ConfirmDialog from '@/components/common/ConfirmDialog';

const productSchema = z.object({
  product_code: z.string().optional(),
  name: z.string().min(2, 'Product name required'),
  sku: z.string().min(1, 'SKU required'),
  barcode: z.string().optional(),
  hsn_sac_code: z.string().optional(),
  category_id: z.string().optional(),
  brand: z.string().optional(),
  unit_id: z.string().optional(),
  default_warehouse_id: z.string().optional(),
  purchase_price: z.coerce.number().min(0).default(0),
  selling_price: z.coerce.number().min(0).default(0),
  gst_rate: z.coerce.number().min(0).max(100).default(18),
  opening_stock: z.coerce.number().min(0).default(0),
  min_stock_level: z.coerce.number().min(0).default(0),
  track_batch: z.boolean().default(false),
  track_expiry: z.boolean().default(false),
  description: z.string().optional(),
  status: z.string().default('ACTIVE'),
});

export default function ProductsPage() {
  const { activeCompany, hasPermission } = useAuthStore();
  const symbol = activeCompany?.currency_symbol || '₹';

  const [tab, setTab] = useState('products');
  const [products, setProducts] = useState([]);
  const [categories, setCategories] = useState([]);
  const [units, setUnits] = useState([]);
  const [warehouses, setWarehouses] = useState([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('');
  const [lowStockOnly, setLowStockOnly] = useState(false);
  const [loading, setLoading] = useState(true);

  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [barcodePreview, setBarcodePreview] = useState(null);

  const [catCode, setCatCode] = useState('');
  const [catName, setCatName] = useState('');
  const [unitName, setUnitName] = useState('');
  const [unitShort, setUnitShort] = useState('');

  const form = useForm({
    resolver: zodResolver(productSchema),
    defaultValues: { gst_rate: 18, opening_stock: 0, min_stock_level: 0, status: 'ACTIVE' },
  });

  const loadMetadata = useCallback(async () => {
    try {
      const [cats, uList, whList] = await Promise.all([
        productService.listCategories(),
        productService.listUnits(),
        productService.listWarehouses(),
      ]);
      setCategories(cats || []);
      setUnits(uList || []);
      setWarehouses(whList || []);
    } catch {
      // Handled in main fetch
    }
  }, []);

  const loadProducts = useCallback(async () => {
    setLoading(true);
    try {
      const res = await productService.list({
        search: search || undefined,
        category_id: categoryFilter || undefined,
        low_stock_only: lowStockOnly,
        page,
        page_size: 20,
      });
      setProducts(res.items || []);
      setTotal(res.total || 0);
    } catch (err) {
      toast.error(extractErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [search, categoryFilter, lowStockOnly, page, activeCompany?.id]);

  useEffect(() => {
    loadMetadata();
  }, [loadMetadata, activeCompany?.id]);

  useEffect(() => {
    loadProducts();
  }, [loadProducts]);

  const openCreate = () => {
    setEditing(null);
    form.reset({
      product_code: '',
      name: '',
      sku: '',
      barcode: '',
      hsn_sac_code: '',
      category_id: categories[0]?.id ? String(categories[0].id) : '',
      brand: '',
      unit_id: units[0]?.id ? String(units[0].id) : '',
      default_warehouse_id: warehouses[0]?.id ? String(warehouses[0].id) : '',
      purchase_price: 0,
      selling_price: 0,
      gst_rate: 18,
      opening_stock: 0,
      min_stock_level: 5,
      track_batch: false,
      track_expiry: false,
      description: '',
      status: 'ACTIVE',
    });
    setModalOpen(true);
  };

  const openEdit = (row) => {
    setEditing(row);
    form.reset({
      ...row,
      category_id: row.category_id ? String(row.category_id) : '',
      unit_id: row.unit_id ? String(row.unit_id) : '',
      default_warehouse_id: row.default_warehouse_id ? String(row.default_warehouse_id) : '',
      purchase_price: Number(row.purchase_price || 0),
      selling_price: Number(row.selling_price || 0),
      gst_rate: Number(row.gst_rate || 0),
      opening_stock: Number(row.opening_stock || 0),
      min_stock_level: Number(row.min_stock_level || 0),
    });
    setModalOpen(true);
  };

  const onSubmitProduct = async (values) => {
    const payload = {
      ...values,
      category_id: values.category_id ? Number(values.category_id) : null,
      unit_id: values.unit_id ? Number(values.unit_id) : null,
      default_warehouse_id: values.default_warehouse_id ? Number(values.default_warehouse_id) : null,
      barcode: values.barcode || null,
    };
    try {
      if (editing) {
        await productService.update(editing.id, payload);
        toast.success('Product updated');
      } else {
        await productService.create(payload);
        toast.success('Product created');
      }
      setModalOpen(false);
      loadProducts();
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  const handleDelete = async () => {
    if (!deleteTarget) return;
    try {
      await productService.remove(deleteTarget.id);
      toast.success('Product removed');
      setDeleteTarget(null);
      loadProducts();
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  const handleViewBarcode = async (prod) => {
    try {
      const svg = await productService.getBarcodeSvg(prod.id);
      setBarcodePreview({ product: prod, svg });
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  const handleImageUpload = async (prodId, e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      await productService.uploadImage(prodId, file);
      toast.success('Product image updated');
      loadProducts();
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  const handleAddCategory = async (e) => {
    e.preventDefault();
    if (!catCode.trim() || !catName.trim()) return;
    try {
      await productService.createCategory({ code: catCode.trim(), name: catName.trim() });
      setCatCode('');
      setCatName('');
      toast.success('Category added');
      loadMetadata();
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  const handleAddUnit = async (e) => {
    e.preventDefault();
    if (!unitName.trim() || !unitShort.trim()) return;
    try {
      await productService.createUnit({ name: unitName.trim(), short_name: unitShort.trim(), allow_decimal: true });
      setUnitName('');
      setUnitShort('');
      toast.success('Unit added');
      loadMetadata();
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  const columns = useMemo(
    () => [
      {
        accessorKey: 'sku',
        header: 'SKU',
        cell: ({ row }) => (
          <div>
            <p className="font-mono text-xs font-bold">{row.original.sku}</p>
            <p className="text-[11px] text-slate-400">{row.original.product_code}</p>
          </div>
        ),
      },
      {
        accessorKey: 'name',
        header: 'Product',
        cell: ({ row }) => (
          <div>
            <p className="font-semibold text-slate-900 dark:text-white">{row.original.name}</p>
            <p className="text-xs text-slate-500">
              {row.original.brand || 'Generic'} · HSN {row.original.hsn_sac_code || '—'}
            </p>
          </div>
        ),
      },
      {
        accessorKey: 'purchase_price',
        header: 'Purchase / Selling',
        cell: ({ row }) => (
          <div className="text-xs">
            <p>Buy: {symbol}{Number(row.original.purchase_price).toFixed(2)}</p>
            <p className="font-bold text-blue-700 dark:text-blue-400">
              Sell: {symbol}{Number(row.original.selling_price).toFixed(2)}
            </p>
          </div>
        ),
      },
      {
        accessorKey: 'gst_rate',
        header: 'GST %',
        cell: ({ row }) => `${Number(row.original.gst_rate)}%`,
      },
      {
        accessorKey: 'current_stock',
        header: 'Stock Level',
        cell: ({ row }) => {
          const qty = Number(row.original.current_stock || 0);
          const min = Number(row.original.min_stock_level || 0);
          const isLow = min > 0 && qty <= min;
          return (
            <span
              className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                isLow
                  ? 'bg-rose-50 text-rose-700 dark:bg-rose-950/50 dark:text-rose-300'
                  : 'bg-emerald-50 text-emerald-700 dark:bg-emerald-950/50 dark:text-emerald-300'
              }`}
            >
              {qty} {isLow ? `(Low ≤ ${min})` : ''}
            </span>
          );
        },
      },
      {
        id: 'actions',
        header: 'Actions',
        cell: ({ row }) => (
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={() => handleViewBarcode(row.original)}
              title="View Barcode"
              className="rounded-lg border border-slate-200 dark:border-slate-700 p-1.5 text-slate-600 hover:text-blue-600 cursor-pointer"
            >
              <Barcode className="h-3.5 w-3.5" />
            </button>
            {hasPermission('products', 'edit') && (
              <>
                <label className="rounded-lg border border-slate-200 dark:border-slate-700 p-1.5 text-slate-600 hover:text-blue-600 cursor-pointer" title="Upload image">
                  <Camera className="h-3.5 w-3.5" />
                  <input type="file" accept="image/png,image/jpeg,image/webp" onChange={(e) => handleImageUpload(row.original.id, e)} className="hidden" />
                </label>
                <button
                  type="button"
                  onClick={() => openEdit(row.original)}
                  className="rounded-lg border border-slate-200 dark:border-slate-700 p-1.5 text-slate-600 hover:text-blue-600 cursor-pointer"
                >
                  <Edit3 className="h-3.5 w-3.5" />
                </button>
              </>
            )}
            {hasPermission('products', 'delete') && (
              <button
                type="button"
                onClick={() => setDeleteTarget(row.original)}
                className="rounded-lg border border-slate-200 dark:border-slate-700 p-1.5 text-slate-600 hover:text-rose-600 cursor-pointer"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            )}
          </div>
        ),
      },
    ],
    [hasPermission, symbol]
  );

  return (
    <div className="space-y-5">
      <div className="erp-card p-4 flex flex-col lg:flex-row lg:items-center justify-between gap-3">
        <div className="flex flex-wrap gap-2">
          {[
            { id: 'products', label: 'Products', icon: Package },
            { id: 'categories', label: 'Categories', icon: Layers },
            { id: 'units', label: 'Units', icon: Ruler },
          ].map((t) => {
            const Icon = t.icon;
            return (
              <button
                key={t.id}
                type="button"
                onClick={() => setTab(t.id)}
                className={`inline-flex items-center gap-1.5 rounded-xl px-3.5 py-1.5 text-xs font-semibold cursor-pointer ${
                  tab === t.id ? 'erp-gradient-navy text-white' : 'bg-slate-100 dark:bg-slate-800'
                }`}
              >
                <Icon className="h-3.5 w-3.5" /> {t.label}
              </button>
            );
          })}
        </div>

        {tab === 'products' && (
          <div className="flex flex-wrap items-center gap-2">
            <div className="relative">
              <Search className="h-4 w-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value);
                  setPage(1);
                }}
                placeholder="Search SKU, name, barcode..."
                className="rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 pl-9 pr-3 py-1.5 text-sm"
              />
            </div>
            <select
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value)}
              className="rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-1.5 text-xs"
            >
              <option value="">All Categories</option>
              {categories.map((c) => (
                <option key={c.id} value={c.id}>{c.name}</option>
              ))}
            </select>
            <label className="inline-flex items-center gap-1.5 text-xs font-medium px-2 cursor-pointer">
              <input
                type="checkbox"
                checked={lowStockOnly}
                onChange={(e) => setLowStockOnly(e.target.checked)}
              />
              <span>Low Stock</span>
            </label>
            {hasPermission('products', 'export') && (
              <button
                type="button"
                onClick={() => productService.exportExcel()}
                className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-xs font-semibold cursor-pointer"
              >
                <Download className="h-3.5 w-3.5" /> Export Excel
              </button>
            )}
            {hasPermission('products', 'create') && (
              <button
                type="button"
                onClick={openCreate}
                className="inline-flex items-center gap-1.5 erp-gradient-navy text-white rounded-xl px-4 py-1.5 text-xs font-semibold cursor-pointer"
              >
                <Plus className="h-4 w-4" /> Add Product
              </button>
            )}
          </div>
        )}
      </div>

      {tab === 'products' && (
        <DataTable data={products} columns={columns} loading={loading} page={page} total={total} onPageChange={setPage} />
      )}

      {tab === 'categories' && (
        <div className="grid lg:grid-cols-12 gap-6">
          <form onSubmit={handleAddCategory} className="lg:col-span-4 erp-card p-5 space-y-3 h-fit">
            <h3 className="font-bold text-sm">Add Category</h3>
            <input value={catCode} onChange={(e) => setCatCode(e.target.value)} placeholder="Code (e.g. ELEC)" className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            <input value={catName} onChange={(e) => setCatName(e.target.value)} placeholder="Category Name" className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            <button type="submit" className="w-full erp-gradient-navy text-white py-2 rounded-xl text-sm font-semibold cursor-pointer">Save Category</button>
          </form>
          <div className="lg:col-span-8 erp-card p-5">
            <h3 className="font-bold text-sm mb-3">Categories ({categories.length})</h3>
            <div className="divide-y divide-slate-100 dark:divide-slate-800">
              {categories.map((c) => (
                <div key={c.id} className="py-2.5 flex items-center justify-between text-sm">
                  <span><strong>{c.name}</strong> <span className="text-xs text-slate-400">({c.code})</span></span>
                  {hasPermission('products', 'delete') && (
                    <button
                      type="button"
                      onClick={async () => {
                        await productService.deleteCategory(c.id);
                        loadMetadata();
                      }}
                      className="text-rose-600 text-xs hover:underline cursor-pointer"
                    >
                      Remove
                    </button>
                  )}
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {tab === 'units' && (
        <div className="grid lg:grid-cols-12 gap-6">
          <form onSubmit={handleAddUnit} className="lg:col-span-4 erp-card p-5 space-y-3 h-fit">
            <h3 className="font-bold text-sm">Add Unit of Measurement</h3>
            <input value={unitName} onChange={(e) => setUnitName(e.target.value)} placeholder="Name (e.g. Cartons)" className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            <input value={unitShort} onChange={(e) => setUnitShort(e.target.value)} placeholder="Short Code (e.g. CTN)" className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            <button type="submit" className="w-full erp-gradient-navy text-white py-2 rounded-xl text-sm font-semibold cursor-pointer">Save Unit</button>
          </form>
          <div className="lg:col-span-8 erp-card p-5 grid sm:grid-cols-3 gap-3">
            {units.map((u) => (
              <div key={u.id} className="rounded-xl border border-slate-200 dark:border-slate-800 p-3">
                <p className="font-bold text-sm">{u.name}</p>
                <p className="text-xs text-slate-500">Short: {u.short_name}</p>
              </div>
            ))}
          </div>
        </div>
      )}

      <Modal open={modalOpen} onClose={() => setModalOpen(false)} title={editing ? `Edit ${editing.name}` : 'Add Product'} size="xl">
        <form onSubmit={form.handleSubmit(onSubmitProduct)} className="grid sm:grid-cols-3 gap-3.5">
          <div>
            <label className="block text-xs font-semibold mb-1">Product Name *</label>
            <input {...form.register('name')} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            {form.formState.errors.name && <p className="text-xs text-rose-600 mt-0.5">{form.formState.errors.name.message}</p>}
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">SKU *</label>
            <input {...form.register('sku')} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">Barcode (Auto if blank)</label>
            <input {...form.register('barcode')} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">Category</label>
            <select {...form.register('category_id')} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm">
              <option value="">Uncategorized</option>
              {categories.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </select>
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">Unit</label>
            <select {...form.register('unit_id')} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm">
              <option value="">Select Unit</option>
              {units.map((u) => <option key={u.id} value={u.id}>{u.name} ({u.short_name})</option>)}
            </select>
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">Default Warehouse</label>
            <select {...form.register('default_warehouse_id')} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm">
              {warehouses.map((w) => <option key={w.id} value={w.id}>{w.name}</option>)}
            </select>
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">Brand</label>
            <input {...form.register('brand')} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">HSN / SAC Code</label>
            <input {...form.register('hsn_sac_code')} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">GST Rate (%)</label>
            <input type="number" step="0.01" {...form.register('gst_rate')} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">Purchase Price</label>
            <input type="number" step="0.01" {...form.register('purchase_price')} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">Selling Price</label>
            <input type="number" step="0.01" {...form.register('selling_price')} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">Min Stock Level</label>
            <input type="number" step="0.01" {...form.register('min_stock_level')} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          {!editing && (
            <div>
              <label className="block text-xs font-semibold mb-1">Opening Stock</label>
              <input type="number" step="0.01" {...form.register('opening_stock')} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            </div>
          )}
          <div className="sm:col-span-2 flex items-center gap-6 pt-5">
            <label className="inline-flex items-center gap-2 text-xs font-medium cursor-pointer">
              <input type="checkbox" {...form.register('track_batch')} /> Track Batch Numbers
            </label>
            <label className="inline-flex items-center gap-2 text-xs font-medium cursor-pointer">
              <input type="checkbox" {...form.register('track_expiry')} /> Track Expiry Dates
            </label>
          </div>
          <div className="sm:col-span-3">
            <label className="block text-xs font-semibold mb-1">Description</label>
            <textarea rows={2} {...form.register('description')} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          <div className="sm:col-span-3 flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setModalOpen(false)} className="rounded-xl border border-slate-300 px-4 py-2 text-sm cursor-pointer">Cancel</button>
            <button type="submit" className="erp-gradient-navy text-white rounded-xl px-5 py-2 text-sm font-semibold cursor-pointer">
              {editing ? 'Update Product' : 'Create Product'}
            </button>
          </div>
        </form>
      </Modal>

      <Modal
        open={Boolean(barcodePreview)}
        onClose={() => setBarcodePreview(null)}
        title={`Barcode Label — ${barcodePreview?.product?.name || ''}`}
        subtitle={`SKU: ${barcodePreview?.product?.sku || ''} · Code: ${barcodePreview?.product?.barcode || ''}`}
        size="md"
      >
        {barcodePreview?.svg && (
          <div
            className="bg-white p-6 rounded-xl border border-slate-200 flex justify-center"
            dangerouslySetInnerHTML={{ __html: barcodePreview.svg }}
          />
        )}
      </Modal>

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        onClose={() => setDeleteTarget(null)}
        onConfirm={handleDelete}
        title="Delete Product"
        message={`Remove "${deleteTarget?.name}" from active catalog?`}
      />
    </div>
  );
}
