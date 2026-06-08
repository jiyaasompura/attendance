import { useEffect, useState } from "react";
import { api, formatApiErrorDetail } from "../lib/api";
import { Plus, Trash2, X } from "lucide-react";
import { toast, Toaster } from "sonner";

export default function Shifts() {
  const [shifts, setShifts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [open, setOpen] = useState(false);
  const blank = { name: "", start_time: "09:00", end_time: "17:00", late_threshold_minutes: 10 };
  const [form, setForm] = useState(blank);

  const load = async () => {
    setLoading(true);
    try {
      const { data } = await api.get("/shifts");
      setShifts(data);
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
      await api.post("/shifts", form);
      toast.success("Shift created");
      setOpen(false);
      setForm(blank);
      load();
    } catch (err) {
      toast.error(formatApiErrorDetail(err.response?.data?.detail));
    }
  };

  const remove = async (s) => {
    if (!window.confirm(`Delete shift "${s.name}"?`)) return;
    try {
      await api.delete(`/shifts/${s.id}`);
      toast.success("Deleted");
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
          <p className="overline">Working hours</p>
          <h1 className="font-display text-4xl md:text-5xl tracking-tighter font-light mt-2">
            Shifts
          </h1>
        </div>
        <button
          onClick={() => setOpen(true)}
          data-testid="shift-add-btn"
          className="inline-flex items-center gap-2 rounded-full bg-[var(--primary)] hover:bg-[var(--primary-hover)] text-[var(--primary-fg)] px-5 py-2.5 text-sm transition"
        >
          <Plus size={14} strokeWidth={1.5} /> New shift
        </button>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        {loading && <p className="text-[var(--muted)] overline">Loading…</p>}
        {!loading && shifts.length === 0 && (
          <p className="text-[var(--muted)] col-span-3">No shifts configured.</p>
        )}
        {shifts.map((s) => (
          <div
            key={s.id}
            data-testid={`shift-card-${s.id}`}
            className="bg-white border border-[var(--border)] rounded-2xl p-7 hover:-translate-y-1 transition"
          >
            <div className="flex items-start justify-between">
              <div>
                <p className="overline">Shift</p>
                <h2 className="font-display text-2xl tracking-tight mt-1">{s.name}</h2>
              </div>
              <button
                onClick={() => remove(s)}
                data-testid={`shift-delete-${s.id}`}
                className="p-2 rounded-full hover:bg-[var(--secondary)] text-[var(--error)]"
              >
                <Trash2 size={14} strokeWidth={1.5} />
              </button>
            </div>
            <div className="mt-6 grid grid-cols-2 gap-4 text-sm">
              <div>
                <p className="overline">Start</p>
                <div className="font-display text-xl mt-1">{s.start_time}</div>
              </div>
              <div>
                <p className="overline">End</p>
                <div className="font-display text-xl mt-1">{s.end_time}</div>
              </div>
              <div className="col-span-2">
                <p className="overline">Late threshold</p>
                <div className="text-base mt-1">{s.late_threshold_minutes} minutes</div>
              </div>
            </div>
          </div>
        ))}
      </div>

      {open && (
        <div className="fixed inset-0 bg-[var(--text)]/30 backdrop-blur-sm flex items-center justify-center z-50 p-4">
          <div className="bg-white rounded-2xl border border-[var(--border)] w-full max-w-md p-8">
            <div className="flex items-center justify-between mb-6">
              <h2 className="font-display text-2xl tracking-tight">New shift</h2>
              <button onClick={() => setOpen(false)} aria-label="close">
                <X size={18} strokeWidth={1.5} />
              </button>
            </div>
            <form onSubmit={submit} className="space-y-5" data-testid="shift-config-form">
              <div>
                <label className="overline block mb-1">Name</label>
                <input
                  required
                  value={form.name}
                  onChange={(e) => setForm({ ...form, name: e.target.value })}
                  data-testid="shift-form-name"
                  className="w-full bg-transparent border-b-2 border-[var(--border)] focus:border-[var(--primary)] outline-none py-2"
                />
              </div>
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="overline block mb-1">Start</label>
                  <input
                    type="time"
                    required
                    value={form.start_time}
                    onChange={(e) => setForm({ ...form, start_time: e.target.value })}
                    data-testid="shift-form-start"
                    className="w-full bg-transparent border-b-2 border-[var(--border)] focus:border-[var(--primary)] outline-none py-2"
                  />
                </div>
                <div>
                  <label className="overline block mb-1">End</label>
                  <input
                    type="time"
                    required
                    value={form.end_time}
                    onChange={(e) => setForm({ ...form, end_time: e.target.value })}
                    data-testid="shift-form-end"
                    className="w-full bg-transparent border-b-2 border-[var(--border)] focus:border-[var(--primary)] outline-none py-2"
                  />
                </div>
              </div>
              <div>
                <label className="overline block mb-1">Late threshold (minutes)</label>
                <input
                  type="number"
                  min="0"
                  value={form.late_threshold_minutes}
                  onChange={(e) =>
                    setForm({ ...form, late_threshold_minutes: parseInt(e.target.value || "0") })
                  }
                  data-testid="shift-form-threshold"
                  className="w-full bg-transparent border-b-2 border-[var(--border)] focus:border-[var(--primary)] outline-none py-2"
                />
              </div>
              <button
                type="submit"
                data-testid="shift-form-submit"
                className="w-full bg-[var(--primary)] hover:bg-[var(--primary-hover)] text-[var(--primary-fg)] rounded-full py-3 mt-4 transition"
              >
                Create shift
              </button>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
