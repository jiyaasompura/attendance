import { useEffect, useState } from "react";
import { api, formatApiErrorDetail } from "../lib/api";
import { Plus, Fingerprint, Trash2, Pencil, X, Check } from "lucide-react";
import { toast, Toaster } from "sonner";

const ROLES = ["Doctor", "Nurse", "Receptionist", "Lab Tech", "Cleaner", "Admin"];

export default function Employees() {
  const [employees, setEmployees] = useState([]);
  const [shifts, setShifts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [formOpen, setFormOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [enrolling, setEnrolling] = useState(null);

  const blank = { name: "", role: "Nurse", email: "", phone: "", shift_id: "", weekly_hours_target: 40, hourly_rate: 0 };
  const [form, setForm] = useState(blank);

  const load = async () => {
    setLoading(true);
    try {
      const [e, s] = await Promise.all([api.get("/employees"), api.get("/shifts")]);
      setEmployees(e.data);
      setShifts(s.data);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const openAdd = () => {
    setEditing(null);
    setForm(blank);
    setFormOpen(true);
  };

  const openEdit = (emp) => {
    setEditing(emp);
    setForm({
      name: emp.name,
      role: emp.role,
      email: emp.email || "",
      phone: emp.phone || "",
      shift_id: emp.shift_id || "",
      weekly_hours_target: emp.weekly_hours_target ?? 40,
      hourly_rate: emp.hourly_rate ?? 0,
    });
    setFormOpen(true);
  };

  const submit = async (e) => {
    e.preventDefault();
    const payload = {
      ...form,
      email: form.email || null,
      phone: form.phone || null,
      shift_id: form.shift_id || null,
      weekly_hours_target: Number(form.weekly_hours_target) || 40,
      hourly_rate: Number(form.hourly_rate) || 0,
    };
    try {
      if (editing) {
        await api.patch(`/employees/${editing.id}`, payload);
        toast.success("Employee updated");
      } else {
        await api.post("/employees", payload);
        toast.success("Employee added");
      }
      setFormOpen(false);
      load();
    } catch (err) {
      toast.error(formatApiErrorDetail(err.response?.data?.detail));
    }
  };

  const remove = async (emp) => {
    if (!window.confirm(`Remove ${emp.name}? This will not delete past attendance.`)) return;
    try {
      await api.delete(`/employees/${emp.id}`);
      toast.success("Removed");
      load();
    } catch (err) {
      toast.error(formatApiErrorDetail(err.response?.data?.detail));
    }
  };

  const enroll = async (emp) => {
    setEnrolling(emp.id);
    try {
      // Simulated enrollment delay
      await new Promise((r) => setTimeout(r, 1400));
      await api.post(`/employees/${emp.id}/enroll-fingerprint`);
      toast.success(`${emp.name} enrolled`);
      load();
    } catch (err) {
      toast.error(formatApiErrorDetail(err.response?.data?.detail));
    } finally {
      setEnrolling(null);
    }
  };

  const reset = async (emp) => {
    try {
      await api.post(`/employees/${emp.id}/reset-fingerprint`);
      toast.success("Fingerprint reset");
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
          <p className="overline">Staff</p>
          <h1 className="font-display text-4xl md:text-5xl tracking-tighter font-light mt-2">
            Employees
          </h1>
        </div>
        <button
          onClick={openAdd}
          data-testid="emp-add-new-btn"
          className="inline-flex items-center gap-2 rounded-full bg-[var(--primary)] hover:bg-[var(--primary-hover)] text-[var(--primary-fg)] px-5 py-2.5 text-sm transition"
        >
          <Plus size={14} strokeWidth={1.5} /> New employee
        </button>
      </div>

      <div
        data-testid="emp-table"
        className="bg-white border border-[var(--border)] rounded-2xl overflow-hidden"
      >
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-[var(--border)]">
              {["Name", "Role", "Shift", "Fingerprint", "Status", ""].map((h) => (
                <th key={h} className="text-left px-6 py-4 overline">
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {loading && (
              <tr>
                <td colSpan="6" className="px-6 py-10 text-center text-[var(--muted)]">
                  Loading…
                </td>
              </tr>
            )}
            {!loading && employees.length === 0 && (
              <tr>
                <td colSpan="6" className="px-6 py-10 text-center text-[var(--muted)]">
                  No employees yet. Add your first staff member.
                </td>
              </tr>
            )}
            {employees.map((emp) => {
              const shift = shifts.find((s) => s.id === emp.shift_id);
              return (
                <tr
                  key={emp.id}
                  className="border-b border-[var(--border)] last:border-0 hover:bg-[var(--secondary)]/40"
                  data-testid={`emp-row-${emp.id}`}
                >
                  <td className="px-6 py-4">
                    <div className="font-medium">{emp.name}</div>
                    {emp.email && (
                      <div className="text-xs text-[var(--muted)]">{emp.email}</div>
                    )}
                  </td>
                  <td className="px-6 py-4">{emp.role}</td>
                  <td className="px-6 py-4 text-[var(--muted)]">
                    {shift ? `${shift.name} (${shift.start_time}-${shift.end_time})` : "—"}
                  </td>
                  <td className="px-6 py-4">
                    {emp.fingerprint_enrolled ? (
                      <span className="inline-flex items-center gap-1 text-xs px-3 py-1 rounded-full bg-[var(--success)]/20 text-[var(--text)]">
                        <Check size={12} /> Enrolled
                      </span>
                    ) : (
                      <span className="text-xs px-3 py-1 rounded-full bg-[var(--warning)]/30 text-[var(--text)]">
                        Pending
                      </span>
                    )}
                  </td>
                  <td className="px-6 py-4 capitalize text-[var(--muted)]">
                    {emp.status.replace("_", " ")}
                  </td>
                  <td className="px-6 py-4">
                    <div className="flex items-center justify-end gap-1">
                      {!emp.fingerprint_enrolled ? (
                        <button
                          data-testid={`emp-enroll-btn-${emp.id}`}
                          onClick={() => enroll(emp)}
                          disabled={enrolling === emp.id}
                          className="text-xs inline-flex items-center gap-1 px-3 py-2 rounded-full border border-[var(--border)] hover:bg-white transition"
                        >
                          <Fingerprint size={12} strokeWidth={1.5} />
                          {enrolling === emp.id ? "Scanning…" : "Enroll"}
                        </button>
                      ) : (
                        <button
                          data-testid={`emp-reset-btn-${emp.id}`}
                          onClick={() => reset(emp)}
                          className="text-xs px-3 py-2 rounded-full border border-[var(--border)] hover:bg-white transition"
                        >
                          Reset
                        </button>
                      )}
                      <button
                        onClick={() => openEdit(emp)}
                        data-testid={`emp-edit-btn-${emp.id}`}
                        className="p-2 rounded-full hover:bg-white"
                      >
                        <Pencil size={14} strokeWidth={1.5} />
                      </button>
                      <button
                        onClick={() => remove(emp)}
                        data-testid={`emp-delete-btn-${emp.id}`}
                        className="p-2 rounded-full hover:bg-white text-[var(--error)]"
                      >
                        <Trash2 size={14} strokeWidth={1.5} />
                      </button>
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {/* Modal */}
      {formOpen && (
        <div className="fixed inset-0 bg-[var(--text)]/30 backdrop-blur-sm flex items-center justify-center z-50 p-4">
          <div className="bg-white rounded-2xl border border-[var(--border)] w-full max-w-md p-8">
            <div className="flex items-center justify-between mb-6">
              <h2 className="font-display text-2xl tracking-tight">
                {editing ? "Edit employee" : "New employee"}
              </h2>
              <button onClick={() => setFormOpen(false)} aria-label="close">
                <X size={18} strokeWidth={1.5} />
              </button>
            </div>
            <form onSubmit={submit} className="space-y-5">
              <div>
                <label className="overline block mb-1">Name</label>
                <input
                  required
                  value={form.name}
                  onChange={(e) => setForm({ ...form, name: e.target.value })}
                  data-testid="emp-form-name"
                  className="w-full bg-transparent border-b-2 border-[var(--border)] focus:border-[var(--primary)] outline-none py-2"
                />
              </div>
              <div>
                <label className="overline block mb-1">Role</label>
                <select
                  value={form.role}
                  onChange={(e) => setForm({ ...form, role: e.target.value })}
                  data-testid="emp-form-role"
                  className="w-full bg-transparent border-b-2 border-[var(--border)] focus:border-[var(--primary)] outline-none py-2"
                >
                  {ROLES.map((r) => (
                    <option key={r}>{r}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="overline block mb-1">Email</label>
                <input
                  type="email"
                  value={form.email}
                  onChange={(e) => setForm({ ...form, email: e.target.value })}
                  data-testid="emp-form-email"
                  className="w-full bg-transparent border-b-2 border-[var(--border)] focus:border-[var(--primary)] outline-none py-2"
                />
              </div>
              <div>
                <label className="overline block mb-1">Phone</label>
                <input
                  value={form.phone}
                  onChange={(e) => setForm({ ...form, phone: e.target.value })}
                  data-testid="emp-form-phone"
                  className="w-full bg-transparent border-b-2 border-[var(--border)] focus:border-[var(--primary)] outline-none py-2"
                />
              </div>
              <div>
                <label className="overline block mb-1">Shift</label>
                <select
                  value={form.shift_id}
                  onChange={(e) => setForm({ ...form, shift_id: e.target.value })}
                  data-testid="emp-form-shift"
                  className="w-full bg-transparent border-b-2 border-[var(--border)] focus:border-[var(--primary)] outline-none py-2"
                >
                  <option value="">Unassigned</option>
                  {shifts.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.name} ({s.start_time}–{s.end_time})
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="overline block mb-1">Weekly hours target</label>
                <input
                  type="number"
                  min="0"
                  max="80"
                  value={form.weekly_hours_target}
                  onChange={(e) => setForm({ ...form, weekly_hours_target: e.target.value })}
                  data-testid="emp-form-target"
                  className="w-full bg-transparent border-b-2 border-[var(--border)] focus:border-[var(--primary)] outline-none py-2"
                />
              </div>
              <div>
                <label className="overline block mb-1">Hourly rate</label>
                <input
                  type="number"
                  min="0"
                  step="0.01"
                  value={form.hourly_rate}
                  onChange={(e) => setForm({ ...form, hourly_rate: e.target.value })}
                  data-testid="emp-form-rate"
                  className="w-full bg-transparent border-b-2 border-[var(--border)] focus:border-[var(--primary)] outline-none py-2"
                />
              </div>
              <button
                type="submit"
                data-testid="emp-form-submit"
                className="w-full bg-[var(--primary)] hover:bg-[var(--primary-hover)] text-[var(--primary-fg)] rounded-full py-3 mt-4 transition"
              >
                {editing ? "Save changes" : "Add employee"}
              </button>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
