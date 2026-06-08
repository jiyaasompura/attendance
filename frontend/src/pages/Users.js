import { useEffect, useState } from "react";
import { api, formatApiErrorDetail } from "../lib/api";
import { Plus, Trash2, X, Shield, ShieldCheck } from "lucide-react";
import { toast, Toaster } from "sonner";
import { useAuth } from "../contexts/AuthContext";

export default function Users() {
  const { user: me } = useAuth();
  const [users, setUsers] = useState([]);
  const [employees, setEmployees] = useState([]);
  const [loading, setLoading] = useState(true);
  const [open, setOpen] = useState(false);
  const blank = { email: "", name: "", password: "", role: "manager", employee_id: "" };
  const [form, setForm] = useState(blank);

  const load = async () => {
    setLoading(true);
    try {
      const [u, e] = await Promise.all([api.get("/users"), api.get("/employees")]);
      setUsers(u.data);
      setEmployees(e.data);
    } catch (err) {
      toast.error(formatApiErrorDetail(err.response?.data?.detail));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const submit = async (e) => {
    e.preventDefault();
    try {
      await api.post("/users", { ...form, employee_id: form.employee_id || null });
      toast.success("Account created");
      setOpen(false);
      setForm(blank);
      load();
    } catch (err) {
      toast.error(formatApiErrorDetail(err.response?.data?.detail));
    }
  };

  const remove = async (u) => {
    if (!window.confirm(`Remove ${u.email}?`)) return;
    try {
      await api.delete(`/users/${u.id}`);
      toast.success("Removed");
      load();
    } catch (err) {
      toast.error(formatApiErrorDetail(err.response?.data?.detail));
    }
  };

  const changeRole = async (u, role) => {
    try {
      await api.patch(`/users/${u.id}`, { role });
      toast.success("Role updated");
      load();
    } catch (err) {
      toast.error(formatApiErrorDetail(err.response?.data?.detail));
    }
  };

  return (
    <div className="px-10 md:px-14 py-12">
      <Toaster richColors position="top-center" />
      <div className="flex items-end justify-between mb-10">
        <div>
          <p className="overline">Access control</p>
          <h1 className="font-display text-4xl md:text-5xl tracking-tighter font-light mt-2">
            Users
          </h1>
        </div>
        <button
          onClick={() => setOpen(true)}
          data-testid="user-add-btn"
          className="inline-flex items-center gap-2 rounded-full bg-[var(--primary)] hover:bg-[var(--primary-hover)] text-[var(--primary-fg)] px-5 py-2.5 text-sm transition"
        >
          <Plus size={14} strokeWidth={1.5} /> New account
        </button>
      </div>

      <div data-testid="user-table" className="bg-white border border-[var(--border)] rounded-2xl overflow-hidden">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-[var(--border)]">
              {["Name", "Email", "Role", ""].map((h) => (
                <th key={h} className="text-left px-6 py-4 overline">
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {loading && (
              <tr>
                <td colSpan="4" className="px-6 py-10 text-center text-[var(--muted)]">
                  Loading…
                </td>
              </tr>
            )}
            {users.map((u) => (
              <tr
                key={u.id}
                className="border-b border-[var(--border)] last:border-0 hover:bg-[var(--secondary)]/40"
                data-testid={`user-row-${u.id}`}
              >
                <td className="px-6 py-4 font-medium">
                  {u.name}
                  {u.id === me?.id && (
                    <span className="ml-2 text-[10px] uppercase tracking-widest text-[var(--muted)]">
                      You
                    </span>
                  )}
                </td>
                <td className="px-6 py-4 text-[var(--muted)]">{u.email}</td>
                <td className="px-6 py-4">
                  <select
                    disabled={u.id === me?.id}
                    value={u.role}
                    onChange={(e) => changeRole(u, e.target.value)}
                    data-testid={`user-role-${u.id}`}
                    className="bg-transparent border border-[var(--border)] rounded-full px-3 py-1 text-xs"
                  >
                    <option value="admin">Admin</option>
                    <option value="manager">Manager</option>
                    <option value="employee">Employee</option>
                  </select>
                </td>
                <td className="px-6 py-4 text-right">
                  <button
                    disabled={u.id === me?.id}
                    onClick={() => remove(u)}
                    data-testid={`user-delete-${u.id}`}
                    className="p-2 rounded-full hover:bg-white text-[var(--error)] disabled:opacity-30"
                  >
                    <Trash2 size={14} strokeWidth={1.5} />
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="mt-6 grid grid-cols-2 gap-4 text-sm text-[var(--muted)]">
        <div className="flex items-start gap-3">
          <ShieldCheck size={16} strokeWidth={1.5} className="text-[var(--primary)] mt-0.5" />
          <p>
            <span className="font-medium text-[var(--text)]">Admin</span> — full access including
            user management, settings and leave approvals.
          </p>
        </div>
        <div className="flex items-start gap-3">
          <Shield size={16} strokeWidth={1.5} className="text-[var(--muted)] mt-0.5" />
          <p>
            <span className="font-medium text-[var(--text)]">Manager</span> — employees, shifts,
            reports and submitting leave requests (admin approves).
          </p>
        </div>
      </div>

      {open && (
        <div className="fixed inset-0 bg-[var(--text)]/30 backdrop-blur-sm flex items-center justify-center z-50 p-4">
          <div className="bg-white rounded-2xl border border-[var(--border)] w-full max-w-md p-8">
            <div className="flex items-center justify-between mb-6">
              <h2 className="font-display text-2xl tracking-tight">New account</h2>
              <button onClick={() => setOpen(false)} aria-label="close">
                <X size={18} strokeWidth={1.5} />
              </button>
            </div>
            <form onSubmit={submit} className="space-y-5">
              <div>
                <label className="overline block mb-1">Name</label>
                <input
                  required
                  data-testid="user-form-name"
                  value={form.name}
                  onChange={(e) => setForm({ ...form, name: e.target.value })}
                  className="w-full bg-transparent border-b-2 border-[var(--border)] focus:border-[var(--primary)] outline-none py-2"
                />
              </div>
              <div>
                <label className="overline block mb-1">Email</label>
                <input
                  type="email"
                  required
                  data-testid="user-form-email"
                  value={form.email}
                  onChange={(e) => setForm({ ...form, email: e.target.value })}
                  className="w-full bg-transparent border-b-2 border-[var(--border)] focus:border-[var(--primary)] outline-none py-2"
                />
              </div>
              <div>
                <label className="overline block mb-1">Password</label>
                <input
                  type="password"
                  required
                  minLength={6}
                  data-testid="user-form-password"
                  value={form.password}
                  onChange={(e) => setForm({ ...form, password: e.target.value })}
                  className="w-full bg-transparent border-b-2 border-[var(--border)] focus:border-[var(--primary)] outline-none py-2"
                />
              </div>
              <div>
                <label className="overline block mb-1">Role</label>
                <select
                  data-testid="user-form-role"
                  value={form.role}
                  onChange={(e) => setForm({ ...form, role: e.target.value })}
                  className="w-full bg-transparent border-b-2 border-[var(--border)] focus:border-[var(--primary)] outline-none py-2"
                >
                  <option value="manager">Manager</option>
                  <option value="admin">Admin</option>
                  <option value="employee">Employee (self-service)</option>
                </select>
              </div>
              {form.role === "employee" && (
                <div>
                  <label className="overline block mb-1">Link to employee</label>
                  <select
                    required
                    data-testid="user-form-employee-link"
                    value={form.employee_id}
                    onChange={(e) => setForm({ ...form, employee_id: e.target.value })}
                    className="w-full bg-transparent border-b-2 border-[var(--border)] focus:border-[var(--primary)] outline-none py-2"
                  >
                    <option value="">Select employee…</option>
                    {employees.map((emp) => (
                      <option key={emp.id} value={emp.id}>
                        {emp.name} · {emp.role}
                      </option>
                    ))}
                  </select>
                </div>
              )}
              <button
                type="submit"
                data-testid="user-form-submit"
                className="w-full bg-[var(--primary)] hover:bg-[var(--primary-hover)] text-[var(--primary-fg)] rounded-full py-3 mt-4 transition"
              >
                Create account
              </button>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
