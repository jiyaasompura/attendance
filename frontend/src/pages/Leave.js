import { useEffect, useMemo, useState } from "react";
import { api, formatApiErrorDetail } from "../lib/api";
import { Plus, X, Check, Ban, Trash2 } from "lucide-react";
import { toast, Toaster } from "sonner";
import { useAuth } from "../contexts/AuthContext";

const TYPES = [
  { value: "paid", label: "Paid leave" },
  { value: "unpaid", label: "Unpaid" },
  { value: "emergency", label: "Emergency" },
  { value: "medical", label: "Medical" },
];

const STATUS_STYLES = {
  pending: "bg-[var(--warning)]/20 text-[var(--text)]",
  approved: "bg-[var(--success)]/20 text-[var(--text)]",
  rejected: "bg-[var(--error)]/20 text-[var(--text)]",
};

function isoDaysAgo(d) {
  const dt = new Date();
  dt.setDate(dt.getDate() - d);
  return dt.toISOString().slice(0, 10);
}
function isoDaysAhead(d) {
  const dt = new Date();
  dt.setDate(dt.getDate() + d);
  return dt.toISOString().slice(0, 10);
}

export default function Leave() {
  const { user: me } = useAuth();
  const isAdmin = me?.role === "admin";
  const [leaves, setLeaves] = useState([]);
  const [employees, setEmployees] = useState([]);
  const [filterStatus, setFilterStatus] = useState("");
  const [open, setOpen] = useState(false);
  const blank = {
    employee_id: "",
    start_date: isoDaysAgo(0),
    end_date: isoDaysAhead(0),
    type: "paid",
    reason: "",
  };
  const [form, setForm] = useState(blank);

  const load = async () => {
    try {
      const [l, e] = await Promise.all([
        api.get("/leaves", { params: filterStatus ? { status: filterStatus } : {} }),
        api.get("/employees"),
      ]);
      setLeaves(l.data);
      setEmployees(e.data);
    } catch (err) {
      toast.error(formatApiErrorDetail(err.response?.data?.detail));
    }
  };

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [filterStatus]);

  const submit = async (e) => {
    e.preventDefault();
    if (!form.employee_id) {
      toast.error("Select an employee");
      return;
    }
    try {
      await api.post("/leaves", form);
      toast.success(isAdmin ? "Leave recorded" : "Request submitted");
      setOpen(false);
      setForm(blank);
      load();
    } catch (err) {
      toast.error(formatApiErrorDetail(err.response?.data?.detail));
    }
  };

  const setStatus = async (lv, status) => {
    try {
      await api.patch(`/leaves/${lv.id}`, { status });
      toast.success(`Marked ${status}`);
      load();
    } catch (err) {
      toast.error(formatApiErrorDetail(err.response?.data?.detail));
    }
  };

  const remove = async (lv) => {
    if (!window.confirm("Delete this leave record?")) return;
    try {
      await api.delete(`/leaves/${lv.id}`);
      toast.success("Deleted");
      load();
    } catch (err) {
      toast.error(formatApiErrorDetail(err.response?.data?.detail));
    }
  };

  const onLeaveTodayCount = useMemo(() => {
    const today = new Date().toISOString().slice(0, 10);
    return leaves.filter(
      (l) => l.status === "approved" && l.start_date <= today && l.end_date >= today,
    ).length;
  }, [leaves]);

  return (
    <div className="px-10 md:px-14 py-12">
      <Toaster richColors position="top-center" />
      <div className="flex items-end justify-between mb-10">
        <div>
          <p className="overline">Time away</p>
          <h1 className="font-display text-4xl md:text-5xl tracking-tighter font-light mt-2">
            Leave & holidays
          </h1>
        </div>
        <button
          onClick={() => setOpen(true)}
          data-testid="leave-add-btn"
          className="inline-flex items-center gap-2 rounded-full bg-[var(--primary)] hover:bg-[var(--primary-hover)] text-[var(--primary-fg)] px-5 py-2.5 text-sm transition"
        >
          <Plus size={14} strokeWidth={1.5} /> {isAdmin ? "New leave" : "Request leave"}
        </button>
      </div>

      <div className="grid grid-cols-3 gap-4 mb-8">
        <div className="bg-white border border-[var(--border)] rounded-2xl p-5">
          <p className="overline">On leave today</p>
          <div className="font-display text-3xl mt-2" data-testid="leave-today-count">
            {onLeaveTodayCount}
          </div>
        </div>
        <div className="bg-white border border-[var(--border)] rounded-2xl p-5">
          <p className="overline">Pending approval</p>
          <div className="font-display text-3xl mt-2">
            {leaves.filter((l) => l.status === "pending").length}
          </div>
        </div>
        <div className="bg-white border border-[var(--border)] rounded-2xl p-5">
          <p className="overline">Filter</p>
          <select
            value={filterStatus}
            onChange={(e) => setFilterStatus(e.target.value)}
            data-testid="leave-filter-status"
            className="mt-3 bg-transparent border-b-2 border-[var(--border)] focus:border-[var(--primary)] outline-none py-1"
          >
            <option value="">All statuses</option>
            <option value="pending">Pending</option>
            <option value="approved">Approved</option>
            <option value="rejected">Rejected</option>
          </select>
        </div>
      </div>

      <div data-testid="leave-table" className="bg-white border border-[var(--border)] rounded-2xl overflow-hidden">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-[var(--border)]">
              {["Employee", "Dates", "Type", "Reason", "Status", ""].map((h) => (
                <th key={h} className="text-left px-6 py-4 overline">
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {leaves.length === 0 && (
              <tr>
                <td colSpan="6" className="px-6 py-10 text-center text-[var(--muted)]">
                  No leave records.
                </td>
              </tr>
            )}
            {leaves.map((lv) => (
              <tr
                key={lv.id}
                className="border-b border-[var(--border)] last:border-0 hover:bg-[var(--secondary)]/40"
                data-testid={`leave-row-${lv.id}`}
              >
                <td className="px-6 py-4 font-medium">{lv.employee_name}</td>
                <td className="px-6 py-4 text-[var(--muted)]">
                  {lv.start_date} → {lv.end_date}
                </td>
                <td className="px-6 py-4 capitalize">{lv.type}</td>
                <td className="px-6 py-4 text-[var(--muted)]">{lv.reason || "—"}</td>
                <td className="px-6 py-4">
                  <span
                    className={`text-xs px-3 py-1 rounded-full capitalize ${STATUS_STYLES[lv.status]}`}
                  >
                    {lv.status}
                  </span>
                </td>
                <td className="px-6 py-4">
                  <div className="flex items-center justify-end gap-1">
                    {isAdmin && lv.status !== "approved" && (
                      <button
                        onClick={() => setStatus(lv, "approved")}
                        data-testid={`leave-approve-${lv.id}`}
                        className="p-2 rounded-full hover:bg-white text-[var(--success)]"
                        title="Approve"
                      >
                        <Check size={14} strokeWidth={1.5} />
                      </button>
                    )}
                    {isAdmin && lv.status !== "rejected" && (
                      <button
                        onClick={() => setStatus(lv, "rejected")}
                        data-testid={`leave-reject-${lv.id}`}
                        className="p-2 rounded-full hover:bg-white text-[var(--muted)]"
                        title="Reject"
                      >
                        <Ban size={14} strokeWidth={1.5} />
                      </button>
                    )}
                    {isAdmin && (
                      <button
                        onClick={() => remove(lv)}
                        data-testid={`leave-delete-${lv.id}`}
                        className="p-2 rounded-full hover:bg-white text-[var(--error)]"
                      >
                        <Trash2 size={14} strokeWidth={1.5} />
                      </button>
                    )}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {open && (
        <div className="fixed inset-0 bg-[var(--text)]/30 backdrop-blur-sm flex items-center justify-center z-50 p-4">
          <div className="bg-white rounded-2xl border border-[var(--border)] w-full max-w-md p-8">
            <div className="flex items-center justify-between mb-6">
              <h2 className="font-display text-2xl tracking-tight">
                {isAdmin ? "Record leave" : "Request leave"}
              </h2>
              <button onClick={() => setOpen(false)} aria-label="close">
                <X size={18} strokeWidth={1.5} />
              </button>
            </div>
            <form onSubmit={submit} className="space-y-5">
              <div>
                <label className="overline block mb-1">Employee</label>
                <select
                  required
                  value={form.employee_id}
                  onChange={(e) => setForm({ ...form, employee_id: e.target.value })}
                  data-testid="leave-form-employee"
                  className="w-full bg-transparent border-b-2 border-[var(--border)] focus:border-[var(--primary)] outline-none py-2"
                >
                  <option value="">Select…</option>
                  {employees.map((e) => (
                    <option key={e.id} value={e.id}>
                      {e.name}
                    </option>
                  ))}
                </select>
              </div>
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="overline block mb-1">From</label>
                  <input
                    type="date"
                    required
                    value={form.start_date}
                    onChange={(e) => setForm({ ...form, start_date: e.target.value })}
                    data-testid="leave-form-start"
                    className="w-full bg-transparent border-b-2 border-[var(--border)] focus:border-[var(--primary)] outline-none py-2"
                  />
                </div>
                <div>
                  <label className="overline block mb-1">To</label>
                  <input
                    type="date"
                    required
                    value={form.end_date}
                    onChange={(e) => setForm({ ...form, end_date: e.target.value })}
                    data-testid="leave-form-end"
                    className="w-full bg-transparent border-b-2 border-[var(--border)] focus:border-[var(--primary)] outline-none py-2"
                  />
                </div>
              </div>
              <div>
                <label className="overline block mb-1">Type</label>
                <select
                  value={form.type}
                  onChange={(e) => setForm({ ...form, type: e.target.value })}
                  data-testid="leave-form-type"
                  className="w-full bg-transparent border-b-2 border-[var(--border)] focus:border-[var(--primary)] outline-none py-2"
                >
                  {TYPES.map((t) => (
                    <option key={t.value} value={t.value}>
                      {t.label}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="overline block mb-1">Reason</label>
                <input
                  value={form.reason}
                  onChange={(e) => setForm({ ...form, reason: e.target.value })}
                  data-testid="leave-form-reason"
                  className="w-full bg-transparent border-b-2 border-[var(--border)] focus:border-[var(--primary)] outline-none py-2"
                />
              </div>
              <button
                type="submit"
                data-testid="leave-form-submit"
                className="w-full bg-[var(--primary)] hover:bg-[var(--primary-hover)] text-[var(--primary-fg)] rounded-full py-3 mt-4 transition"
              >
                {isAdmin ? "Save" : "Submit request"}
              </button>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
