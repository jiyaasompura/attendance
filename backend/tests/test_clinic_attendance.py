"""
Backend tests for Clinic Attendance API.
Covers: auth, employees CRUD + enroll, shifts, attendance scan toggle,
late detection, public scan endpoint, dashboard stats.
"""
import os
import time
from datetime import datetime, timedelta, timezone

import pytest
import requests

BASE_URL = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") if os.environ.get("REACT_APP_BACKEND_URL") else None
if not BASE_URL:
    # fall back to reading the frontend .env file when tests are run locally
    env_path = "/app/frontend/.env"
    if os.path.exists(env_path):
        with open(env_path) as f:
            for line in f:
                if line.startswith("REACT_APP_BACKEND_URL="):
                    BASE_URL = line.split("=", 1)[1].strip().rstrip("/")

API = f"{BASE_URL}/api"

ADMIN_EMAIL = "admin@clinic.com"
ADMIN_PASSWORD = "admin123"


# ---------- fixtures ----------
@pytest.fixture(scope="session")
def token():
    r = requests.post(f"{API}/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}, timeout=15)
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


@pytest.fixture(scope="session")
def auth_headers(token):
    return {"Authorization": f"Bearer {token}"}


# ---------- auth ----------
class TestAuth:
    def test_login_wrong_password(self):
        r = requests.post(f"{API}/auth/login", json={"email": ADMIN_EMAIL, "password": "wrong"}, timeout=15)
        assert r.status_code == 401

    def test_login_success(self, token):
        assert isinstance(token, str) and len(token) > 20

    def test_me(self, auth_headers):
        r = requests.get(f"{API}/auth/me", headers=auth_headers, timeout=15)
        assert r.status_code == 200
        d = r.json()
        assert d["email"] == ADMIN_EMAIL
        assert d["role"] == "admin"

    def test_me_unauth(self):
        r = requests.get(f"{API}/auth/me", timeout=15)
        assert r.status_code == 401


# ---------- shifts ----------
class TestShifts:
    def test_list_seeded_morning(self, auth_headers):
        r = requests.get(f"{API}/shifts", headers=auth_headers, timeout=15)
        assert r.status_code == 200
        names = [s["name"].lower() for s in r.json()]
        assert "morning" in names

    def test_create_and_delete_shift(self, auth_headers):
        payload = {"name": "TEST_Evening", "start_time": "17:00", "end_time": "23:00", "late_threshold_minutes": 5}
        r = requests.post(f"{API}/shifts", json=payload, headers=auth_headers, timeout=15)
        assert r.status_code == 200, r.text
        sid = r.json()["id"]
        assert r.json()["name"] == "TEST_Evening"

        r2 = requests.get(f"{API}/shifts", headers=auth_headers, timeout=15)
        assert any(s["id"] == sid for s in r2.json())

        rd = requests.delete(f"{API}/shifts/{sid}", headers=auth_headers, timeout=15)
        assert rd.status_code == 200


# ---------- employees ----------
class TestEmployees:
    def test_employees_list_requires_auth(self):
        r = requests.get(f"{API}/employees", timeout=15)
        assert r.status_code == 401

    def test_create_enroll_update_delete(self, auth_headers):
        # CREATE
        payload = {"name": "TEST_Nurse_Alice", "role": "Nurse"}
        r = requests.post(f"{API}/employees", json=payload, headers=auth_headers, timeout=15)
        assert r.status_code == 200, r.text
        emp = r.json()
        eid = emp["id"]
        assert emp["fingerprint_enrolled"] is False

        # GET list contains it
        r2 = requests.get(f"{API}/employees", headers=auth_headers, timeout=15)
        assert any(e["id"] == eid for e in r2.json())

        # ENROLL fingerprint
        re = requests.post(f"{API}/employees/{eid}/enroll-fingerprint", headers=auth_headers, timeout=15)
        assert re.status_code == 200
        enrolled = re.json()
        assert enrolled["fingerprint_enrolled"] is True
        assert enrolled["fingerprint_id"] and enrolled["fingerprint_id"].startswith("fp_")

        # UPDATE
        ru = requests.patch(f"{API}/employees/{eid}", json={"role": "Doctor"}, headers=auth_headers, timeout=15)
        assert ru.status_code == 200
        assert ru.json()["role"] == "Doctor"

        # DELETE
        rd = requests.delete(f"{API}/employees/{eid}", headers=auth_headers, timeout=15)
        assert rd.status_code == 200

    def test_update_missing_employee(self, auth_headers):
        r = requests.patch(f"{API}/employees/nonexistent", json={"role": "Doctor"}, headers=auth_headers, timeout=15)
        assert r.status_code == 404


# ---------- attendance / scan ----------
class TestAttendanceScan:
    def test_scan_unknown_fingerprint(self):
        r = requests.post(f"{API}/attendance/scan", json={"fingerprint_id": "fp_does_not_exist_xyz"}, timeout=15)
        assert r.status_code == 404

    def test_scan_no_auth_required(self, auth_headers):
        # Create + enroll employee
        emp = requests.post(f"{API}/employees", json={"name": "TEST_Scan_Bob", "role": "Nurse"},
                            headers=auth_headers, timeout=15).json()
        eid = emp["id"]
        enrolled = requests.post(f"{API}/employees/{eid}/enroll-fingerprint",
                                 headers=auth_headers, timeout=15).json()
        fp = enrolled["fingerprint_id"]
        try:
            # FIRST scan - check_in (no auth headers!)
            r1 = requests.post(f"{API}/attendance/scan", json={"fingerprint_id": fp}, timeout=15)
            assert r1.status_code == 200, r1.text
            d1 = r1.json()
            assert d1["action"] == "check_in"
            assert d1["employee"]["id"] == eid

            # SECOND scan - check_out
            time.sleep(1)
            r2 = requests.post(f"{API}/attendance/scan", json={"fingerprint_id": fp}, timeout=15)
            assert r2.status_code == 200
            d2 = r2.json()
            assert d2["action"] == "check_out"
            assert "work_minutes" in d2

            # THIRD scan - already complete
            r3 = requests.post(f"{API}/attendance/scan", json={"fingerprint_id": fp}, timeout=15)
            assert r3.status_code == 200
            assert r3.json()["action"] == "already_complete"
        finally:
            requests.delete(f"{API}/employees/{eid}", headers=auth_headers, timeout=15)

    def test_late_detection(self, auth_headers):
        """Create a shift with start time far in the past so scan should mark late."""
        # Shift starting at 00:01 UTC with 1 minute threshold -> any scan during day is late
        shift_payload = {"name": "TEST_VeryEarly", "start_time": "00:01",
                         "end_time": "23:59", "late_threshold_minutes": 1}
        s = requests.post(f"{API}/shifts", json=shift_payload, headers=auth_headers, timeout=15).json()
        sid = s["id"]

        emp = requests.post(f"{API}/employees", json={"name": "TEST_Late_Carol", "role": "Nurse", "shift_id": sid},
                            headers=auth_headers, timeout=15).json()
        eid = emp["id"]

        try:
            enrolled = requests.post(f"{API}/employees/{eid}/enroll-fingerprint",
                                     headers=auth_headers, timeout=15).json()
            fp = enrolled["fingerprint_id"]

            # The current UTC time matters; if test runs right at midnight UTC this can flake.
            now_utc = datetime.now(timezone.utc)
            if now_utc.hour == 0 and now_utc.minute < 3:
                pytest.skip("Near UTC midnight - late detection ambiguous")

            r = requests.post(f"{API}/attendance/scan", json={"fingerprint_id": fp}, timeout=15)
            assert r.status_code == 200, r.text
            d = r.json()
            assert d["action"] == "check_in"
            assert d["is_late"] is True, f"Expected late=True, got: {d}"
        finally:
            requests.delete(f"{API}/employees/{eid}", headers=auth_headers, timeout=15)
            requests.delete(f"{API}/shifts/{sid}", headers=auth_headers, timeout=15)


# ---------- dashboard ----------
class TestDashboard:
    def test_dashboard_stats(self, auth_headers):
        r = requests.get(f"{API}/dashboard/stats", headers=auth_headers, timeout=15)
        assert r.status_code == 200
        d = r.json()
        for k in ["total_employees", "present_today", "absent_today", "on_leave", "late_today", "trend_7d", "recent"]:
            assert k in d
        assert isinstance(d["trend_7d"], list) and len(d["trend_7d"]) == 7

    def test_dashboard_stats_requires_auth(self):
        r = requests.get(f"{API}/dashboard/stats", timeout=15)
        assert r.status_code == 401

    def test_attendance_list_filter(self, auth_headers):
        today = datetime.now(timezone.utc).date().isoformat()
        r = requests.get(f"{API}/attendance", params={"start": today, "end": today},
                         headers=auth_headers, timeout=15)
        assert r.status_code == 200
        assert isinstance(r.json(), list)
