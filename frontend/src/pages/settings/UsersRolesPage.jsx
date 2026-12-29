import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  flexRender,
  getCoreRowModel,
  getSortedRowModel,
  useReactTable,
} from '@tanstack/react-table';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import toast from 'react-hot-toast';
import { ArrowUpDown, Plus, Search, Shield, ToggleLeft, ToggleRight, X } from 'lucide-react';

import { userAdminService } from '@/services/authService';
import { extractErrorMessage } from '@/services/apiClient';
import { useAuthStore } from '@/store/authStore';
import { TableSkeleton } from '@/components/common/SkeletonLoader';

const createUserSchema = z.object({
  full_name: z.string().min(2, 'Full name required'),
  username: z.string().min(3, 'Min 3 characters').regex(/^[a-zA-Z0-9_.-]+$/),
  email: z.string().email('Valid email required'),
  password: z.string().min(8, 'Min 8 characters'),
  role_slug: z.string().min(1, 'Select a role'),
});

export default function UsersRolesPage() {
  const hasPermission = useAuthStore((s) => s.hasPermission);
  const currentUser = useAuthStore((s) => s.user);

  const [users, setUsers] = useState([]);
  const [roles, setRoles] = useState([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [sorting, setSorting] = useState([]);
  const [modalOpen, setModalOpen] = useState(false);

  const form = useForm({
    resolver: zodResolver(createUserSchema),
    defaultValues: { role_slug: 'viewer' },
  });

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [usersRes, rolesRes] = await Promise.all([
        userAdminService.listUsers({ search: search || undefined, page_size: 50 }),
        hasPermission('roles', 'view') ? userAdminService.listRoles() : Promise.resolve([]),
      ]);
      setUsers(usersRes.items || []);
      setRoles(rolesRes || []);
    } catch (err) {
      toast.error(extractErrorMessage(err, 'Failed to load users and roles'));
    } finally {
      setLoading(false);
    }
  }, [search, hasPermission]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleToggleStatus = useCallback(
    async (userRow) => {
      try {
        await userAdminService.toggleStatus(userRow.id, !userRow.is_active);
        toast.success(`User ${userRow.is_active ? 'deactivated' : 'activated'}`);
        loadData();
      } catch (err) {
        toast.error(extractErrorMessage(err));
      }
    },
    [loadData]
  );

  const columns = useMemo(
    () => [
      {
        accessorKey: 'full_name',
        header: 'User',
        cell: ({ row }) => (
          <div>
            <p className="font-semibold text-slate-900 dark:text-white">{row.original.full_name}</p>
            <p className="text-xs text-slate-500">{row.original.email}</p>
          </div>
        ),
      },
      {
        accessorKey: 'username',
        header: 'Username',
      },
      {
        accessorKey: 'roles',
        header: 'Assigned Roles',
        cell: ({ row }) => (
          <div className="flex flex-wrap gap-1">
            {row.original.roles.map((r) => (
              <span
                key={r}
                className="rounded-full bg-blue-50 dark:bg-blue-950/60 px-2.5 py-0.5 text-xs font-semibold text-blue-700 dark:text-blue-300"
              >
                {r}
              </span>
            ))}
          </div>
        ),
      },
      {
        accessorKey: 'is_active',
        header: 'Status',
        cell: ({ row }) => (
          <span
            className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
              row.original.is_active
                ? 'bg-emerald-50 text-emerald-700 dark:bg-emerald-950/50 dark:text-emerald-300'
                : 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-400'
            }`}
          >
            {row.original.is_active ? 'Active' : 'Inactive'}
          </span>
        ),
      },
      {
        id: 'actions',
        header: 'Actions',
        cell: ({ row }) => {
          const disabled =
            !hasPermission('users', 'edit') || row.original.id === currentUser?.id;
          return (
            <button
              type="button"
              disabled={disabled}
              onClick={() => handleToggleStatus(row.original)}
              className="inline-flex items-center gap-1.5 text-xs font-semibold text-blue-700 dark:text-blue-400 disabled:opacity-40 cursor-pointer"
            >
              {row.original.is_active ? (
                <ToggleRight className="h-4 w-4 text-emerald-600" />
              ) : (
                <ToggleLeft className="h-4 w-4 text-slate-400" />
              )}
              <span>{row.original.is_active ? 'Deactivate' : 'Activate'}</span>
            </button>
          );
        },
      },
    ],
    [currentUser?.id, handleToggleStatus, hasPermission]
  );

  const table = useReactTable({
    data: users,
    columns,
    state: { sorting },
    onSortingChange: setSorting,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
  });

  const onCreateUser = async ({ role_slug, ...rest }) => {
    try {
      await userAdminService.createUser({ ...rest, role_slugs: [role_slug] });
      toast.success('User created');
      setModalOpen(false);
      form.reset({ role_slug: 'viewer' });
      loadData();
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  return (
    <div className="space-y-6">
      <div className="erp-card p-4 flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-3">
        <div className="relative flex-1 max-w-sm">
          <Search className="h-4 w-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search users by name, username, or email..."
            className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 pl-9 pr-3 py-2 text-sm"
          />
        </div>

        {hasPermission('users', 'create') && (
          <button
            type="button"
            onClick={() => setModalOpen(true)}
            className="inline-flex items-center justify-center gap-2 erp-gradient-navy text-white rounded-xl px-4 py-2 text-sm font-semibold cursor-pointer"
          >
            <Plus className="h-4 w-4" /> Add User
          </button>
        )}
      </div>

      {loading ? (
        <TableSkeleton rows={5} />
      ) : (
        <div className="erp-card overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 dark:bg-slate-800/70 border-b border-slate-200 dark:border-slate-800 text-xs uppercase text-slate-500">
                {table.getHeaderGroups().map((hg) => (
                  <tr key={hg.id}>
                    {hg.headers.map((header) => (
                      <th key={header.id} className="px-4 py-3 font-semibold">
                        <button
                          type="button"
                          onClick={header.column.getToggleSortingHandler()}
                          className="inline-flex items-center gap-1 cursor-pointer"
                        >
                          {flexRender(header.column.columnDef.header, header.getContext())}
                          <ArrowUpDown className="h-3 w-3 opacity-50" />
                        </button>
                      </th>
                    ))}
                  </tr>
                ))}
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {table.getRowModel().rows.map((row) => (
                  <tr key={row.id} className="hover:bg-slate-50/70 dark:hover:bg-slate-800/40">
                    {row.getVisibleCells().map((cell) => (
                      <td key={cell.id} className="px-4 py-3">
                        {flexRender(cell.column.columnDef.cell, cell.getContext())}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {roles.length > 0 && (
        <div className="erp-card p-6">
          <h2 className="text-base font-bold mb-4 flex items-center gap-2">
            <Shield className="h-4 w-4 text-blue-600" /> Standard RBAC Roles ({roles.length})
          </h2>
          <div className="grid sm:grid-cols-2 lg:grid-cols-5 gap-3">
            {roles.map((r) => (
              <div
                key={r.id}
                className="rounded-xl border border-slate-200 dark:border-slate-800 p-3.5 bg-slate-50/60 dark:bg-slate-800/40"
              >
                <p className="font-bold text-sm text-slate-900 dark:text-white">{r.name}</p>
                <p className="text-xs text-slate-500 mt-1 line-clamp-2">{r.description}</p>
                <p className="mt-2 text-[11px] font-semibold text-blue-700 dark:text-blue-400">
                  {r.permissions.length} permissions
                </p>
              </div>
            ))}
          </div>
        </div>
      )}

      {modalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-950/60 backdrop-blur-xs">
          <div className="erp-card w-full max-w-md p-6 shadow-2xl">
            <div className="flex items-center justify-between mb-4">
              <h3 className="text-lg font-bold">Create User</h3>
              <button type="button" onClick={() => setModalOpen(false)} className="text-slate-400 cursor-pointer">
                <X className="h-5 w-5" />
              </button>
            </div>
            <form onSubmit={form.handleSubmit(onCreateUser)} className="space-y-3.5">
              <input
                placeholder="Full Name"
                {...form.register('full_name')}
                className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm"
              />
              <input
                placeholder="Username"
                {...form.register('username')}
                className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm"
              />
              <input
                type="email"
                placeholder="Email"
                {...form.register('email')}
                className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm"
              />
              <input
                type="password"
                placeholder="Temporary Password (min 8 chars)"
                {...form.register('password')}
                className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm"
              />
              <select
                {...form.register('role_slug')}
                className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm"
              >
                {roles
                  .filter((r) => currentUser?.is_super_admin || r.slug !== 'super_admin')
                  .map((r) => (
                    <option key={r.slug} value={r.slug}>
                      {r.name}
                    </option>
                  ))}
              </select>
              <button
                type="submit"
                className="w-full erp-gradient-navy text-white py-2.5 rounded-xl text-sm font-semibold cursor-pointer"
              >
                Create User Account
              </button>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
