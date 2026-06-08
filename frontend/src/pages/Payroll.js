import { useEffect, useMemo, useState } from "react";
import { api, formatApiErrorDetail, API } from "../lib/api";
import { Download, TrendingUp, TrendingDown, Minus, FileText } from "lucide-react";
import { toast, Toaster } from "sonner";

function currentMonth() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
}

function fmt(amount, currency) {
  try {
    return new Intl.NumberFormat(undefined, {
      style: "currency",
      currency,
      maximumFractionDigits: 2,
    }).format(amount);
  } catch {
    return `${currency} ${amount.toFixed(2)}`;
  }
}

function buildCSV(data) {
  const headers = [
    "Employee",
    "Role",
    "Rate",
    "Expected hrs",
    "Worked hrs",
    "Effective hrs",
    "Days worked",
    "Late count",
    "Penalty",
    "Regular pay",
    "Overtime hrs",
    "Overtime pay",
    "Net pay",
  ];
  const lines = data.rows.map((r) =>
    [
      r.employee_name,
      r.role,
      r.hourly_rate,
      r.expected_hours,
      r.worked_hours,
      r.effective_hours,
      r.days_worked,
      r.late_count,
      r.penalty_amount,
      r.regular_pay,
      r.overtime_hours,
      r.overtime_pay,
      r.net_pay,
    ]
      .map((v) => `"${String(v ?? "").replace(/"/g, '""')}"`)
      .join(","),
  );
  return [headers.join(","), ...lines].join("\n");
}

