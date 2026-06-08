import { useEffect, useState } from "react";
import { api, formatApiErrorDetail } from "../lib/api";
import { Plus, Trash2, X } from "lucide-react";
import { toast, Toaster } from "sonner";

const TYPES = [
  { value: "national", label: "National" },
  { value: "clinic", label: "Clinic" },
  { value: "emergency", label: "Emergency closure" },
];

const PILL_STYLES = {
  national: "bg-[var(--secondary)] text-[var(--secondary-fg)]",
  clinic: "bg-[var(--primary)]/20 text-[var(--text)]",
  emergency: "bg-[var(--error)]/15 text-[var(--text)]",
};

export default function Holidays() {
  const [items, setItems] = useState([]);
  const [open, setOpen] = useState(false);
  const blank = { date: new Date().toISOString().slice(0, 10), name: "", type: "clinic" };
  const [form, setForm] = useState(blank);

  const load = async () => {
    try {
      const { data } = await api.get("/holidays");
      setItems(data);
    } catch (err) {
      toast.error(formatApiErrorDetail(err.response?.data?.detail));
    }
  };

  useEffect(() => {
    load();
  }, []);

  const submit = async (e) => {
    e.preventDefault();
    try {
      await api.post("/holidays", form);
      toast.success("Holiday added");
      setOpen(false);
      setForm(blank);
      load();
    } catch (err) {
      toast.error(formatApiErrorDetail(err.response?.data?.detail));
    }
  };

  const remove = async (h) => {
    if (!window.confirm(`Delete ${h.name}?`)) return;
    try {
      await api.delete(`/holidays/${h.id}`);
      toast.success("Removed");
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
          <p className="overline">Calendar</p>
          <h1 className="font-display text-4xl md:text-5xl tracking-tighter font-light mt-2">
            Holidays
          </h1>
        </div>
        <button
          onClick={() => setOpen(true)}
          data-testid="holiday-add-btn"
          className="inline-flex items-center gap-2 rounded-full bg-[var(--primary)] hover:bg-[var(--primary-hover)] text-[var(--primary-fg)] px-5 py-2.5 text-sm transition"
        >
          <Plus size={14} strokeWidth={1.5} /> New holiday
        </button>
      </div>

      <div className="bg-white border border-[var(--border)] rounded-2xl overflow-hidden" data-testid="holidays-table">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-[var(--border)]">
              {["Date", "Name", "Type", ""].map((h) => (
                <th key={h} className="text-left px-6 py-4 overline">{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {items.length === 0 && (
              <tr><td colSpan="4" className="px-6 py-10 text-center text-[var(--muted)]">No holidays.</td></tr>
            )}
            {items.map((h) => (
              <tr key={h.id} className="border-b border-[var(--border)] last:border-0" data-testid={`holiday-row-${h.id}`}>
                <td className="px-6 py-4 font-medium">{h.date}</td>
                <td className="px-6 py-4">{h.name}</td>
                <td className="px-6 py-4">
                  <span className={`text-xs px-3 py-1 rounded-full capitalize ${PILL_STYLES[h.type]}`}>{h.type}</span>
                </td>
                <td className="px-6 py-4 text-right">
                  <button
                    onClick={() => remove(h)}
                    data-testid={`holiday-delete-${h.id}`}
                    className="p-2 rounded-full hover:bg-[var(--secondary)] text-[var(--error)]"
                  >
                    <Trash2 size={14} strokeWidth={1.5} />
                  </button>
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
              <h2 className="font-display text-2xl tracking-tight">New holiday</h2>
              <button onClick={() => setOpen(false)} aria-label="close"><X size={18} strokeWidth={1.5} /></button>
            </div>
            <form onSubmit={submit} className="space-y-5">
              <div>
                <label className="overline block mb-1">Date</label>
                <input type="date" required data-testid="holiday-form-date" value={form.date}
                  onChange={(e) => setForm({ ...form, date: e.target.value })}
                  className="w-full bg-transparent border-b-2 border-[var(--border)] focus:border-[var(--primary)] outline-none py-2" />
              </div>
              <div>
                <label className="overline block mb-1">Name</label>
                <input required data-testid="holiday-form-name" value={form.name}
                  onChange={(e) => setForm({ ...form, name: e.target.value })}
                  className="w-full bg-transparent border-b-2 border-[var(--border)] focus:border-[var(--primary)] outline-none py-2" />
              </div>
              <div>
                <label className="overline block mb-1">Type</label>
                <select data-testid="holiday-form-type" value={form.type}
                  onChange={(e) => setForm({ ...form, type: e.target.value })}
                  className="w-full bg-transparent border-b-2 border-[var(--border)] focus:border-[var(--primary)] outline-none py-2">
                  {TYPES.map((t) => <option key={t.value} value={t.value}>{t.label}</option>)}
                </select>
              </div>
              <button type="submit" data-testid="holiday-form-submit"
                className="w-full bg-[var(--primary)] hover:bg-[var(--primary-hover)] text-[var(--primary-fg)] rounded-full py-3 mt-4 transition">
                Add holiday
              </button>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
