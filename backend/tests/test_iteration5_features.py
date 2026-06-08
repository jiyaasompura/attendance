"""Iteration 5 backend tests (full):
A) Shift detection on /attendance/scan (morning/evening/break/off)
B) Employee self-service (/me/*) + employee_id linkage + 403 on admin endpoints
C) Holidays CRUD + payroll reduction + notify all employees
D) Leave types + paid quota (1/month) + other types bypass
F) Excel + PDF report exports
G) Notifications (late check-in, leave decision, holiday, mark-all-read, limit 50)
"""
import os
import io
import uuid
import asyncio
import pytest
import requests
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

BASE = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
if not BASE:
    with open("/app/frontend/.env") as f:
        for line in f:
            if line.startswith("REACT_APP_BACKEND_URL="):
                BASE = line.split("=", 1)[1].strip().strip('"').rstrip("/")
API = f"{BASE}/api"
ADMIN_EMAIL = "admin@clinic.com"
ADMIN_PASSWORD = "admin123"
DEFAULT_SETTINGS = {
    "clinic_name": "Rosewood Clinic",
    "clinic_tz": "Asia/Kolkata",
    "currency": "INR",
    "late_penalty_minutes": 30,
    "overtime_multiplier": 1.5,
    "working_days": [0, 1, 2, 3, 4],
}


