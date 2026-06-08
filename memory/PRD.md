# Rosewood Clinic — Attendance System PRD

## Original problem statement
"Help me build a small attendance system for a small clinic where we want to have a fingerprint sensor as a hardware."

## User choices
- Fingerprint approach: web dashboard + **local Python bridge** for the USB sensor.
- Users: **staff only**.
- Auth: simple JWT email/password (admin only).
- Design: **pink and white**, editorial healthcare aesthetic.
- Features: employee management with fingerprint enrollment, dashboard stats, shifts with late thresholds, attendance reports with CSV export.

## Architecture
- **Backend**: FastAPI + Motor/Mongo + bcrypt + PyJWT. Routes under `/api`. JWT via `Authorization: Bearer`.
- **Frontend**: React (CRA) + Tailwind + Shadcn primitives + Recharts + Framer Motion + Sonner. Token in `localStorage`.
- **Bridge**: `/app/fingerprint_bridge/bridge.py` — POSTs scanned fingerprint_ids to `/api/attendance/scan`. Includes simulation mode.

## Pages
1. `/login` — admin split-screen login
2. `/kiosk` — fullscreen clock + pulsing fingerprint scanner (public, demo picker for testing)
3. `/` — dashboard KPIs + 7-day trend + recent activity
4. `/employees` — table CRUD + enroll/reset fingerprint
5. `/reports` — date-range filter + employee filter + CSV export
6. `/shifts` — shifts with start/end + late threshold

## Implemented (Feb 2026)
- JWT auth (login/me) + bcrypt admin seeding from env
- Employee CRUD + simulated fingerprint enrollment endpoint
- Shifts CRUD + default Morning shift seeded
- Attendance scan endpoint (auto check-in/check-out toggle, late detection vs shift)
- Dashboard stats (present/absent/late/on-leave) + 7-day trend
- Reports filter + CSV export
- Kiosk page (clock, animated scanner, simulate-scan picker)
- Local Python bridge script with real-sensor + simulation modes

## Iteration 2 — Feb 8, 2026
- **Real sensor enrollment**: `POST /api/employees/:id/pair-fingerprint` + `enroll.py` CLI captures two scans on the sensor, stores template, pairs id with employee. 409 on duplicate id.
- **Multi-admin RBAC**: `users` collection with roles `admin` | `manager`. Admin-only CRUD at `/api/users`. Manager creates leave requests as `pending`; admin auto-approves. Last-admin / self-delete guards.
- **Leave & holidays**: `/leave` page + `/api/leaves` CRUD. Approved leave overlapping today increases dashboard `on_leave` count. Per-employee `weekly_hours_target` (default 40h) drives a target-vs-actual indicator in Reports.
- **Clinic timezone**: `/settings` page + `/api/settings` + `/api/settings/timezones`. Attendance "today", shift late-detection and dashboard trend all respect the configured IANA timezone (e.g. `Asia/Kolkata`).
- **Theme refresh**: hot pink `#ff0592` (white-on-pink primary buttons, refreshed chart + scanner glow).

## Iteration 3 — Feb 8, 2026 (Payroll)
- **Monthly salary computation**: `GET /api/payroll?month=YYYY-MM` returns per-employee breakdown — worked hours, late penalty, regular pay, overtime pay, net pay.
- Employees now have `hourly_rate`. Settings expose `currency`, `late_penalty_minutes`, `overtime_multiplier`.
- Logic: effective hours = worked − (lates × penalty min). Hours up to expected_hours (weekly_target × days/7) at base rate; overtime hours × rate × multiplier.
- `/payroll` page with month picker, KPI summary (total payout, overtime paid, late penalties), per-employee table and CSV export. 49/49 backend tests, 100% frontend.

## Backlog
- Email/SMS notifications for missed clock-in (Twilio / Resend)
- Holiday auto-fill from public-holiday API per country
- Per-employee leave balance tracking (annual entitlement counter)
- Overlapping leave validation + clinic_name non-empty validation
