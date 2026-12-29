import { useCallback, useEffect, useState } from 'react';
import dayjs from 'dayjs';
import toast from 'react-hot-toast';
import {
  Award,
  Building,
  CalendarCheck,
  CalendarOff,
  CheckCircle2,
  Download,
  Edit3,
  Plus,
  Search,
  Trash2,
  Users,
  XCircle,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';

import { hrService } from '@/services/hrService';
import { extractErrorMessage } from '@/services/apiClient';
import { useAuthStore } from '@/store/authStore';
import Modal from '@/components/common/Modal';

const emptyEmp = () => ({
  employee_code: '',
  full_name: '',
  email: '',
  contact_number: '',
  department_id: '',
  designation_id: '',
  shift_id: '',
  joining_date: dayjs().format('YYYY-MM-DD'),
  salary: '0',
  employment_status: 'ACTIVE',
  address: '',
  bank_account_no: '',
  ifsc_code: '',
  pan_number: '',
});

export default function EmployeesPage() {
  const { activeCompany, hasPermission } = useAuthStore();
  const symbol = activeCompany?.currency_symbol || '₹';

  const [tab, setTab] = useState('employees');
  const [search, setSearch] = useState('');
  const [deptFilter, setDeptFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');

  const [employees, setEmployees] = useState([]);
  const [departments, setDepartments] = useState([]);
  const [designations, setDesignations] = useState([]);
  const [shifts, setShifts] = useState([]);
  const [attendance, setAttendance] = useState([]);
  const [leaves, setLeaves] = useState([]);
  const [performances, setPerformances] = useState([]);
  const [hrReports, setHrReports] = useState(null);

  const [empModalOpen, setEmpModalOpen] = useState(false);
  const [editingEmpId, setEditingEmpId] = useState(null);
  const [empForm, setEmpForm] = useState(emptyEmp());

  const [attModalOpen, setAttModalOpen] = useState(false);
  const [attForm, setAttForm] = useState({
    employee_id: '',
    attendance_date: dayjs().format('YYYY-MM-DD'),
    status: 'PRESENT',
    overtime_hours: '0',
    notes: '',
  });

  const [leaveModalOpen, setLeaveModalOpen] = useState(false);
  const [leaveForm, setLeaveForm] = useState({
    employee_id: '',
    leave_type: 'CASUAL',
    start_date: dayjs().format('YYYY-MM-DD'),
    end_date: dayjs().format('YYYY-MM-DD'),
    reason: '',
  });

  const [deptForm, setDeptForm] = useState({ code: '', name: '' });
  const [desigForm, setDesigForm] = useState({ title: '', department_id: '', grade: '' });
  const [shiftForm, setShiftForm] = useState({
    name: '',
    start_time: '09:30:00',
    end_time: '18:30:00',
    working_hours: '8.00',
  });
  const [perfForm, setPerfForm] = useState({
    employee_id: '',
    review_period: `Q${Math.ceil((dayjs().month() + 1) / 3)} ${dayjs().year()}`,
    rating: '4.5',
    kpi_score: '90',
    comments: '',
  });

  const loadData = useCallback(async () => {
    try {
      const [emps, depts, desigs, shs] = await Promise.all([
        hrService.listEmployees({
          search: search || undefined,
          department_id: deptFilter || undefined,
          employment_status: statusFilter || undefined,
        }),
        hrService.listDepartments(),
        hrService.listDesignations(),
        hrService.listShifts(),
      ]);
      setEmployees(emps || []);
      setDepartments(depts || []);
      setDesignations(desigs || []);
      setShifts(shs || []);

      if (tab === 'attendance') {
        setAttendance((await hrService.listAttendance()) || []);
      } else if (tab === 'leaves') {
        setLeaves((await hrService.listLeaves()) || []);
      } else if (tab === 'performance') {
        const [perfRows, rep] = await Promise.all([
          hrService.listPerformance(),
          hrService.getHrReports(dayjs().month() + 1, dayjs().year()),
        ]);
        setPerformances(perfRows || []);
        setHrReports(rep || null);
      }
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  }, [tab, search, deptFilter, statusFilter, activeCompany?.id]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleSaveEmployee = async (e) => {
    e.preventDefault();
    try {
      const payload = {
        ...empForm,
        employee_code: empForm.employee_code || null,
        email: empForm.email || null,
        department_id: empForm.department_id ? Number(empForm.department_id) : null,
        designation_id: empForm.designation_id ? Number(empForm.designation_id) : null,
        shift_id: empForm.shift_id ? Number(empForm.shift_id) : null,
        salary: Number(empForm.salary || 0),
      };
      if (editingEmpId) {
        await hrService.updateEmployee(editingEmpId, payload);
        toast.success('Employee updated');
      } else {
        await hrService.createEmployee(payload);
        toast.success('Employee created');
      }
      setEmpModalOpen(false);
      loadData();
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  const handleMarkAttendance = async (e) => {
    e.preventDefault();
    try {
      await hrService.markAttendance({
        ...attForm,
        employee_id: Number(attForm.employee_id),
        overtime_hours: Number(attForm.overtime_hours || 0),
      });
      toast.success('Attendance recorded');
      setAttModalOpen(false);
      loadData();
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  const handleSubmitLeave = async (e) => {
    e.preventDefault();
    try {
      await hrService.createLeave({
        ...leaveForm,
        employee_id: Number(leaveForm.employee_id),
      });
      toast.success('Leave request submitted');
      setLeaveModalOpen(false);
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
            { id: 'employees', label: 'Employees', icon: Users },
            { id: 'attendance', label: 'Attendance', icon: CalendarCheck },
            { id: 'leaves', label: 'Leave Requests', icon: CalendarOff },
            { id: 'org', label: 'Org & Shifts', icon: Building },
            { id: 'performance', label: 'Performance & Reports', icon: Award },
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

        <div className="flex flex-wrap items-center gap-2">
          {hasPermission('employees', 'export') && (
            <button
              type="button"
              onClick={() => hrService.exportEmployeesExcel()}
              className="inline-flex items-center gap-1 rounded-xl border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-xs font-semibold cursor-pointer"
            >
              <Download className="h-3.5 w-3.5" /> Export Excel
            </button>
          )}
          {hasPermission('employees', 'create') && tab === 'employees' && (
            <button
              type="button"
              onClick={() => {
                setEditingEmpId(null);
                setEmpForm(emptyEmp());
                setEmpModalOpen(true);
              }}
              className="inline-flex items-center gap-1 erp-gradient-navy text-white rounded-xl px-4 py-1.5 text-xs font-semibold cursor-pointer"
            >
              <Plus className="h-3.5 w-3.5" /> Add Employee
            </button>
          )}
          {hasPermission('employees', 'create') && tab === 'attendance' && (
            <button
              type="button"
              onClick={() => {
                setAttForm({
                  employee_id: employees[0]?.id ? String(employees[0].id) : '',
                  attendance_date: dayjs().format('YYYY-MM-DD'),
                  status: 'PRESENT',
                  overtime_hours: '0',
                  notes: '',
                });
                setAttModalOpen(true);
              }}
              className="inline-flex items-center gap-1 erp-gradient-navy text-white rounded-xl px-4 py-1.5 text-xs font-semibold cursor-pointer"
            >
              <Plus className="h-3.5 w-3.5" /> Mark Attendance
            </button>
          )}
          {hasPermission('employees', 'create') && tab === 'leaves' && (
            <button
              type="button"
              onClick={() => {
                setLeaveForm({
                  employee_id: employees[0]?.id ? String(employees[0].id) : '',
                  leave_type: 'CASUAL',
                  start_date: dayjs().format('YYYY-MM-DD'),
                  end_date: dayjs().format('YYYY-MM-DD'),
                  reason: '',
                });
                setLeaveModalOpen(true);
              }}
              className="inline-flex items-center gap-1 erp-gradient-navy text-white rounded-xl px-4 py-1.5 text-xs font-semibold cursor-pointer"
            >
              <Plus className="h-3.5 w-3.5" /> Apply Leave
            </button>
          )}
        </div>
      </div>

      {tab === 'employees' && (
        <div className="space-y-3">
          <div className="erp-card p-3 flex flex-wrap gap-2 items-center">
            <div className="relative flex-1 min-w-56">
              <Search className="h-4 w-4 absolute left-3 top-2.5 text-slate-400" />
              <input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search code, name, email, or phone..."
                className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 pl-9 pr-3 py-1.5 text-xs"
              />
            </div>
            <select value={deptFilter} onChange={(e) => setDeptFilter(e.target.value)} className="rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-1.5 text-xs">
              <option value="">All Departments</option>
              {departments.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
            </select>
            <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-1.5 text-xs">
              <option value="">All Status</option>
              <option value="ACTIVE">Active</option>
              <option value="PROBATION">Probation</option>
              <option value="ON_LEAVE">On Leave</option>
              <option value="RESIGNED">Resigned</option>
            </select>
          </div>

          <div className="erp-card overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 dark:bg-slate-800/70 text-xs uppercase text-slate-500 border-b border-slate-200 dark:border-slate-800">
                <tr>
                  <th className="px-4 py-3">Code</th>
                  <th className="px-4 py-3">Employee</th>
                  <th className="px-4 py-3">Department / Role</th>
                  <th className="px-4 py-3">Joined</th>
                  <th className="px-4 py-3 text-right">Monthly Salary</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {employees.map((emp) => (
                  <tr key={emp.id}>
                    <td className="px-4 py-3 font-mono text-xs font-bold">{emp.employee_code}</td>
                    <td className="px-4 py-3">
                      <div className="font-semibold">{emp.full_name}</div>
                      <div className="text-xs text-slate-500">{emp.email || emp.contact_number || '—'}</div>
                    </td>
                    <td className="px-4 py-3 text-xs">{emp.department_name || 'Unassigned'} · {emp.designation_title || '—'}</td>
                    <td className="px-4 py-3 text-xs">{emp.joining_date}</td>
                    <td className="px-4 py-3 text-right font-bold">{symbol}{Number(emp.salary).toFixed(2)}</td>
                    <td className="px-4 py-3"><span className="rounded-full bg-slate-100 dark:bg-slate-800 px-2.5 py-0.5 text-xs font-semibold">{emp.employment_status}</span></td>
                    <td className="px-4 py-3 flex gap-1.5">
                      {hasPermission('employees', 'edit') && (
                        <button
                          type="button"
                          onClick={() => {
                            setEditingEmpId(emp.id);
                            setEmpForm({
                              employee_code: emp.employee_code || '',
                              full_name: emp.full_name || '',
                              email: emp.email || '',
                              contact_number: emp.contact_number || '',
                              department_id: emp.department_id ? String(emp.department_id) : '',
                              designation_id: emp.designation_id ? String(emp.designation_id) : '',
                              shift_id: emp.shift_id ? String(emp.shift_id) : '',
                              joining_date: emp.joining_date,
                              salary: String(emp.salary ?? 0),
                              employment_status: emp.employment_status || 'ACTIVE',
                              address: emp.address || '',
                              bank_account_no: emp.bank_account_no || '',
                              ifsc_code: emp.ifsc_code || '',
                              pan_number: emp.pan_number || '',
                            });
                            setEmpModalOpen(true);
                          }}
                          className="rounded-lg border border-slate-200 dark:border-slate-700 p-1.5 text-slate-500 hover:text-blue-600 cursor-pointer"
                        >
                          <Edit3 className="h-3.5 w-3.5" />
                        </button>
                      )}
                      {hasPermission('employees', 'delete') && (
                        <button
                          type="button"
                          onClick={async () => {
                            await hrService.deleteEmployee(emp.id);
                            toast.success('Employee deleted');
                            loadData();
                          }}
                          className="rounded-lg border border-slate-200 dark:border-slate-700 p-1.5 text-slate-500 hover:text-rose-600 cursor-pointer"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
                {employees.length === 0 && (
                  <tr>
                    <td colSpan={7} className="px-4 py-8 text-center text-sm text-slate-400">No employees found.</td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {tab === 'attendance' && (
        <div className="erp-card overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 dark:bg-slate-800/70 text-xs uppercase text-slate-500 border-b border-slate-200 dark:border-slate-800">
              <tr>
                <th className="px-4 py-3">Date</th>
                <th className="px-4 py-3">Employee</th>
                <th className="px-4 py-3">Shift</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3 text-right">Overtime (Hrs)</th>
                <th className="px-4 py-3">Notes</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {attendance.map((a) => (
                <tr key={a.id}>
                  <td className="px-4 py-3">{a.attendance_date}</td>
                  <td className="px-4 py-3 font-semibold">{a.employee_code} · {a.employee_name}</td>
                  <td className="px-4 py-3 text-xs">{a.shift_name || 'Default'}</td>
                  <td className="px-4 py-3"><span className="rounded-full bg-slate-100 dark:bg-slate-800 px-2.5 py-0.5 text-xs font-semibold">{a.status}</span></td>
                  <td className="px-4 py-3 text-right font-mono">{Number(a.overtime_hours).toFixed(2)}</td>
                  <td className="px-4 py-3 text-xs text-slate-500">{a.notes || '—'}</td>
                </tr>
              ))}
              {attendance.length === 0 && (
                <tr><td colSpan={6} className="px-4 py-8 text-center text-sm text-slate-400">No attendance logs yet.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      )}

      {tab === 'leaves' && (
        <div className="erp-card overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 dark:bg-slate-800/70 text-xs uppercase text-slate-500 border-b border-slate-200 dark:border-slate-800">
              <tr>
                <th className="px-4 py-3">Employee</th>
                <th className="px-4 py-3">Type</th>
                <th className="px-4 py-3">Period</th>
                <th className="px-4 py-3 text-right">Days</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {leaves.map((lv) => (
                <tr key={lv.id}>
                  <td className="px-4 py-3 font-semibold">{lv.employee_code} · {lv.employee_name}</td>
                  <td className="px-4 py-3 text-xs">{lv.leave_type}</td>
                  <td className="px-4 py-3 text-xs">{lv.start_date} → {lv.end_date}</td>
                  <td className="px-4 py-3 text-right font-bold">{lv.days_count}</td>
                  <td className="px-4 py-3"><span className="rounded-full bg-slate-100 dark:bg-slate-800 px-2.5 py-0.5 text-xs font-semibold">{lv.status}</span></td>
                  <td className="px-4 py-3 flex gap-1.5">
                    {lv.status === 'PENDING' && hasPermission('employees', 'approve') && (
                      <>
                        <button
                          type="button"
                          onClick={async () => {
                            await hrService.decideLeave(lv.id, true);
                            toast.success('Leave approved');
                            loadData();
                          }}
                          className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 text-white px-2.5 py-1 text-xs font-semibold cursor-pointer"
                        >
                          <CheckCircle2 className="h-3.5 w-3.5" /> Approve
                        </button>
                        <button
                          type="button"
                          onClick={async () => {
                            await hrService.decideLeave(lv.id, false, 'Declined by manager');
                            toast.success('Leave rejected');
                            loadData();
                          }}
                          className="inline-flex items-center gap-1 rounded-lg bg-rose-600 text-white px-2.5 py-1 text-xs font-semibold cursor-pointer"
                        >
                          <XCircle className="h-3.5 w-3.5" /> Reject
                        </button>
                      </>
                    )}
                  </td>
                </tr>
              ))}
              {leaves.length === 0 && (
                <tr><td colSpan={6} className="px-4 py-8 text-center text-sm text-slate-400">No leave requests yet.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      )}

      {tab === 'org' && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          <div className="erp-card p-5 space-y-3">
            <h3 className="font-bold text-sm">Departments</h3>
            {hasPermission('employees', 'create') && (
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  await hrService.createDepartment(deptForm);
                  setDeptForm({ code: '', name: '' });
                  toast.success('Department added');
                  loadData();
                }}
                className="flex gap-2"
              >
                <input required placeholder="Code" value={deptForm.code} onChange={(e) => setDeptForm({ ...deptForm, code: e.target.value })} className="w-24 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-2.5 py-1.5 text-xs" />
                <input required placeholder="Name" value={deptForm.name} onChange={(e) => setDeptForm({ ...deptForm, name: e.target.value })} className="flex-1 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-2.5 py-1.5 text-xs" />
                <button type="submit" className="erp-gradient-navy text-white rounded-xl px-3 py-1.5 text-xs font-semibold cursor-pointer">Add</button>
              </form>
            )}
            <div className="space-y-1.5 text-xs">
              {departments.map((d) => (
                <div key={d.id} className="flex justify-between rounded-lg bg-slate-50 dark:bg-slate-800/60 px-3 py-2">
                  <span><strong className="font-mono">{d.code}</strong> · {d.name}</span>
                </div>
              ))}
            </div>
          </div>

          <div className="erp-card p-5 space-y-3">
            <h3 className="font-bold text-sm">Designations</h3>
            {hasPermission('employees', 'create') && (
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  await hrService.createDesignation({
                    ...desigForm,
                    department_id: desigForm.department_id ? Number(desigForm.department_id) : null,
                  });
                  setDesigForm({ title: '', department_id: '', grade: '' });
                  toast.success('Designation added');
                  loadData();
                }}
                className="space-y-2"
              >
                <input required placeholder="Title (e.g. Sales Lead)" value={desigForm.title} onChange={(e) => setDesigForm({ ...desigForm, title: e.target.value })} className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-2.5 py-1.5 text-xs" />
                <div className="flex gap-2">
                  <select value={desigForm.department_id} onChange={(e) => setDesigForm({ ...desigForm, department_id: e.target.value })} className="flex-1 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-2.5 py-1.5 text-xs">
                    <option value="">Any Department</option>
                    {departments.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
                  </select>
                  <button type="submit" className="erp-gradient-navy text-white rounded-xl px-3 py-1.5 text-xs font-semibold cursor-pointer">Add</button>
                </div>
              </form>
            )}
            <div className="space-y-1.5 text-xs">
              {designations.map((g) => (
                <div key={g.id} className="rounded-lg bg-slate-50 dark:bg-slate-800/60 px-3 py-2 font-semibold">{g.title}</div>
              ))}
            </div>
          </div>

          <div className="erp-card p-5 space-y-3">
            <h3 className="font-bold text-sm">Work Shifts</h3>
            {hasPermission('employees', 'create') && (
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  await hrService.createShift({ ...shiftForm, working_hours: Number(shiftForm.working_hours) });
                  setShiftForm({ name: '', start_time: '09:30:00', end_time: '18:30:00', working_hours: '8.00' });
                  toast.success('Shift created');
                  loadData();
                }}
                className="space-y-2"
              >
                <input required placeholder="Shift Name" value={shiftForm.name} onChange={(e) => setShiftForm({ ...shiftForm, name: e.target.value })} className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-2.5 py-1.5 text-xs" />
                <div className="flex gap-2">
                  <input required placeholder="09:30:00" value={shiftForm.start_time} onChange={(e) => setShiftForm({ ...shiftForm, start_time: e.target.value })} className="w-1/2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-2.5 py-1.5 text-xs" />
                  <input required placeholder="18:30:00" value={shiftForm.end_time} onChange={(e) => setShiftForm({ ...shiftForm, end_time: e.target.value })} className="w-1/2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-2.5 py-1.5 text-xs" />
                </div>
                <button type="submit" className="w-full erp-gradient-navy text-white rounded-xl px-3 py-1.5 text-xs font-semibold cursor-pointer">Add Shift</button>
              </form>
            )}
            <div className="space-y-1.5 text-xs">
              {shifts.map((s) => (
                <div key={s.id} className="flex justify-between rounded-lg bg-slate-50 dark:bg-slate-800/60 px-3 py-2">
                  <span className="font-semibold">{s.name}</span>
                  <span className="font-mono text-slate-500">{s.start_time} - {s.end_time}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {tab === 'performance' && (
        <div className="space-y-4">
          {hrReports && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              <div className="erp-card p-5">
                <h3 className="font-bold text-sm mb-3">Headcount by Department</h3>
                <div className="h-56">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={hrReports.headcount_by_department}>
                      <CartesianGrid strokeDasharray="3 3" opacity={0.15} />
                      <XAxis dataKey="department" tick={{ fontSize: 11 }} />
                      <YAxis tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Bar dataKey="count" fill="#1e3a8a" radius={[6, 6, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
              <div className="erp-card p-5">
                <h3 className="font-bold text-sm mb-3">Add Performance Review</h3>
                <form
                  onSubmit={async (e) => {
                    e.preventDefault();
                    await hrService.createPerformance({
                      ...perfForm,
                      employee_id: Number(perfForm.employee_id),
                      rating: Number(perfForm.rating),
                      kpi_score: Number(perfForm.kpi_score),
                    });
                    toast.success('Performance review saved');
                    loadData();
                  }}
                  className="grid grid-cols-2 gap-2"
                >
                  <select required value={perfForm.employee_id} onChange={(e) => setPerfForm({ ...perfForm, employee_id: e.target.value })} className="col-span-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-1.5 text-xs">
                    <option value="">Select Employee</option>
                    {employees.map((em) => <option key={em.id} value={em.id}>{em.employee_code} · {em.full_name}</option>)}
                  </select>
                  <input required placeholder="Review Period" value={perfForm.review_period} onChange={(e) => setPerfForm({ ...perfForm, review_period: e.target.value })} className="rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-1.5 text-xs" />
                  <input required type="number" step="0.1" min="1" max="5" placeholder="Rating (1-5)" value={perfForm.rating} onChange={(e) => setPerfForm({ ...perfForm, rating: e.target.value })} className="rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-1.5 text-xs" />
                  <input required type="number" step="0.1" min="0" max="100" placeholder="KPI Score %" value={perfForm.kpi_score} onChange={(e) => setPerfForm({ ...perfForm, kpi_score: e.target.value })} className="rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-1.5 text-xs" />
                  <input placeholder="Comments" value={perfForm.comments} onChange={(e) => setPerfForm({ ...perfForm, comments: e.target.value })} className="rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-1.5 text-xs" />
                  <button type="submit" className="col-span-2 erp-gradient-navy text-white rounded-xl py-2 text-xs font-semibold cursor-pointer">Submit Appraisal</button>
                </form>
              </div>
            </div>
          )}

          <div className="erp-card overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 dark:bg-slate-800/70 text-xs uppercase text-slate-500 border-b border-slate-200 dark:border-slate-800">
                <tr>
                  <th className="px-4 py-3">Employee</th>
                  <th className="px-4 py-3">Period</th>
                  <th className="px-4 py-3 text-right">Rating</th>
                  <th className="px-4 py-3 text-right">KPI Score</th>
                  <th className="px-4 py-3">Comments</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {performances.map((p) => (
                  <tr key={p.id}>
                    <td className="px-4 py-3 font-semibold">{p.employee_code} · {p.employee_name}</td>
                    <td className="px-4 py-3">{p.review_period}</td>
                    <td className="px-4 py-3 text-right font-bold">{Number(p.rating).toFixed(2)} / 5</td>
                    <td className="px-4 py-3 text-right">{Number(p.kpi_score).toFixed(1)}%</td>
                    <td className="px-4 py-3 text-xs text-slate-500">{p.comments || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <Modal open={empModalOpen} onClose={() => setEmpModalOpen(false)} title={editingEmpId ? 'Edit Employee' : 'Add Employee'} maxWidth="max-w-2xl">
        <form onSubmit={handleSaveEmployee} className="grid grid-cols-1 md:grid-cols-2 gap-3">
          <div>
            <label className="text-xs font-semibold">Employee Code (blank = auto)</label>
            <input value={empForm.employee_code} onChange={(e) => setEmpForm({ ...empForm, employee_code: e.target.value })} className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="text-xs font-semibold">Full Name *</label>
            <input required value={empForm.full_name} onChange={(e) => setEmpForm({ ...empForm, full_name: e.target.value })} className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="text-xs font-semibold">Email</label>
            <input type="email" value={empForm.email} onChange={(e) => setEmpForm({ ...empForm, email: e.target.value })} className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="text-xs font-semibold">Contact Number</label>
            <input value={empForm.contact_number} onChange={(e) => setEmpForm({ ...empForm, contact_number: e.target.value })} className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="text-xs font-semibold">Department</label>
            <select value={empForm.department_id} onChange={(e) => setEmpForm({ ...empForm, department_id: e.target.value })} className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm">
              <option value="">Unassigned</option>
              {departments.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
            </select>
          </div>
          <div>
            <label className="text-xs font-semibold">Designation</label>
            <select value={empForm.designation_id} onChange={(e) => setEmpForm({ ...empForm, designation_id: e.target.value })} className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm">
              <option value="">None</option>
              {designations.map((g) => <option key={g.id} value={g.id}>{g.title}</option>)}
            </select>
          </div>
          <div>
            <label className="text-xs font-semibold">Joining Date *</label>
            <input required type="date" value={empForm.joining_date} onChange={(e) => setEmpForm({ ...empForm, joining_date: e.target.value })} className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="text-xs font-semibold">Base Monthly Salary ({symbol})</label>
            <input required type="number" step="0.01" min="0" value={empForm.salary} onChange={(e) => setEmpForm({ ...empForm, salary: e.target.value })} className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="text-xs font-semibold">Employment Status</label>
            <select value={empForm.employment_status} onChange={(e) => setEmpForm({ ...empForm, employment_status: e.target.value })} className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm">
              <option value="ACTIVE">ACTIVE</option>
              <option value="PROBATION">PROBATION</option>
              <option value="ON_LEAVE">ON_LEAVE</option>
              <option value="RESIGNED">RESIGNED</option>
            </select>
          </div>
          <div>
            <label className="text-xs font-semibold">Shift</label>
            <select value={empForm.shift_id} onChange={(e) => setEmpForm({ ...empForm, shift_id: e.target.value })} className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm">
              <option value="">Default</option>
              {shifts.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
            </select>
          </div>
          <div className="md:col-span-2 flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setEmpModalOpen(false)} className="rounded-xl border border-slate-300 dark:border-slate-700 px-4 py-2 text-xs font-semibold cursor-pointer">Cancel</button>
            <button type="submit" className="erp-gradient-navy text-white rounded-xl px-5 py-2 text-xs font-semibold cursor-pointer">Save Employee</button>
          </div>
        </form>
      </Modal>

      <Modal open={attModalOpen} onClose={() => setAttModalOpen(false)} title="Mark Attendance">
        <form onSubmit={handleMarkAttendance} className="space-y-3">
          <select required value={attForm.employee_id} onChange={(e) => setAttForm({ ...attForm, employee_id: e.target.value })} className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm">
            <option value="">Select Employee</option>
            {employees.map((em) => <option key={em.id} value={em.id}>{em.employee_code} · {em.full_name}</option>)}
          </select>
          <div className="grid grid-cols-2 gap-3">
            <input required type="date" value={attForm.attendance_date} onChange={(e) => setAttForm({ ...attForm, attendance_date: e.target.value })} className="rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            <select value={attForm.status} onChange={(e) => setAttForm({ ...attForm, status: e.target.value })} className="rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm">
              <option value="PRESENT">PRESENT</option>
              <option value="ABSENT">ABSENT</option>
              <option value="HALF_DAY">HALF_DAY</option>
              <option value="ON_LEAVE">ON_LEAVE</option>
            </select>
          </div>
          <input type="number" step="0.5" min="0" placeholder="Overtime Hours" value={attForm.overtime_hours} onChange={(e) => setAttForm({ ...attForm, overtime_hours: e.target.value })} className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setAttModalOpen(false)} className="rounded-xl border border-slate-300 dark:border-slate-700 px-4 py-2 text-xs font-semibold cursor-pointer">Cancel</button>
            <button type="submit" className="erp-gradient-navy text-white rounded-xl px-5 py-2 text-xs font-semibold cursor-pointer">Save Attendance</button>
          </div>
        </form>
      </Modal>

      <Modal open={leaveModalOpen} onClose={() => setLeaveModalOpen(false)} title="Apply Leave Request">
        <form onSubmit={handleSubmitLeave} className="space-y-3">
          <select required value={leaveForm.employee_id} onChange={(e) => setLeaveForm({ ...leaveForm, employee_id: e.target.value })} className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm">
            <option value="">Select Employee</option>
            {employees.map((em) => <option key={em.id} value={em.id}>{em.employee_code} · {em.full_name}</option>)}
          </select>
          <select value={leaveForm.leave_type} onChange={(e) => setLeaveForm({ ...leaveForm, leave_type: e.target.value })} className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm">
            <option value="CASUAL">CASUAL</option>
            <option value="SICK">SICK</option>
            <option value="EARNED">EARNED</option>
            <option value="UNPAID">UNPAID</option>
          </select>
          <div className="grid grid-cols-2 gap-3">
            <input required type="date" value={leaveForm.start_date} onChange={(e) => setLeaveForm({ ...leaveForm, start_date: e.target.value })} className="rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            <input required type="date" value={leaveForm.end_date} onChange={(e) => setLeaveForm({ ...leaveForm, end_date: e.target.value })} className="rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          <input placeholder="Reason" value={leaveForm.reason} onChange={(e) => setLeaveForm({ ...leaveForm, reason: e.target.value })} className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setLeaveModalOpen(false)} className="rounded-xl border border-slate-300 dark:border-slate-700 px-4 py-2 text-xs font-semibold cursor-pointer">Cancel</button>
            <button type="submit" className="erp-gradient-navy text-white rounded-xl px-5 py-2 text-xs font-semibold cursor-pointer">Submit Request</button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