@pytest.fixture(scope="session")
def admin_headers():
    r = requests.post(f"{API}/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}, timeout=15)
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def mongo_db():
    from motor.motor_asyncio import AsyncIOMotorClient
    env = {}
    with open("/app/backend/.env") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    client = AsyncIOMotorClient(env["MONGO_URL"])
    return client[env["DB_NAME"]]


@pytest.fixture(autouse=True)
def reset_settings_after(admin_headers):
    yield
    requests.put(f"{API}/settings", json=DEFAULT_SETTINGS, headers=admin_headers, timeout=15)


def _set_tz(admin_headers, tz: str):
    r = requests.put(f"{API}/settings", json={"clinic_tz": tz}, headers=admin_headers, timeout=15)
    assert r.status_code == 200, r.text


def _pick_tz_for_local_hour(target_hours):
    """Return a TZ name where the *current* local hour ∈ target_hours."""
    now_utc = datetime.now(timezone.utc)
    candidates = [
        "Pacific/Pago_Pago", "Pacific/Honolulu", "America/Anchorage",
        "America/Los_Angeles", "America/Denver", "America/Chicago",
        "America/New_York", "America/Halifax", "America/Sao_Paulo",
        "Atlantic/Azores", "UTC", "Europe/London", "Europe/Paris",
        "Europe/Istanbul", "Asia/Dubai", "Asia/Karachi", "Asia/Kolkata",
        "Asia/Dhaka", "Asia/Bangkok", "Asia/Singapore", "Asia/Tokyo",
        "Australia/Sydney", "Pacific/Guadalcanal", "Pacific/Auckland",
    ]
    for tz in candidates:
        h = now_utc.astimezone(ZoneInfo(tz)).hour
        if h in target_hours:
            return tz
    return None


# ====================================================================
# A) Shift detection on /attendance/scan
# ====================================================================
class TestAttendanceShifts:
    @pytest.mark.asyncio
    async def test_break_window_rejected(self, admin_headers, mongo_db):
        # set tz so local clock is inside 13:00-16:59
        tz = _pick_tz_for_local_hour({13, 14, 15, 16})
        if not tz:
            pytest.skip("No candidate tz currently in break window")
        suffix = uuid.uuid4().hex[:6]
        emp = requests.post(f"{API}/employees",
                            json={"name": f"TEST_Shift_{suffix}", "role": "Nurse", "hourly_rate": 10.0},
                            headers=admin_headers, timeout=15).json()
        fp = f"FP_{suffix}"
        requests.post(f"{API}/employees/{emp['id']}/pair-fingerprint",
                      json={"fingerprint_id": fp}, headers=admin_headers, timeout=15)
        try:
            _set_tz(admin_headers, tz)
            r = requests.post(f"{API}/attendance/scan", json={"fingerprint_id": fp}, timeout=15)
            assert r.status_code == 400, r.text
            assert "outside" in r.json()["detail"].lower() or "shift" in r.json()["detail"].lower()
        finally:
            requests.delete(f"{API}/employees/{emp['id']}", headers=admin_headers, timeout=15)

    @pytest.mark.asyncio
    async def test_off_hours_rejected(self, admin_headers):
        tz = _pick_tz_for_local_hour({0, 1, 2, 3, 4, 5, 6, 7, 8, 21, 22, 23})
        if not tz:
            pytest.skip("No tz currently off-hours")
        suffix = uuid.uuid4().hex[:6]
        emp = requests.post(f"{API}/employees",
                            json={"name": f"TEST_Off_{suffix}", "role": "Nurse", "hourly_rate": 10.0},
                            headers=admin_headers, timeout=15).json()
        fp = f"FP_off_{suffix}"
        requests.post(f"{API}/employees/{emp['id']}/pair-fingerprint",
                      json={"fingerprint_id": fp}, headers=admin_headers, timeout=15)
        try:
            _set_tz(admin_headers, tz)
            r = requests.post(f"{API}/attendance/scan", json={"fingerprint_id": fp}, timeout=15)
            assert r.status_code == 400
        finally:
            requests.delete(f"{API}/employees/{emp['id']}", headers=admin_headers, timeout=15)

    @pytest.mark.asyncio
    async def test_morning_then_evening_two_records(self, admin_headers, mongo_db):
        morning_tz = _pick_tz_for_local_hour({9, 10, 11, 12})
        evening_tz = _pick_tz_for_local_hour({17, 18, 19, 20})
        if not morning_tz or not evening_tz:
            pytest.skip("Need both morning + evening tz candidates")
        suffix = uuid.uuid4().hex[:6]
        emp = requests.post(f"{API}/employees",
                            json={"name": f"TEST_Two_{suffix}", "role": "Nurse", "hourly_rate": 10.0},
                            headers=admin_headers, timeout=15).json()
        fp = f"FP_two_{suffix}"
        requests.post(f"{API}/employees/{emp['id']}/pair-fingerprint",
                      json={"fingerprint_id": fp}, headers=admin_headers, timeout=15)
        try:
            # MORNING check-in
            _set_tz(admin_headers, morning_tz)
            r1 = requests.post(f"{API}/attendance/scan", json={"fingerprint_id": fp}, timeout=15)
            assert r1.status_code == 200, r1.text
            assert r1.json()["shift"] == "morning"
            assert r1.json()["action"] == "check_in"

            # EVENING check-in (same date, different shift)
            _set_tz(admin_headers, evening_tz)
            r2 = requests.post(f"{API}/attendance/scan", json={"fingerprint_id": fp}, timeout=15)
            assert r2.status_code == 200, r2.text
            assert r2.json()["shift"] == "evening"
            assert r2.json()["action"] == "check_in"

            # Two attendance docs created for this employee today
            recs = await mongo_db.attendance.find(
                {"employee_id": emp["id"]}, {"_id": 0}
            ).to_list(10)
            shifts_today = {r["shift"] for r in recs if r.get("shift")}
            assert {"morning", "evening"} <= shifts_today
        finally:
            await mongo_db.attendance.delete_many({"employee_id": emp["id"]})
            requests.delete(f"{API}/employees/{emp['id']}", headers=admin_headers, timeout=15)


# ====================================================================
# B) Employee self-service + admin-only enforcement
# ====================================================================
def _make_employee_user(admin_headers, name_prefix="TEST_EmpUser"):
    suffix = uuid.uuid4().hex[:6]
    emp = requests.post(f"{API}/employees",
                        json={"name": f"{name_prefix}_{suffix}", "role": "Nurse",
                              "hourly_rate": 12.5, "weekly_hours_target": 40},
                        headers=admin_headers, timeout=15).json()
    email = f"test_emp_{suffix}@clinic.com"
    pwd = "Emp1234!"
    u = requests.post(f"{API}/users",
                      json={"email": email, "name": f"User_{suffix}",
                            "password": pwd, "role": "employee",
                            "employee_id": emp["id"]},
                      headers=admin_headers, timeout=15)
    assert u.status_code == 200, u.text
    user = u.json()
    tok = requests.post(f"{API}/auth/login", json={"email": email, "password": pwd}, timeout=15).json()["access_token"]
    return emp, user, {"Authorization": f"Bearer {tok}"}, pwd


class TestEmployeeSelfService:
    def test_create_employee_user_with_link(self, admin_headers):
        emp, user, hdr, _ = _make_employee_user(admin_headers)
        try:
            assert user["role"] == "employee"
            r = requests.get(f"{API}/me/dashboard", headers=hdr, timeout=15)
            assert r.status_code == 200, r.text
            d = r.json()
            assert d["employee"]["id"] == emp["id"]
            assert d["paid_leave_balance"] == 1
            assert d["paid_leave_used"] == 0
        finally:
            requests.delete(f"{API}/users/{user['id']}", headers=admin_headers, timeout=15)
            requests.delete(f"{API}/employees/{emp['id']}", headers=admin_headers, timeout=15)

    def test_employee_blocked_from_admin_endpoints(self, admin_headers):
        emp, user, hdr, _ = _make_employee_user(admin_headers)
        try:
            assert requests.get(f"{API}/users", headers=hdr, timeout=15).status_code == 403
            assert requests.post(f"{API}/holidays",
                                 json={"date": "2099-01-01", "name": "x", "type": "clinic"},
                                 headers=hdr, timeout=15).status_code == 403
            assert requests.put(f"{API}/settings", json={"currency": "USD"},
                                headers=hdr, timeout=15).status_code == 403
        finally:
            requests.delete(f"{API}/users/{user['id']}", headers=admin_headers, timeout=15)
            requests.delete(f"{API}/employees/{emp['id']}", headers=admin_headers, timeout=15)

    @pytest.mark.asyncio
    async def test_me_attendance_and_leaves_scoped(self, admin_headers, mongo_db):
        emp, user, hdr, _ = _make_employee_user(admin_headers)
        # Make another employee + attendance for isolation check
        other = requests.post(f"{API}/employees",
                              json={"name": f"TEST_Other_{uuid.uuid4().hex[:5]}", "role": "Nurse"},
                              headers=admin_headers, timeout=15).json()
        try:
            await mongo_db.attendance.insert_many([
                {"id": str(uuid.uuid4()), "employee_id": emp["id"], "employee_name": emp["name"],
                 "date": "2026-06-02", "shift": "morning",
                 "check_in": "2026-06-02T03:30:00+00:00", "check_out": "2026-06-02T07:30:00+00:00",
                 "is_late": False, "work_minutes": 240, "shift_id": None},
                {"id": str(uuid.uuid4()), "employee_id": other["id"], "employee_name": other["name"],
                 "date": "2026-06-02", "shift": "morning",
                 "check_in": "2026-06-02T03:30:00+00:00", "check_out": "2026-06-02T07:30:00+00:00",
                 "is_late": False, "work_minutes": 240, "shift_id": None},
            ])
            r = requests.get(f"{API}/me/attendance", headers=hdr, timeout=15)
            assert r.status_code == 200
            ids = {x["employee_id"] for x in r.json()}
            assert ids == {emp["id"]}
            # me/leaves empty list initially
            assert requests.get(f"{API}/me/leaves", headers=hdr, timeout=15).status_code == 200
        finally:
            await mongo_db.attendance.delete_many({"employee_id": {"$in": [emp["id"], other["id"]]}})
            requests.delete(f"{API}/users/{user['id']}", headers=admin_headers, timeout=15)
            requests.delete(f"{API}/employees/{emp['id']}", headers=admin_headers, timeout=15)
            requests.delete(f"{API}/employees/{other['id']}", headers=admin_headers, timeout=15)


# ====================================================================
# C) Holidays + payroll reduction + notify all employees
# ====================================================================
class TestHolidays:
    @pytest.mark.asyncio
    async def test_holiday_reduces_payroll_expected_hours(self, admin_headers, mongo_db):
        suffix = uuid.uuid4().hex[:6]
        emp = requests.post(f"{API}/employees",
                            json={"name": f"TEST_HolPay_{suffix}", "role": "Nurse",
                                  "hourly_rate": 10.0, "weekly_hours_target": 40},
                            headers=admin_headers, timeout=15).json()
        # baseline payroll
        base = requests.get(f"{API}/payroll", params={"month": "2026-07"},
                            headers=admin_headers, timeout=15).json()
        base_eff_days = base["effective_working_days"]
        # 2026-07-15 is a Wednesday
        hol = requests.post(f"{API}/holidays",
                            json={"date": "2026-07-15", "name": "Test Holiday", "type": "clinic"},
                            headers=admin_headers, timeout=15)
        assert hol.status_code == 200, hol.text
        hol_id = hol.json()["id"]
        try:
            after = requests.get(f"{API}/payroll", params={"month": "2026-07"},
                                 headers=admin_headers, timeout=15).json()
            assert after["effective_working_days"] == base_eff_days - 1
            row = next(r for r in after["rows"] if r["employee_id"] == emp["id"])
            # expected_hours drops by 8h (40/5)
            base_row = next(r for r in base["rows"] if r["employee_id"] == emp["id"])
            assert abs(base_row["expected_hours"] - row["expected_hours"] - 8.0) < 0.05
        finally:
            requests.delete(f"{API}/holidays/{hol_id}", headers=admin_headers, timeout=15)
            requests.delete(f"{API}/employees/{emp['id']}", headers=admin_headers, timeout=15)

    def test_holiday_creates_notification_for_employees(self, admin_headers):
        emp, user, hdr, _ = _make_employee_user(admin_headers)
        try:
            # baseline unread count
            before = requests.get(f"{API}/notifications", headers=hdr, timeout=15).json()
            before_titles = {n["title"] for n in before}
            r = requests.post(f"{API}/holidays",
                              json={"date": "2099-12-25", "name": "TEST_XMAS", "type": "clinic"},
                              headers=admin_headers, timeout=15)
            assert r.status_code == 200
            hol_id = r.json()["id"]
            try:
                after = requests.get(f"{API}/notifications", headers=hdr, timeout=15).json()
                new = [n for n in after if n["title"] not in before_titles]
                assert any("2099-12-25" in n["title"] for n in new), new
                hol_notif = next(n for n in new if "2099-12-25" in n["title"])
                assert hol_notif["type"] == "info"
                assert hol_notif["read"] is False
            finally:
                requests.delete(f"{API}/holidays/{hol_id}", headers=admin_headers, timeout=15)
        finally:
            requests.delete(f"{API}/users/{user['id']}", headers=admin_headers, timeout=15)
            requests.delete(f"{API}/employees/{emp['id']}", headers=admin_headers, timeout=15)


# ====================================================================
# D) Leave types + paid quota
# ====================================================================
class TestLeaveQuota:
    def test_paid_quota_one_per_month(self, admin_headers):
        suffix = uuid.uuid4().hex[:6]
        emp = requests.post(f"{API}/employees",
                            json={"name": f"TEST_Leave_{suffix}", "role": "Nurse"},
                            headers=admin_headers, timeout=15).json()
        try:
            r1 = requests.post(f"{API}/leaves",
                               json={"employee_id": emp["id"], "start_date": "2099-05-04",
                                     "end_date": "2099-05-04", "type": "paid", "reason": "t1"},
                               headers=admin_headers, timeout=15)
            assert r1.status_code == 200, r1.text
            r2 = requests.post(f"{API}/leaves",
                               json={"employee_id": emp["id"], "start_date": "2099-05-20",
                                     "end_date": "2099-05-20", "type": "paid", "reason": "t2"},
                               headers=admin_headers, timeout=15)
            assert r2.status_code == 400
            assert "quota" in r2.json()["detail"].lower()
            # Other types must bypass quota
            for lt in ["unpaid", "emergency", "medical"]:
                r = requests.post(f"{API}/leaves",
                                  json={"employee_id": emp["id"], "start_date": "2099-05-21",
                                        "end_date": "2099-05-21", "type": lt, "reason": lt},
                                  headers=admin_headers, timeout=15)
                assert r.status_code == 200, f"{lt}: {r.text}"
                requests.delete(f"{API}/leaves/{r.json()['id']}", headers=admin_headers, timeout=15)
            # Different month → new paid leave OK
            r3 = requests.post(f"{API}/leaves",
                               json={"employee_id": emp["id"], "start_date": "2099-06-04",
                                     "end_date": "2099-06-04", "type": "paid", "reason": "ok"},
                               headers=admin_headers, timeout=15)
            assert r3.status_code == 200, r3.text
            requests.delete(f"{API}/leaves/{r3.json()['id']}", headers=admin_headers, timeout=15)
            requests.delete(f"{API}/leaves/{r1.json()['id']}", headers=admin_headers, timeout=15)
        finally:
            requests.delete(f"{API}/employees/{emp['id']}", headers=admin_headers, timeout=15)


# ====================================================================
# F) Excel & PDF exports
# ====================================================================
class TestReportExports:
    def test_xlsx_export(self, admin_headers):
        r = requests.get(f"{API}/reports/attendance.xlsx",
                         params={"start": "2026-06-01", "end": "2026-06-30"},
                         headers=admin_headers, timeout=30)
        assert r.status_code == 200
        assert r.headers["content-type"].startswith(
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        assert len(r.content) > 200
        # Sniff XLSX zip magic (PK\x03\x04)
        assert r.content[:4] == b"PK\x03\x04"

    def test_pdf_export(self, admin_headers):
        r = requests.get(f"{API}/reports/attendance.pdf",
                         params={"start": "2026-06-01", "end": "2026-06-30"},
                         headers=admin_headers, timeout=30)
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("application/pdf")
        assert r.content.startswith(b"%PDF-")
        assert len(r.content) > 500

    def test_xlsx_filter_by_employee(self, admin_headers):
        suffix = uuid.uuid4().hex[:6]
        emp = requests.post(f"{API}/employees",
                            json={"name": f"TEST_Rep_{suffix}", "role": "Nurse"},
                            headers=admin_headers, timeout=15).json()
        try:
            r = requests.get(f"{API}/reports/attendance.xlsx",
                             params={"employee_id": emp["id"]},
                             headers=admin_headers, timeout=30)
            assert r.status_code == 200
            assert r.headers["content-type"].startswith(
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        finally:
            requests.delete(f"{API}/employees/{emp['id']}", headers=admin_headers, timeout=15)

    def test_reports_require_auth(self):
        assert requests.get(f"{API}/reports/attendance.xlsx", timeout=15).status_code == 401
        assert requests.get(f"{API}/reports/attendance.pdf", timeout=15).status_code == 401


# ====================================================================
# G) Notifications
# ====================================================================
class TestNotifications:
    def test_leave_decision_notifications(self, admin_headers):
        emp, user, hdr, _ = _make_employee_user(admin_headers)
        try:
            # employee files leave → no notif created yet (admin path only notifies)
            r_create = requests.post(f"{API}/leaves",
                                     json={"employee_id": emp["id"], "start_date": "2099-04-04",
                                           "end_date": "2099-04-04", "type": "unpaid", "reason": "x"},
                                     headers=hdr, timeout=15)
            assert r_create.status_code == 200
            leave_id = r_create.json()["id"]
            # Admin approves
            requests.patch(f"{API}/leaves/{leave_id}",
                           json={"status": "approved"}, headers=admin_headers, timeout=15)
            notifs = requests.get(f"{API}/notifications", headers=hdr, timeout=15).json()
            approved = [n for n in notifs if "approved" in n["title"].lower()]
            assert approved, notifs
            assert approved[0]["type"] == "success"

            # Reject another leave
            r2 = requests.post(f"{API}/leaves",
                               json={"employee_id": emp["id"], "start_date": "2099-04-10",
                                     "end_date": "2099-04-10", "type": "unpaid"},
                               headers=hdr, timeout=15).json()
            requests.patch(f"{API}/leaves/{r2['id']}",
                           json={"status": "rejected"}, headers=admin_headers, timeout=15)
            notifs2 = requests.get(f"{API}/notifications", headers=hdr, timeout=15).json()
            rejected = [n for n in notifs2 if "rejected" in n["title"].lower()]
            assert rejected
            assert rejected[0]["type"] == "warning"
            requests.delete(f"{API}/leaves/{leave_id}", headers=admin_headers, timeout=15)
            requests.delete(f"{API}/leaves/{r2['id']}", headers=admin_headers, timeout=15)
        finally:
            requests.delete(f"{API}/users/{user['id']}", headers=admin_headers, timeout=15)
            requests.delete(f"{API}/employees/{emp['id']}", headers=admin_headers, timeout=15)

    def test_list_limit_50_and_sorted_desc(self, admin_headers):
        emp, user, hdr, _ = _make_employee_user(admin_headers)
        try:
            # Bulk insert 60 notifications via mongo to verify limit & order
            from pymongo import MongoClient
            env = {}
            with open("/app/backend/.env") as f:
                for line in f:
                    line = line.strip()
                    if not line or "=" not in line:
                        continue
                    k, v = line.split("=", 1)
                    env[k.strip()] = v.strip().strip('"').strip("'")
            mc = MongoClient(env["MONGO_URL"])[env["DB_NAME"]]
            docs = []
            for i in range(60):
                docs.append({
                    "id": str(uuid.uuid4()),
                    "user_id": user["id"],
                    "title": f"TEST_n{i:02d}",
                    "body": None,
                    "type": "info",
                    "read": False,
                    "created_at": f"2026-01-{(i % 28) + 1:02d}T{i % 24:02d}:00:00+00:00",
                })
            mc.notifications.insert_many(docs)
            r = requests.get(f"{API}/notifications", headers=hdr, timeout=15)
            assert r.status_code == 200
            data = r.json()
            assert len(data) <= 50
            # Sorted desc by created_at
            ts = [n["created_at"] for n in data]
            assert ts == sorted(ts, reverse=True)
        finally:
            mc.notifications.delete_many({"user_id": user["id"]})
            requests.delete(f"{API}/users/{user['id']}", headers=admin_headers, timeout=15)
            requests.delete(f"{API}/employees/{emp['id']}", headers=admin_headers, timeout=15)

    def test_mark_all_read(self, admin_headers):
        emp, user, hdr, _ = _make_employee_user(admin_headers)
        try:
            # Generate 1 notification via holiday
            r = requests.post(f"{API}/holidays",
                              json={"date": "2099-11-01", "name": "TEST_NoRead", "type": "clinic"},
                              headers=admin_headers, timeout=15)
            hol_id = r.json()["id"]
            try:
                before = requests.get(f"{API}/notifications", headers=hdr, timeout=15).json()
                unread = [n for n in before if not n["read"]]
                assert unread
                ack = requests.post(f"{API}/notifications/read-all", headers=hdr, timeout=15)
                assert ack.status_code == 200
                after = requests.get(f"{API}/notifications", headers=hdr, timeout=15).json()
                assert all(n["read"] for n in after)
            finally:
                requests.delete(f"{API}/holidays/{hol_id}", headers=admin_headers, timeout=15)
        finally:
            requests.delete(f"{API}/users/{user['id']}", headers=admin_headers, timeout=15)
            requests.delete(f"{API}/employees/{emp['id']}", headers=admin_headers, timeout=15)


# ====================================================================
# Regression: existing admin flows still work
# ====================================================================
class TestRegression:
    def test_admin_login(self):
        r = requests.post(f"{API}/auth/login",
                          json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}, timeout=15)
        assert r.status_code == 200
        assert "access_token" in r.json()

    def test_settings_defaults(self, admin_headers):
        d = requests.get(f"{API}/settings", headers=admin_headers, timeout=15).json()
        assert d["currency"] == "INR"
        assert d["clinic_tz"] in ("Asia/Kolkata", "Asia/Calcutta")
        assert d["working_days"] == [0, 1, 2, 3, 4]

    def test_employees_crud(self, admin_headers):
        suffix = uuid.uuid4().hex[:6]
        r = requests.post(f"{API}/employees",
                          json={"name": f"TEST_Reg_{suffix}", "role": "Doctor", "hourly_rate": 22.0},
                          headers=admin_headers, timeout=15)
        assert r.status_code == 200
        eid = r.json()["id"]
        try:
            g = requests.get(f"{API}/employees", headers=admin_headers, timeout=15)
            assert g.status_code == 200
            assert any(e["id"] == eid for e in g.json())
            p = requests.patch(f"{API}/employees/{eid}",
                               json={"hourly_rate": 25.0}, headers=admin_headers, timeout=15)
            assert p.status_code == 200
            assert p.json()["hourly_rate"] == 25.0
        finally:
            requests.delete(f"{API}/employees/{eid}", headers=admin_headers, timeout=15)
