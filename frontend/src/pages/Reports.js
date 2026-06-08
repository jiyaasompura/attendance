import { useEffect, useMemo, useState } from "react";
import { api } from "../lib/api";
import { Download, FileSpreadsheet, FileText } from "lucide-react";
import { toast } from "sonner";

function toCSV(rows) {
  const headers = [
    "Date",
    "Employee",
    "Check in",
    "Check out",
    "Work hours",
    "Late",
  ];
  const lines = rows.map((r) =>
    [
      r.date,
      r.employee_name,
      r.check_in ? new Date(r.check_in).toLocaleTimeString() : "",
      r.check_out ? new Date(r.check_out).toLocaleTimeString() : "",
      r.work_minutes != null ? (r.work_minutes / 60).toFixed(2) : "",
      r.is_late ? "Yes" : "No",
    ]
      .map((v) => `"${String(v).replace(/"/g, '""')}"`)
      .join(","),
  );
  return [headers.join(","), ...lines].join("\n");
}

function isoToday() {
  return new Date().toISOString().slice(0, 10);
}
function isoDaysAgo(d) {
  const dt = new Date();
  dt.setDate(dt.getDate() - d);
  return dt.toISOString().slice(0, 10);
}

export default function Reports() {
  const [employees, setEmployees] = useState([]);
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(false);
  const [start, setStart] = useState(isoDaysAgo(7));
  const [end, setEnd] = useState(isoToday());
  const [employeeId, setEmployeeId] = useState("");

  useEffect(() => {
    api.get("/employees").then((r) => setEmployees(r.data));
  }, []);

  const load = async () => {
    setLoading(true);
    try {
      const params = {};
      if (start) params.start = start;
      if (end) params.end = end;
      if (employeeId) params.employee_id = employeeId;
      const { data } = await api.get("/attendance", { params });
      setRows(data);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [start, end, employeeId]);

  const totals = useMemo(() => {
    const work = rows.reduce((acc, r) => acc + (r.work_minutes || 0), 0);
    const late = rows.filter((r) => r.is_late).length;
    return { hours: (work / 60).toFixed(1), late, count: rows.length };
  }, [rows]);

  const targetForRange = useMemo(() => {
    if (!start || !end) return 0;
    const days = Math.max(
      1,
      Math.round((new Date(end) - new Date(start)) / 86400000) + 1,
    );
    const weeks = days / 7;
    if (employeeId) {
      const emp = employees.find((e) => e.id === employeeId);
      return emp ? (emp.weekly_hours_target || 40) * weeks : 0;
    }
    const totalTarget = employees.reduce(
      (acc, e) => acc + (e.weekly_hours_target || 40),
      0,
    );
    return totalTarget * weeks;
  }, [start, end, employeeId, employees]);

  const exportCSV = () => {
    const csv = toCSV(rows);
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `attendance_${start}_to_${end}.csv`;
    link.click();
    URL.revokeObjectURL(url);
  };

  const exportServerFile = async (kind) => {
    try {
      const params = {};
      if (start) params.start = start;
      if (end) params.end = end;
      if (employeeId) params.employee_id = employeeId;
      const res = await api.get(`/reports/attendance.${kind}`, {
        params,
        responseType: "blob",
      });
      const blob = new Blob([res.data], {
        type:
          kind === "xlsx"
            ? "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            : "application/pdf",
      });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `attendance_${start}_to_${end}.${kind}`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      toast.error(`Failed to export ${kind.toUpperCase()}`);
    }
  };

  const setRange = (preset) => {
    if (preset === "today") {
      setStart(isoToday());
      setEnd(isoToday());
    } else if (preset === "week") {
      setStart(isoDaysAgo(7));
      setEnd(isoToday());
    } else if (preset === "month") {
      setStart(isoDaysAgo(30));
      setEnd(isoToday());
    }
  };

  return (
    <div className="px-10 md:px-14 py-12">
      <div className="flex items-end justify-between mb-10">
        <div>
          <p className="overline">Attendance</p>
          <h1 className="font-display text-4xl md:text-5xl tracking-tighter font-light mt-2">
            Reports
          </h1>
        </div>
        <div className="flex items-center gap-2">
        <button
          onClick={exportCSV}
          data-testid="report-export-csv"
          className="inline-flex items-center gap-2 rounded-full border border-[var(--border)] hover:bg-[var(--secondary)] text-sm px-4 py-2.5 transition"
        >
          <Download size={14} strokeWidth={1.5} /> CSV
        </button>
        <button
          onClick={() => exportServerFile("xlsx")}
          data-testid="report-export-xlsx"
          className="inline-flex items-center gap-2 rounded-full border border-[var(--border)] hover:bg-[var(--secondary)] text-sm px-4 py-2.5 transition"
        >
          <FileSpreadsheet size={14} strokeWidth={1.5} /> Excel
        </button>
        <button
          onClick={() => exportServerFile("pdf")}
          data-testid="report-export-pdf"
          className="inline-flex items-center gap-2 rounded-full bg-[var(--primary)] hover:bg-[var(--primary-hover)] text-[var(--primary-fg)] text-sm px-5 py-2.5 transition"
        >
          <FileText size={14} strokeWidth={1.5} /> PDF
        </button>
        </div>
      </div>

      <div className="bg-white border border-[var(--border)] rounded-2xl p-6 mb-6 flex flex-wrap items-end gap-6">
        <div>
          <label className="overline block mb-1">From</label>
          <input
            type="date"
            value={start}
            onChange={(e) => setStart(e.target.value)}
            data-testid="report-date-from"
            className="bg-transparent border-b-2 border-[var(--border)] focus:border-[var(--primary)] outline-none py-1"
          />
        </div>
        <div>
          <label className="overline block mb-1">To</label>
          <input
            type="date"
            value={end}
            onChange={(e) => setEnd(e.target.value)}
            data-testid="report-date-to"
            className="bg-transparent border-b-2 border-[var(--border)] focus:border-[var(--primary)] outline-none py-1"
          />
        </div>
        <div>
          <label className="overline block mb-1">Employee</label>
          <select
            value={employeeId}
            onChange={(e) => setEmployeeId(e.target.value)}
            data-testid="report-employee-filter"
            className="bg-transparent border-b-2 border-[var(--border)] focus:border-[var(--primary)] outline-none py-1"
          >
            <option value="">All employees</option>
            {employees.map((e) => (
              <option key={e.id} value={e.id}>
                {e.name}
              </option>
            ))}
          </select>
        </div>
        <div className="flex gap-2 ml-auto">
          {[
            ["today", "Today"],
            ["week", "Week"],
            ["month", "Month"],
          ].map(([k, l]) => (
            <button
              key={k}
              data-testid={`report-preset-${k}`}
              onClick={() => setRange(k)}
              className="text-xs px-3 py-2 rounded-full border border-[var(--border)] hover:bg-[var(--secondary)] transition"
            >
              {l}
            </button>
          ))}
        </div>
      </div>

      <div className="grid grid-cols-4 gap-4 mb-8">
        <div className="bg-white border border-[var(--border)] rounded-2xl p-5">
          <p className="overline">Records</p>
          <div className="font-display text-3xl mt-2">{totals.count}</div>
        </div>
        <div className="bg-white border border-[var(--border)] rounded-2xl p-5">
          <p className="overline">Total hours</p>
          <div className="font-display text-3xl mt-2">{totals.hours}</div>
        </div>
        <div className="bg-white border border-[var(--border)] rounded-2xl p-5">
          <p className="overline">Target hours</p>
          <div className="font-display text-3xl mt-2" data-testid="report-target-hours">
            {targetForRange.toFixed(0)}
          </div>
          <p className="text-xs text-[var(--muted)] mt-1">
            {targetForRange > 0
              ? `${Math.round((totals.hours / targetForRange) * 100)}% achieved`
              : "—"}
          </p>
        </div>
        <div className="bg-white border border-[var(--border)] rounded-2xl p-5">
          <p className="overline">Late arrivals</p>
          <div className="font-display text-3xl mt-2">{totals.late}</div>
        </div>
      </div>

      <div className="bg-white border border-[var(--border)] rounded-2xl overflow-hidden">
        <table className="w-full text-sm" data-testid="report-table">
          <thead>
            <tr className="border-b border-[var(--border)]">
              {["Date", "Employee", "Check in", "Check out", "Hours", "Late"].map((h) => (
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
            {!loading && rows.length === 0 && (
              <tr>
                <td colSpan="6" className="px-6 py-10 text-center text-[var(--muted)]">
                  No records in selected range.
                </td>
              </tr>
            )}
            {rows.map((r) => (
              <tr key={r.id} className="border-b border-[var(--border)] last:border-0">
                <td className="px-6 py-4">{r.date}</td>
                <td className="px-6 py-4">{r.employee_name}</td>
                <td className="px-6 py-4">
                  {r.check_in
                    ? new Date(r.check_in).toLocaleTimeString([], {
                        hour: "2-digit",
                        minute: "2-digit",
                      })
                    : "—"}
                </td>
                <td className="px-6 py-4">
                  {r.check_out
                    ? new Date(r.check_out).toLocaleTimeString([], {
                        hour: "2-digit",
                        minute: "2-digit",
                      })
                    : "—"}
                </td>
                <td className="px-6 py-4">
                  {r.work_minutes != null ? (r.work_minutes / 60).toFixed(2) : "—"}
                </td>
                <td className="px-6 py-4">
                  {r.is_late ? (
                    <span className="text-xs px-2 py-1 rounded-full bg-[var(--warning)]/30">
                      Late
                    </span>
                  ) : (
                    "—"
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