export default function Payroll() {
  const [month, setMonth] = useState(currentMonth());
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);

  const load = async () => {
    setLoading(true);
    try {
      const { data } = await api.get("/payroll", { params: { month } });
      setData(data);
    } catch (err) {
      toast.error(formatApiErrorDetail(err.response?.data?.detail));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [month]);

  const summary = useMemo(() => {
    if (!data) return null;
    const overtimeTotal = data.rows.reduce((a, r) => a + r.overtime_pay, 0);
    const penaltyTotal = data.rows.reduce((a, r) => a + r.penalty_amount, 0);
    return {
      net: data.total_net_pay,
      overtimeTotal,
      penaltyTotal,
      headcount: data.rows.length,
    };
  }, [data]);

  const exportCSV = () => {
    if (!data) return;
    const csv = buildCSV(data);
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `payroll_${data.month}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const downloadPayslip = async (row) => {
    try {
      const res = await api.get(`/payroll/${row.employee_id}/payslip`, {
        params: { month },
        responseType: "blob",
      });
      const blob = new Blob([res.data], { type: "application/pdf" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `payslip_${row.employee_name.replace(/\s+/g, "_")}_${month}.pdf`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      toast.error(formatApiErrorDetail(err.response?.data?.detail) || "Failed to generate payslip");
    }
  };

  return (
    <div className="px-10 md:px-14 py-12">
      <Toaster richColors position="top-center" />
      <div className="flex items-end justify-between mb-10">
        <div>
          <p className="overline">Payroll</p>
          <h1 className="font-display text-4xl md:text-5xl tracking-tighter font-light mt-2">
            Monthly salary
          </h1>
        </div>
        <div className="flex items-center gap-3">
          <input
            type="month"
            value={month}
            onChange={(e) => setMonth(e.target.value)}
            data-testid="payroll-month"
            className="bg-transparent border-b-2 border-[var(--border)] focus:border-[var(--primary)] outline-none py-2"
          />
          <button
            onClick={exportCSV}
            disabled={!data}
            data-testid="payroll-export-csv"
            className="inline-flex items-center gap-2 rounded-full bg-[var(--primary)] hover:bg-[var(--primary-hover)] text-[var(--primary-fg)] px-5 py-2.5 text-sm transition disabled:opacity-50"
          >
            <Download size={14} strokeWidth={1.5} /> Export CSV
          </button>
        </div>
      </div>

      {data && summary && (
        <div className="grid grid-cols-4 gap-4 mb-8">
          <div className="bg-white border border-[var(--border)] rounded-2xl p-5">
            <p className="overline">Total payout</p>
            <div
              className="font-display text-3xl mt-2"
              data-testid="payroll-total-net"
            >
              {fmt(summary.net, data.currency)}
            </div>
            <p className="text-xs text-[var(--muted)] mt-1">
              {summary.headcount} employees · {data.start_date} → {data.end_date}
            </p>
          </div>
          <div className="bg-white border border-[var(--border)] rounded-2xl p-5">
            <p className="overline flex items-center gap-1">
              <TrendingUp size={12} strokeWidth={1.5} className="text-[var(--success)]" />
              Overtime paid
            </p>
            <div className="font-display text-3xl mt-2">
              {fmt(summary.overtimeTotal, data.currency)}
            </div>
            <p className="text-xs text-[var(--muted)] mt-1">
              × {data.overtime_multiplier} multiplier
            </p>
          </div>
          <div className="bg-white border border-[var(--border)] rounded-2xl p-5">
            <p className="overline flex items-center gap-1">
              <TrendingDown size={12} strokeWidth={1.5} className="text-[var(--error)]" />
              Late penalties
            </p>
            <div className="font-display text-3xl mt-2">
              {fmt(summary.penaltyTotal, data.currency)}
            </div>
            <p className="text-xs text-[var(--muted)] mt-1">
              {data.late_penalty_minutes} min / late
            </p>
          </div>
          <div className="bg-white border border-[var(--border)] rounded-2xl p-5">
            <p className="overline">Working days</p>
            <div className="font-display text-3xl mt-2">{data.days_in_month}</div>
            <p className="text-xs text-[var(--muted)] mt-1">in {month}</p>
          </div>
        </div>
      )}

      <div className="bg-white border border-[var(--border)] rounded-2xl overflow-hidden">
        <table className="w-full text-sm" data-testid="payroll-table">
          <thead>
            <tr className="border-b border-[var(--border)]">
              {[
                "Employee",
                "Rate",
                "Worked",
                "Expected",
                "Late",
                "Penalty",
                "Overtime",
                "Net pay",
                "",
              ].map((h) => (
                <th key={h} className="text-left px-6 py-4 overline">
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {loading && (
              <tr>
                <td colSpan="9" className="px-6 py-10 text-center text-[var(--muted)]">
                  Calculating…
                </td>
              </tr>
            )}
            {!loading && data?.rows?.length === 0 && (
              <tr>
                <td colSpan="9" className="px-6 py-10 text-center text-[var(--muted)]">
                  No active employees.
                </td>
              </tr>
            )}
            {!loading &&
              data?.rows?.map((r) => {
                const direction =
                  r.overtime_pay > 0 ? "up" : r.penalty_amount > 0 ? "down" : "flat";
                return (
                  <tr
                    key={r.employee_id}
                    data-testid={`payroll-row-${r.employee_id}`}
                    className="border-b border-[var(--border)] last:border-0 hover:bg-[var(--secondary)]/40"
                  >
                    <td className="px-6 py-4">
                      <div className="font-medium">{r.employee_name}</div>
                      <div className="text-xs text-[var(--muted)]">{r.role}</div>
                    </td>
                    <td className="px-6 py-4 text-[var(--muted)]">
                      {fmt(r.hourly_rate, data.currency)}/h
                    </td>
                    <td className="px-6 py-4">
                      {r.worked_hours}h
                      <div className="text-xs text-[var(--muted)]">
                        {r.days_worked} days
                      </div>
                    </td>
                    <td className="px-6 py-4 text-[var(--muted)]">{r.expected_hours}h</td>
                    <td className="px-6 py-4">
                      {r.late_count > 0 ? (
                        <span className="text-xs px-2 py-1 rounded-full bg-[var(--warning)]/30">
                          {r.late_count}
                        </span>
                      ) : (
                        "—"
                      )}
                    </td>
                    <td className="px-6 py-4 text-[var(--error)]">
                      {r.penalty_amount > 0 ? `−${fmt(r.penalty_amount, data.currency)}` : "—"}
                    </td>
                    <td className="px-6 py-4 text-[var(--success)]">
                      {r.overtime_hours > 0 ? (
                        <>
                          +{fmt(r.overtime_pay, data.currency)}
                          <div className="text-xs text-[var(--muted)]">
                            {r.overtime_hours}h × {data.overtime_multiplier}
                          </div>
                        </>
                      ) : (
                        "—"
                      )}
                    </td>
                    <td className="px-6 py-4 font-display text-lg">
                      <span className="inline-flex items-center gap-2">
                        {direction === "up" && (
                          <TrendingUp size={14} strokeWidth={1.5} className="text-[var(--success)]" />
                        )}
                        {direction === "down" && (
                          <TrendingDown size={14} strokeWidth={1.5} className="text-[var(--error)]" />
                        )}
                        {direction === "flat" && (
                          <Minus size={14} strokeWidth={1.5} className="text-[var(--muted)]" />
                        )}
                        {fmt(r.net_pay, data.currency)}
                      </span>
                    </td>
                    <td className="px-6 py-4 text-right">
                      <button
                        onClick={() => downloadPayslip(r)}
                        data-testid={`payroll-payslip-${r.employee_id}`}
                        className="inline-flex items-center gap-1 text-xs px-3 py-2 rounded-full border border-[var(--border)] hover:border-[var(--primary)] hover:text-[var(--primary)] transition"
                      >
                        <FileText size={12} strokeWidth={1.5} /> Payslip
                      </button>
                    </td>
                  </tr>
                );
              })}
          </tbody>
        </table>
      </div>

      <p className="text-xs text-[var(--muted)] mt-6 max-w-3xl">
        <strong className="text-[var(--text)]">How it works:</strong> Worked hours are summed
        from check-in/out scans. Each late arrival deducts the configured penalty minutes.
        Effective hours up to the monthly target are paid at the base hourly rate; any hours
        beyond the target are paid at the overtime multiplier. Adjust currency, penalty and
        multiplier on the Settings page.
      </p>
    </div>
  );
}
