import { useEffect, useState, useRef } from "react";
import { Bell } from "lucide-react";
import { api, formatApiErrorDetail } from "../lib/api";
import { toast } from "sonner";

const typeStyles = {
  info: "border-[var(--border)]",
  success: "border-[var(--success)]",
  warning: "border-[var(--warning)]",
  error: "border-[var(--error)]",
};

export default function NotificationBell() {
  const [items, setItems] = useState([]);
  const [open, setOpen] = useState(false);
  const ref = useRef(null);

  const load = async () => {
    try {
      const { data } = await api.get("/notifications");
      setItems(data);
    } catch (err) {
      // silent — bell shouldn't disrupt page
    }
  };

  useEffect(() => {
    load();
    const t = setInterval(load, 30000);
    return () => clearInterval(t);
  }, []);

  useEffect(() => {
    const onClickOutside = (e) => {
      if (ref.current && !ref.current.contains(e.target)) setOpen(false);
    };
    document.addEventListener("mousedown", onClickOutside);
    return () => document.removeEventListener("mousedown", onClickOutside);
  }, []);

  const unread = items.filter((n) => !n.read).length;

  const toggle = async () => {
    setOpen((o) => !o);
    if (!open && unread > 0) {
      try {
        await api.post("/notifications/read-all");
        setTimeout(load, 400);
      } catch (err) {
        toast.error(formatApiErrorDetail(err.response?.data?.detail));
      }
    }
  };

  return (
    <div className="relative" ref={ref}>
      <button
        onClick={toggle}
        data-testid="notif-bell"
        className="relative p-2 rounded-full border border-[var(--border)] hover:bg-[var(--secondary)] transition"
        aria-label="Notifications"
      >
        <Bell size={14} strokeWidth={1.5} />
        {unread > 0 && (
          <span
            data-testid="notif-unread-badge"
            className="absolute -top-1 -right-1 min-w-[18px] h-[18px] rounded-full bg-[var(--primary)] text-[var(--primary-fg)] text-[10px] font-semibold flex items-center justify-center px-1"
          >
            {unread}
          </span>
        )}
      </button>

      {open && (
        <div
          data-testid="notif-dropdown"
          className="absolute right-0 mt-2 w-80 bg-white border border-[var(--border)] rounded-2xl shadow-xl z-50 overflow-hidden"
        >
          <div className="px-5 py-4 border-b border-[var(--border)]">
            <p className="overline">Notifications</p>
          </div>
          <div className="max-h-96 overflow-y-auto scroll-clean">
            {items.length === 0 && (
              <div className="px-5 py-10 text-center text-sm text-[var(--muted)]">
                Nothing here yet.
              </div>
            )}
            {items.map((n) => (
              <div
                key={n.id}
                className={`px-5 py-4 border-l-2 ${typeStyles[n.type] || typeStyles.info} ${
                  n.read ? "bg-white" : "bg-[var(--secondary)]/40"
                } border-b border-[var(--border)] last:border-b-0`}
              >
                <div className="text-sm font-medium">{n.title}</div>
                {n.body && <div className="text-xs text-[var(--muted)] mt-1">{n.body}</div>}
                <div className="text-[10px] text-[var(--muted)] mt-2">
                  {new Date(n.created_at).toLocaleString([], {
                    month: "short",
                    day: "numeric",
                    hour: "2-digit",
                    minute: "2-digit",
                  })}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
