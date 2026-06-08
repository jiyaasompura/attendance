import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Fingerprint, ChevronDown, X, ArrowLeft } from "lucide-react";
import { api, formatApiErrorDetail } from "../lib/api";

const STATES = {
  IDLE: "idle",
  SCANNING: "scanning",
  SUCCESS: "success",
  ERROR: "error",
};

export default function Kiosk() {
  const [time, setTime] = useState(new Date());
  const [state, setState] = useState(STATES.IDLE);
  const [message, setMessage] = useState("Place finger on scanner");
  const [employees, setEmployees] = useState([]);
  const [pickerOpen, setPickerOpen] = useState(false);

  useEffect(() => {
    const t = setInterval(() => setTime(new Date()), 1000);
    return () => clearInterval(t);
  }, []);

  // Load enrolled employees once (for demo picker — real bridge sends fingerprint_id directly)
  const loadEmployees = async () => {
    try {
      // public list endpoint not exposed; use unauthenticated fallback via dashboard? -> use bridge approach
      // For the demo picker we hit the /api/employees endpoint if token present (admin who opened kiosk)
      const res = await api.get("/employees");
      setEmployees(res.data.filter((e) => e.fingerprint_enrolled));
    } catch {
      setEmployees([]);
    }
  };

  useEffect(() => {
    loadEmployees();
  }, []);

  const triggerScan = async (fingerprintId) => {
    if (state === STATES.SCANNING) return;
    setState(STATES.SCANNING);
    setMessage("Identifying…");
    setPickerOpen(false);
    try {
      // Small artificial delay to show animation
      await new Promise((r) => setTimeout(r, 900));
      const { data } = await api.post("/attendance/scan", {
        fingerprint_id: fingerprintId,
        device_id: "kiosk-web",
      });
      if (data.action === "check_in") {
        setState(STATES.SUCCESS);
        setMessage(
          `Welcome, ${data.employee.name}. ${data.is_late ? "Marked as late." : "Have a great shift."}`,
        );
      } else if (data.action === "check_out") {
        const hrs = (data.work_minutes / 60).toFixed(1);
        setState(STATES.SUCCESS);
        setMessage(`Goodbye, ${data.employee.name}. Worked ${hrs}h today.`);
      } else {
        setState(STATES.SUCCESS);
        setMessage(`${data.employee.name}: already complete for today.`);
      }
    } catch (err) {
      setState(STATES.ERROR);
      setMessage(formatApiErrorDetail(err.response?.data?.detail) || "Unrecognized fingerprint. Try again.");
    } finally {
      setTimeout(() => {
        setState(STATES.IDLE);
        setMessage("Place finger on scanner");
      }, 3800);
    }
  };

  const ringColor = {
    [STATES.IDLE]: "",
    [STATES.SCANNING]: "scanning",
    [STATES.SUCCESS]: "success",
    [STATES.ERROR]: "error",
  }[state];

  const iconColor = {
    [STATES.IDLE]: "text-[var(--primary)]",
    [STATES.SCANNING]: "text-[var(--primary-hover)]",
    [STATES.SUCCESS]: "text-[var(--success)]",
    [STATES.ERROR]: "text-[var(--error)]",
  }[state];

  const hh = time.getHours().toString().padStart(2, "0");
  const mm = time.getMinutes().toString().padStart(2, "0");
  const ss = time.getSeconds().toString().padStart(2, "0");
  const dateStr = time.toLocaleDateString(undefined, {
    weekday: "long",
    month: "long",
    day: "numeric",
    year: "numeric",
  });

  return (
    <div className="min-h-screen flex flex-col bg-[var(--bg)] grain relative">
      <header className="flex items-center justify-between px-10 py-8">
        <div className="flex items-center gap-2">
          <div className="w-8 h-8 rounded-full bg-[var(--primary)] flex items-center justify-center">
            <Fingerprint size={18} strokeWidth={1.5} className="text-[var(--primary-fg)]" />
          </div>
          <div>
            <div className="font-display text-lg leading-none">Rosewood</div>
            <p className="overline mt-1">Staff Kiosk</p>
          </div>
        </div>
        <Link
          to="/"
          data-testid="kiosk-exit-btn"
          className="text-xs text-[var(--muted)] hover:text-[var(--text)] inline-flex items-center gap-1"
        >
          <ArrowLeft size={14} strokeWidth={1.5} /> Exit kiosk
        </Link>
      </header>

      <main className="flex-1 flex flex-col items-center justify-center px-10 text-center">
        <p className="overline mb-2">{dateStr}</p>
        <div
          className="font-display font-light tracking-tighter leading-none mb-16 text-[var(--text)]"
          style={{ fontSize: "clamp(64px, 12vw, 220px)" }}
          data-testid="kiosk-clock"
        >
          {hh}
          <span className="text-[var(--primary)]">:</span>
          {mm}
          <span className="text-[var(--muted)] text-[0.4em] align-top ml-2">{ss}</span>
        </div>

        <div
          className="relative w-52 h-52 flex items-center justify-center mb-10"
          data-testid="kiosk-scanner-area"
        >
          <span className={`pulse-ring ${ringColor}`} />
          <span className={`pulse-ring delay-1 ${ringColor}`} />
          <span className={`pulse-ring delay-2 ${ringColor}`} />
          <div className="w-32 h-32 rounded-full bg-white border border-[var(--border)] flex items-center justify-center kiosk-scanner-shadow">
            <Fingerprint size={64} strokeWidth={1.2} className={`${iconColor} transition-colors`} />
          </div>
        </div>

        <p
          data-testid="kiosk-status-text"
          className="font-display text-2xl md:text-3xl tracking-tight max-w-2xl"
        >
          {message}
        </p>
        <p className="text-sm text-[var(--muted)] mt-4 max-w-md">
          Bridge script will auto-trigger scans from a connected sensor. For demo use the simulator below.
        </p>

        <button
          data-testid="kiosk-simulate-btn"
          onClick={() => setPickerOpen((o) => !o)}
          disabled={employees.length === 0 || state === STATES.SCANNING}
          className="mt-10 inline-flex items-center gap-2 rounded-full border border-[var(--border)] px-5 py-2.5 text-sm hover:bg-[var(--secondary)] transition disabled:opacity-50"
        >
          Simulate scan
          <ChevronDown size={14} strokeWidth={1.5} />
        </button>

        {pickerOpen && (
          <div className="mt-4 w-full max-w-sm rounded-2xl border border-[var(--border)] bg-white p-2 text-left shadow-xl">
            <div className="flex items-center justify-between px-3 py-2">
              <span className="overline">Select staff</span>
              <button onClick={() => setPickerOpen(false)} aria-label="close">
                <X size={14} strokeWidth={1.5} className="text-[var(--muted)]" />
              </button>
            </div>
            <div className="max-h-64 overflow-y-auto scroll-clean">
              {employees.length === 0 && (
                <div className="px-3 py-4 text-sm text-[var(--muted)]">No enrolled employees.</div>
              )}
              {employees.map((e) => (
                <button
                  key={e.id}
                  data-testid={`simulate-emp-${e.id}`}
                  onClick={() => triggerScan(e.fingerprint_id)}
                  className="w-full flex items-center justify-between px-3 py-3 rounded-xl hover:bg-[var(--secondary)] transition text-sm"
                >
                  <span>{e.name}</span>
                  <span className="text-[var(--muted)] text-xs">{e.role}</span>
                </button>
              ))}
            </div>
          </div>
        )}
      </main>

      <footer className="px-10 py-6 text-xs text-[var(--muted)] flex justify-between">
        <span>Status: {state}</span>
        <span>Powered by local fingerprint bridge</span>
      </footer>
    </div>
  );
}
