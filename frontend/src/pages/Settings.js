import { useEffect, useState } from "react";
import { api, formatApiErrorDetail } from "../lib/api";
import { Save, Globe, Coins } from "lucide-react";
import { toast, Toaster } from "sonner";

const CURRENCIES = ["INR", "USD", "EUR", "GBP", "AED", "AUD", "CAD", "JPY", "SGD"];
const DAY_LABELS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

export default function Settings() {
  const [clinicName, setClinicName] = useState("");
  const [clinicTz, setClinicTz] = useState("UTC");
  const [currency, setCurrency] = useState("USD");
  const [latePenalty, setLatePenalty] = useState(30);
  const [overtimeMult, setOvertimeMult] = useState(1.5);
  const [workingDays, setWorkingDays] = useState([0, 1, 2, 3, 4]);
  const [timezones, setTimezones] = useState([]);
  const [saving, setSaving] = useState(false);
  const [loaded, setLoaded] = useState(false);

  useEffect(() => {
    Promise.all([api.get("/settings"), api.get("/settings/timezones")])
      .then(([s, tz]) => {
        setClinicName(s.data.clinic_name);
        setClinicTz(s.data.clinic_tz);
        setCurrency(s.data.currency || "INR");
        setLatePenalty(s.data.late_penalty_minutes ?? 30);
        setOvertimeMult(s.data.overtime_multiplier ?? 1.5);
        setWorkingDays(
          Array.isArray(s.data.working_days) && s.data.working_days.length > 0
            ? s.data.working_days
            : [0, 1, 2, 3, 4],
        );
        setTimezones(tz.data.timezones);
        setLoaded(true);
      })
      .catch((err) => toast.error(formatApiErrorDetail(err.response?.data?.detail)));
  }, []);

  const toggleDay = (d) => {
    setWorkingDays((prev) => {
      if (prev.includes(d)) {
        if (prev.length === 1) return prev; // keep at least one day
        return prev.filter((x) => x !== d);
      }
      return [...prev, d].sort((a, b) => a - b);
    });
  };

  const save = async (e) => {
    e.preventDefault();
    setSaving(true);
    try {
      await api.put("/settings", {
        clinic_name: clinicName,
        clinic_tz: clinicTz,
        currency,
        late_penalty_minutes: Number(latePenalty),
        overtime_multiplier: Number(overtimeMult),
        working_days: workingDays,
      });
      toast.success("Settings saved");
    } catch (err) {
      toast.error(formatApiErrorDetail(err.response?.data?.detail));
    } finally {
      setSaving(false);
    }
  };

  const now = clinicTz
    ? new Date().toLocaleString(undefined, { timeZone: clinicTz, dateStyle: "full", timeStyle: "short" })
    : "";

  return (
    <div className="px-10 md:px-14 py-12">
      <Toaster richColors position="top-center" />
      <div className="mb-10">
        <p className="overline">Preferences</p>
        <h1 className="font-display text-4xl md:text-5xl tracking-tighter font-light mt-2">
          Settings
        </h1>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <form
          onSubmit={save}
          className="lg:col-span-2 bg-white border border-[var(--border)] rounded-2xl p-8 space-y-7"
        >
          <div>
            <p className="overline mb-2">Clinic name</p>
            <input
              data-testid="settings-clinic-name"
              value={clinicName}
              onChange={(e) => setClinicName(e.target.value)}
              className="w-full bg-transparent border-b-2 border-[var(--border)] focus:border-[var(--primary)] outline-none py-2 text-lg"
            />
          </div>
          <div>
            <p className="overline mb-2">Clinic timezone</p>
            <select
              data-testid="settings-clinic-tz"
              value={clinicTz}
              onChange={(e) => setClinicTz(e.target.value)}
              className="w-full bg-transparent border-b-2 border-[var(--border)] focus:border-[var(--primary)] outline-none py-2"
            >
              {timezones.map((tz) => (
                <option key={tz} value={tz}>
                  {tz}
                </option>
              ))}
            </select>
            <p className="text-xs text-[var(--muted)] mt-3">
              Used for attendance &ldquo;today&rdquo; boundaries, late-arrival detection and the dashboard trend chart.
            </p>
          </div>

          <div className="pt-6 border-t border-[var(--border)]">
            <p className="overline flex items-center gap-2 mb-4">
              <Coins size={12} strokeWidth={1.5} /> Payroll
            </p>
            <div className="grid grid-cols-3 gap-5">
              <div>
                <p className="overline mb-2">Currency</p>
                <select
                  data-testid="settings-currency"
                  value={currency}
                  onChange={(e) => setCurrency(e.target.value)}
                  className="w-full bg-transparent border-b-2 border-[var(--border)] focus:border-[var(--primary)] outline-none py-2"
                >
                  {CURRENCIES.map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <p className="overline mb-2">Late penalty (min)</p>
                <input
                  type="number"
                  min="0"
                  max="480"
                  data-testid="settings-late-penalty"
                  value={latePenalty}
                  onChange={(e) => setLatePenalty(e.target.value)}
                  className="w-full bg-transparent border-b-2 border-[var(--border)] focus:border-[var(--primary)] outline-none py-2"
                />
              </div>
              <div>
                <p className="overline mb-2">Overtime ×</p>
                <input
                  type="number"
                  min="1"
                  max="5"
                  step="0.05"
                  data-testid="settings-overtime-mult"
                  value={overtimeMult}
                  onChange={(e) => setOvertimeMult(e.target.value)}
                  className="w-full bg-transparent border-b-2 border-[var(--border)] focus:border-[var(--primary)] outline-none py-2"
                />
              </div>
            </div>
            <p className="text-xs text-[var(--muted)] mt-3">
              Late penalty = minutes deducted from worked time per late arrival. Overtime multiplier applies to hours beyond the monthly target.
            </p>

            <div className="mt-6">
              <p className="overline mb-3">Working days</p>
              <div className="flex flex-wrap gap-2" data-testid="settings-working-days">
                {DAY_LABELS.map((lbl, idx) => {
                  const active = workingDays.includes(idx);
                  return (
                    <button
                      type="button"
                      key={lbl}
                      onClick={() => toggleDay(idx)}
                      data-testid={`day-toggle-${idx}`}
                      className={`px-4 py-2 rounded-full text-xs transition border ${
                        active
                          ? "bg-[var(--primary)] text-[var(--primary-fg)] border-[var(--primary)]"
                          : "bg-transparent text-[var(--muted)] border-[var(--border)] hover:border-[var(--primary)] hover:text-[var(--text)]"
                      }`}
                    >
                      {lbl}
                    </button>
                  );
                })}
              </div>
              <p className="text-xs text-[var(--muted)] mt-3">
                Only the selected weekdays count toward expected monthly hours. Defaults to Mon–Fri.
              </p>
            </div>
          </div>

          <button
            type="submit"
            disabled={saving || !loaded}
            data-testid="settings-save-btn"
            className="inline-flex items-center gap-2 rounded-full bg-[var(--primary)] hover:bg-[var(--primary-hover)] text-[var(--primary-fg)] px-6 py-3 text-sm transition disabled:opacity-60"
          >
            <Save size={14} strokeWidth={1.5} /> {saving ? "Saving…" : "Save settings"}
          </button>
        </form>

        <div className="bg-white border border-[var(--border)] rounded-2xl p-8 self-start">
          <div className="flex items-center gap-2 mb-4">
            <Globe size={16} strokeWidth={1.5} className="text-[var(--primary)]" />
            <p className="overline">Local now</p>
          </div>
          <div
            className="font-display text-2xl tracking-tight"
            data-testid="settings-local-now"
          >
            {now}
          </div>
          <p className="text-xs text-[var(--muted)] mt-4">
            Save the timezone above to apply it across attendance, shifts and reports.
          </p>
        </div>
      </div>
    </div>
  );
}
