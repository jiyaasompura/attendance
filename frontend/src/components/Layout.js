import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";
import {
  LogOut,
  LayoutDashboard,
  Users as UsersIcon,
  FileBarChart,
  Clock,
  Fingerprint,
  CalendarHeart,
  ShieldCheck,
  Settings as SettingsIcon,
  Coins,
  CalendarDays,
  User,
} from "lucide-react";
import { useAuth } from "../contexts/AuthContext";
import NotificationBell from "./NotificationBell";

const adminItems = [
  { to: "/", label: "Overview", icon: LayoutDashboard, testid: "nav-dashboard" },
  { to: "/employees", label: "Employees", icon: UsersIcon, testid: "nav-employees" },
  { to: "/leave", label: "Leave", icon: CalendarHeart, testid: "nav-leave" },
  { to: "/holidays", label: "Holidays", icon: CalendarDays, testid: "nav-holidays" },
  { to: "/reports", label: "Reports", icon: FileBarChart, testid: "nav-reports" },
  { to: "/payroll", label: "Payroll", icon: Coins, testid: "nav-payroll" },
  { to: "/shifts", label: "Shifts", icon: Clock, testid: "nav-shifts" },
  { to: "/users", label: "Users", icon: ShieldCheck, testid: "nav-users", adminOnly: true },
  { to: "/settings", label: "Settings", icon: SettingsIcon, testid: "nav-settings", adminOnly: true },
];

const employeeItems = [
  { to: "/me", label: "My dashboard", icon: User, testid: "nav-me" },
];

export default function Layout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const isEmployee = user?.role === "employee";
  const navItems = isEmployee
    ? employeeItems
    : adminItems.filter((item) => !item.adminOnly || user?.role === "admin");

  const handleLogout = () => {
    logout();
    navigate("/login");
  };

  return (
    <div className="min-h-screen flex bg-[var(--bg)] grain">
      <aside className="w-64 shrink-0 border-r border-[var(--border)] bg-white/60 backdrop-blur-sm flex flex-col">
        <div className="px-8 py-10">
          <Link to="/" className="flex items-center gap-2" data-testid="brand-link">
            <div className="w-8 h-8 rounded-full bg-[var(--primary)] flex items-center justify-center">
              <Fingerprint size={18} strokeWidth={1.5} className="text-[var(--primary-fg)]" />
            </div>
            <div>
              <div className="font-display text-lg leading-none">Rosewood</div>
              <div className="overline mt-1">Clinic Attendance</div>
            </div>
          </Link>
        </div>
        <nav className="flex-1 px-4 space-y-1">
          {navItems.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to === "/"}
              data-testid={item.testid}
              className={({ isActive }) =>
                `flex items-center gap-3 px-4 py-3 rounded-full text-sm transition ${
                  isActive
                    ? "bg-[var(--secondary)] text-[var(--text)]"
                    : "text-[var(--muted)] hover:text-[var(--text)] hover:bg-[var(--secondary)]/60"
                }`
              }
            >
              <item.icon size={16} strokeWidth={1.5} />
              {item.label}
            </NavLink>
          ))}
        </nav>
        <div className="px-6 py-6 border-t border-[var(--border)]">
          <div className="text-sm text-[var(--text)]">{user?.name}</div>
          <div className="text-xs text-[var(--muted)] mb-1">{user?.email}</div>
          <div className="text-[10px] uppercase tracking-widest text-[var(--primary)] mb-3">
            {user?.role}
          </div>
          <div className="flex items-center gap-2">
            <Link
              to="/kiosk"
              data-testid="open-kiosk-btn"
              className="text-xs px-3 py-2 rounded-full border border-[var(--border)] hover:bg-[var(--secondary)] transition"
            >
              Open Kiosk
            </Link>
            <button
              data-testid="logout-btn"
              onClick={handleLogout}
              className="text-xs px-3 py-2 rounded-full border border-[var(--border)] hover:bg-[var(--secondary)] inline-flex items-center gap-1 transition"
            >
              <LogOut size={12} strokeWidth={1.5} /> Sign out
            </button>
          </div>
        </div>
      </aside>
      <main className="flex-1 overflow-x-hidden">
        <div className="flex items-center justify-end px-10 pt-6">
          <NotificationBell />
        </div>
        <Outlet />
      </main>
    </div>
  );
}
