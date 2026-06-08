import { useEffect, useState } from "react";
import { api, formatApiErrorDetail } from "../lib/api";
import { Clock, CalendarDays, Wallet, Plane } from "lucide-react";
import { toast, Toaster } from "sonner";

function fmt(amount, currency = "INR") {
  try {
    return new Intl.NumberFormat(undefined, {
      style: "currency",
      currency,
      maximumFractionDigits: 0,
    }).format(amount);
  } catch {
    return `${currency} ${(amount || 0).toFixed(0)}`;
  }
}

const Stat = ({ icon: Icon, label, value, sub, testid }) => (
  <div data-testid={testid} className="bg-white border border-[var(--border)] rounded-2xl p-7">
    <div className="flex items-center justify-between mb-4">
      <p className="overline">{label}</p>
      <Icon size={16} strokeWidth={1.5} className="text-[var(--primary)]" />
    </div>
    <div className="font-display text-4xl tracking-tighter">{value}</div>
    {sub && <p className="text-xs text-[var(--muted)] mt-2">{sub}</p>}
  </div>
);

export default function MyDashboard() {
  const [data, setData] = useState(null);
  const [recentLeaves, setRecentLeaves] = useState([]);
  const [recentScans, setRecentScans] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const load = async () => {
      try {
        const [d, lvs, atts] = await Promise.all([
          api.get("/me/dashboard"),
          api.get("/me/leaves"),
          api.get("/me/attendance"),
        ]);
        setData(d.data);
        setRecentLeaves(lvs.data.slice(0, 5));
        setRecentScans(atts.data.slice(0, 8));
      } catch (err) {
        toast.error(formatApiErrorDetail(err.response?.data?.detail));
      } finally {
        setLoading(false);
      }
    };
    load();
  }, []);

  if (loading) return <div className="p-12 overline text-[var(--muted)]">Loading…</div>;
  if (!data) return <div className="p-12 text-[var(--muted)]">No profile found.</div>;

  const p = data.payroll || {};

  return (
    <div className="px-10 md:px-14 py-12">
      <Toaster richColors position="top-center" />
      <div className="mb-10">
        <p className="overline">Hello,</p>
        <h1 className="font-display text-4xl md:text-5xl tracking-tighter font-light mt-2">
          {data.employee.name}
        </h1>
        <p className="text-[var(--muted)] mt-2">
          {data.employee.role} · {data.month}
        </p>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-4 gap-5 mb-10">
        <Stat
          icon={Clock}
          label="Hours worked"
          value={`${(p.worked_hours || 0).toFixed(1)}h`}
          sub={`of ${(p.expected_hours || 0).toFixed(0)}h expected`}
          testid="me-stat-worked"
        />
        <Stat
          icon={CalendarDays}
          label="Days present"
          value={p.days_worked || 0}
          sub={`${data.upcoming_holidays.length} upcoming holidays`}
          testid="me-stat-days"
        />
        <Stat
          icon={Plane}
          label="Paid leave"
          value={`${data.paid_leave_balance}/1`}
          sub="resets next month"
          testid="me-stat-leave"
        />
        <Stat
          icon={Wallet}
          label="Salary so far"
          value={fmt(p.net_pay || 0, data.currency)}
          sub={
            p.overtime_pay > 0
              ? `incl. ${fmt(p.overtime_pay, data.currency)} overtime`
              : p.late_count > 0
              ? `${p.late_count} late arrivals`
              : "on track"
          }
          testid="me-stat-salary"
        />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 bg-white border border-[var(--border)] rounded-2xl p-7">
          <p className="overline mb-1">Recent activity</p>
          <h2 className="font-display text-2xl tracking-tight mb-5">Attendance</h2>
          <div className="space-y-3 max-h-80 overflow-y-auto scroll-clean">
            {recentScans.length === 0 && (
              <div className="text-sm text-[var(--muted)]">No scans yet.</div>
            )}
            {recentScans.map((r) => (
              <div key={r.id} className="flex items-center justify-between border-b border-[var(--border)] pb-3 last:border-0">
                <div>
                  <div className="text-sm font-medium">{r.date}</div>
                  <div className="text-xs text-[var(--muted)] capitalize">
                    {r.shift || "—"} shift ·
                    {" "}
                    {r.check_in ? new Date(r.check_in).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : "—"}
                    {r.check_out ? " → " + new Date(r.check_out).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : ""}
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  {r.is_late && <span className="text-[10px] uppercase tracking-widest px-2 py-1 rounded-full bg-[var(--warning)]/30">Late</span>}
                  <span className="text-xs text-[var(--muted)]">{((r.work_minutes || 0) / 60).toFixed(1)}h</span>
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="bg-white border border-[var(--border)] rounded-2xl p-7">
          <p className="overline mb-1">Leave</p>
          <h2 className="font-display text-2xl tracking-tight mb-5">Recent requests</h2>
          {recentLeaves.length === 0 ? (
            <div className="text-sm text-[var(--muted)]">No leave records.</div>
          ) : (
            <div className="space-y-3">
              {recentLeaves.map((lv) => (
                <div key={lv.id} className="border-b border-[var(--border)] pb-3 last:border-0">
                  <div className="text-sm font-medium capitalize">{lv.type} · {lv.status}</div>
                  <div className="text-xs text-[var(--muted)]">{lv.start_date} → {lv.end_date}</div>
                </div>
              ))}
            </div>
          )}

          <p className="overline mt-7 mb-2">Upcoming holidays</p>
          {data.upcoming_holidays.length === 0 ? (
            <div className="text-sm text-[var(--muted)]">None scheduled.</div>
          ) : (
            <div className="space-y-2">
              {data.upcoming_holidays.map((h) => (
                <div key={h.id} className="text-sm flex items-center justify-between">
                  <span>{h.name}</span>
                  <span className="text-xs text-[var(--muted)]">{h.date}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
