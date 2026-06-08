import { useEffect, useState } from "react";
import { api } from "../lib/api";
import { Link } from "react-router-dom";
import {
  ResponsiveContainer,
  AreaChart,
  Area,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
} from "recharts";
import { ArrowUpRight, Fingerprint } from "lucide-react";

const Stat = ({ label, value, accent, testid }) => (
  <div
    data-testid={testid}
    className="bg-white border border-[var(--border)] rounded-2xl p-7 hover:-translate-y-1 transition"
  >
    <p className="overline">{label}</p>
    <div className="mt-6 flex items-end gap-3">
      <div className="font-display text-5xl tracking-tighter">{value}</div>
      {accent && <div className="text-xs text-[var(--muted)] mb-2">{accent}</div>}
    </div>
  </div>
);

export default function Dashboard() {
  const [stats, setStats] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const fetch = async () => {
      try {
        const res = await api.get("/dashboard/stats");
        setStats(res.data);
      } finally {
        setLoading(false);
      }
    };
    fetch();
    const i = setInterval(fetch, 15000);
    return () => clearInterval(i);
  }, []);

  return (
    <div className="px-10 md:px-14 py-12">
      <div className="flex items-end justify-between mb-12">
        <div>
          <p className="overline">Today</p>
          <h1 className="font-display text-4xl md:text-5xl tracking-tighter font-light mt-2">
            Overview
          </h1>
        </div>
        <Link
          to="/kiosk"
          data-testid="dashboard-open-kiosk"
          className="inline-flex items-center gap-2 rounded-full bg-[var(--primary)] hover:bg-[var(--primary-hover)] text-[var(--primary-fg)] px-5 py-2.5 text-sm transition"
        >
          <Fingerprint size={14} strokeWidth={1.5} /> Open kiosk
          <ArrowUpRight size={14} strokeWidth={1.5} />
        </Link>
      </div>

      {loading ? (
        <div className="text-[var(--muted)] overline">Loading…</div>
      ) : (
        <>
          <div className="grid grid-cols-1 md:grid-cols-4 gap-6 mb-10">
            <Stat
              label="Present today"
              value={stats.present_today}
              accent={`of ${stats.total_employees - stats.on_leave} active`}
              testid="kpi-present"
            />
            <Stat
              label="Absent"
              value={stats.absent_today}
              accent="not checked-in"
              testid="kpi-absent"
            />
            <Stat label="On leave" value={stats.on_leave} testid="kpi-on-leave" />
            <Stat label="Late arrivals" value={stats.late_today} testid="kpi-late" />
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            <div
              data-testid="chart-attendance-trend"
              className="lg:col-span-2 bg-white border border-[var(--border)] rounded-2xl p-7"
            >
              <div className="flex items-center justify-between mb-6">
                <div>
                  <p className="overline">Last 7 days</p>
                  <h2 className="font-display text-2xl tracking-tight mt-1">Attendance trend</h2>
                </div>
              </div>
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={stats.trend_7d}>
                    <defs>
                      <linearGradient id="rose" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="0%" stopColor="#ff0592" stopOpacity={0.55} />
                        <stop offset="100%" stopColor="#ff0592" stopOpacity={0} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid stroke="#f4d6e6" vertical={false} />
                    <XAxis
                      dataKey="date"
                      tickFormatter={(d) =>
                        new Date(d).toLocaleDateString(undefined, { weekday: "short" })
                      }
                      stroke="#8a7882"
                      tickLine={false}
                      axisLine={false}
                    />
                    <YAxis stroke="#8a7882" tickLine={false} axisLine={false} allowDecimals={false} />
                    <Tooltip
                      contentStyle={{
                        borderRadius: 12,
                        border: "1px solid #f4d6e6",
                        background: "#fff",
                      }}
                    />
                    <Area
                      type="monotone"
                      dataKey="present"
                      stroke="#ff0592"
                      strokeWidth={2}
                      fill="url(#rose)"
                    />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="bg-white border border-[var(--border)] rounded-2xl p-7">
              <p className="overline">Today&apos;s activity</p>
              <h2 className="font-display text-2xl tracking-tight mt-1 mb-6">Recent scans</h2>
              <div className="space-y-3 max-h-72 overflow-y-auto scroll-clean">
                {stats.recent.length === 0 && (
                  <div className="text-sm text-[var(--muted)]">No scans yet today.</div>
                )}
                {stats.recent.map((r) => (
                  <div
                    key={r.id}
                    className="flex items-center justify-between border-b border-[var(--border)] pb-3 last:border-0"
                  >
                    <div>
                      <div className="text-sm font-medium">{r.employee_name}</div>
                      <div className="text-xs text-[var(--muted)]">
                        {new Date(r.check_in).toLocaleTimeString([], {
                          hour: "2-digit",
                          minute: "2-digit",
                        })}
                        {r.check_out &&
                          " → " +
                            new Date(r.check_out).toLocaleTimeString([], {
                              hour: "2-digit",
                              minute: "2-digit",
                            })}
                      </div>
                    </div>
                    {r.is_late && (
                      <span className="text-[10px] uppercase tracking-widest px-2 py-1 rounded-full bg-[var(--warning)]/30 text-[var(--text)]">
                        Late
                      </span>
                    )}
                  </div>
                ))}
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
