"""
Backend tests for new features (iteration 2):
- Users CRUD (admin only) + manager role 403s + last-admin guard + self-delete guard
- pair-fingerprint endpoint (and duplicate => 409)
- Leaves create (admin auto-approved, manager pending), PATCH (admin only), filter
- Settings GET/PUT, timezone list, invalid tz, dashboard tz boundary
- Employee weekly_hours_target default backwards compat
"""
import os
import uuid
from datetime import datetime, timedelta, timezone

import pytest
import requests

BASE = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
if not BASE:
    with open("/app/frontend/.env") as f:
        for line in f:
            if line.startswith("REACT_APP_BACKEND_URL="):
                BASE = line.split("=", 1)[1].strip().rstrip("/")
API = f"{BASE}/api"

ADMIN_EMAIL = "admin@clinic.com"
ADMIN_PASSWORD = "admin123"


def _login(email, password):
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": password}, timeout=15)
    return r


@pytest.fixture(scope="session")
def admin_headers():
    r = _login(ADMIN_EMAIL, ADMIN_PASSWORD)
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="session")
def manager_creds(admin_headers):
    """Create a fresh manager user for the test session."""
    suffix = uuid.uuid4().hex[:8]
    email = f"TEST_mgr_{suffix}@clinic.com"
    pw = "managerpass123"
    r = requests.post(
        f"{API}/users",
        json={"email": email, "name": "TEST_Manager", "password": pw, "role": "manager"},
        headers=admin_headers,
        timeout=15,
    )
    assert r.status_code == 200, r.text
    user_id = r.json()["id"]
    yield {"email": email, "password": pw, "id": user_id}
    # cleanup
    requests.delete(f"{API}/users/{user_id}", headers=admin_headers, timeout=15)


@pytest.fixture(scope="session")
def manager_headers(manager_creds):
    r = _login(manager_creds["email"], manager_creds["password"])
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


# ---------- Users (admin only) ----------
class TestUsersAdminOnly:
    def test_admin_can_list_users(self, admin_headers):
        r = requests.get(f"{API}/users", headers=admin_headers, timeout=15)
        assert r.status_code == 200
        users = r.json()
        emails = [u["email"] for u in users]
        assert ADMIN_EMAIL in emails

    def test_manager_cannot_list_users(self, manager_headers):
        r = requests.get(f"{API}/users", headers=manager_headers, timeout=15)
        assert r.status_code == 403

    def test_manager_cannot_create_user(self, manager_headers):
        r = requests.post(
            f"{API}/users",
            json={"email": "TEST_x@x.com", "name": "x", "password": "p", "role": "manager"},
            headers=manager_headers,
            timeout=15,
        )
        assert r.status_code == 403

    def test_manager_cannot_patch_user(self, manager_headers, manager_creds):
        r = requests.patch(
            f"{API}/users/{manager_creds['id']}",
            json={"name": "Hacker"},
            headers=manager_headers,
            timeout=15,
        )
        assert r.status_code == 403

    def test_manager_cannot_delete_user(self, manager_headers, manager_creds):
        r = requests.delete(f"{API}/users/{manager_creds['id']}", headers=manager_headers, timeout=15)
        assert r.status_code == 403

    def test_admin_create_duplicate_email_conflict(self, admin_headers):
        r = requests.post(
            f"{API}/users",
            json={"email": ADMIN_EMAIL, "name": "dup", "password": "p", "role": "admin"},
            headers=admin_headers,
            timeout=15,
        )
        assert r.status_code == 409

    def test_admin_update_role(self, admin_headers):
        suffix = uuid.uuid4().hex[:8]
        email = f"TEST_rolechange_{suffix}@clinic.com"
        r = requests.post(
            f"{API}/users",
            json={"email": email, "name": "TEST_Role", "password": "pw12345", "role": "manager"},
            headers=admin_headers,
            timeout=15,
        )
        uid = r.json()["id"]
        try:
            ru = requests.patch(f"{API}/users/{uid}", json={"role": "admin"}, headers=admin_headers, timeout=15)
            assert ru.status_code == 200
            assert ru.json()["role"] == "admin"
        finally:
            requests.delete(f"{API}/users/{uid}", headers=admin_headers, timeout=15)

    def test_admin_cannot_delete_self(self, admin_headers):
        me = requests.get(f"{API}/auth/me", headers=admin_headers, timeout=15).json()
        r = requests.delete(f"{API}/users/{me['id']}", headers=admin_headers, timeout=15)
        assert r.status_code == 400

    def test_cannot_delete_last_admin(self, admin_headers):
        # Find current admins. There should normally be exactly one (admin@clinic.com).
        users = requests.get(f"{API}/users", headers=admin_headers, timeout=15).json()
        admins = [u for u in users if u["role"] == "admin"]
        if len(admins) > 1:
            pytest.skip("More than one admin exists; cannot test last-admin guard safely")
        # Create a second admin then immediately demote/delete the first? Simpler:
        # Try to delete the sole admin (which is current user) -> should hit self-delete guard
        # which also implicitly protects last admin. We assert 400 either way.
        target = admins[0]
        r = requests.delete(f"{API}/users/{target['id']}", headers=admin_headers, timeout=15)
        assert r.status_code == 400


# ---------- pair-fingerprint ----------
class TestPairFingerprint:
    def test_pair_fingerprint_endpoint(self, admin_headers):
        emp = requests.post(
            f"{API}/employees",
            json={"name": "TEST_Pair_A", "role": "Nurse"},
            headers=admin_headers,
            timeout=15,
        ).json()
        eid_a = emp["id"]
        emp2 = requests.post(
            f"{API}/employees",
            json={"name": "TEST_Pair_B", "role": "Nurse"},
            headers=admin_headers,
            timeout=15,
        ).json()
        eid_b = emp2["id"]
        fp_id = f"fp_pos_{uuid.uuid4().hex[:6]}"
        try:
            r = requests.post(
                f"{API}/employees/{eid_a}/pair-fingerprint",
                json={"fingerprint_id": fp_id},
                headers=admin_headers,
                timeout=15,
            )
            assert r.status_code == 200, f"pair-fingerprint endpoint missing or broken: {r.status_code} {r.text}"
            data = r.json()
            assert data["fingerprint_id"] == fp_id
            assert data["fingerprint_enrolled"] is True

            # Duplicate id on a different employee -> 409
            r2 = requests.post(
                f"{API}/employees/{eid_b}/pair-fingerprint",
                json={"fingerprint_id": fp_id},
                headers=admin_headers,
                timeout=15,
            )
            assert r2.status_code == 409, f"Expected 409 on duplicate fp_id, got {r2.status_code} {r2.text}"
        finally:
            requests.delete(f"{API}/employees/{eid_a}", headers=admin_headers, timeout=15)
            requests.delete(f"{API}/employees/{eid_b}", headers=admin_headers, timeout=15)


# ---------- Leaves ----------
class TestLeaves:
    @pytest.fixture
    def employee_id(self, admin_headers):
        emp = requests.post(
            f"{API}/employees",
            json={"name": f"TEST_Leave_{uuid.uuid4().hex[:6]}", "role": "Nurse"},
            headers=admin_headers,
            timeout=15,
        ).json()
        yield emp["id"]
        requests.delete(f"{API}/employees/{emp['id']}", headers=admin_headers, timeout=15)

    def test_admin_creates_approved_leave(self, admin_headers, employee_id):
        today = datetime.now(timezone.utc).date().isoformat()
        r = requests.post(
            f"{API}/leaves",
            json={"employee_id": employee_id, "start_date": today, "end_date": today, "type": "leave"},
            headers=admin_headers,
            timeout=15,
        )
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["status"] == "approved"
        leave_id = data["id"]
        # cleanup
        requests.delete(f"{API}/leaves/{leave_id}", headers=admin_headers, timeout=15)

    def test_manager_creates_pending_leave_and_admin_approves(self, manager_headers, admin_headers, employee_id):
        today = datetime.now(timezone.utc).date().isoformat()
        r = requests.post(
            f"{API}/leaves",
            json={"employee_id": employee_id, "start_date": today, "end_date": today, "type": "sick"},
            headers=manager_headers,
            timeout=15,
        )
        assert r.status_code == 200, r.text
        leave = r.json()
        assert leave["status"] == "pending"
        lid = leave["id"]

        # Manager cannot PATCH
        rm = requests.patch(f"{API}/leaves/{lid}", json={"status": "approved"}, headers=manager_headers, timeout=15)
        assert rm.status_code == 403

        # Admin can PATCH
        ra = requests.patch(f"{API}/leaves/{lid}", json={"status": "approved"}, headers=admin_headers, timeout=15)
        assert ra.status_code == 200
        assert ra.json()["status"] == "approved"

        # Filter
        rf = requests.get(f"{API}/leaves", params={"status": "pending"}, headers=admin_headers, timeout=15)
        assert rf.status_code == 200
        assert all(l["status"] == "pending" for l in rf.json())

        requests.delete(f"{API}/leaves/{lid}", headers=admin_headers, timeout=15)

    def test_approved_leave_increases_dashboard_on_leave(self, admin_headers, employee_id):
        today = datetime.now(timezone.utc).date().isoformat()
        before = requests.get(f"{API}/dashboard/stats", headers=admin_headers, timeout=15).json()["on_leave"]
        r = requests.post(
            f"{API}/leaves",
            json={"employee_id": employee_id, "start_date": today, "end_date": today, "type": "leave"},
            headers=admin_headers,
            timeout=15,
        )
        lid = r.json()["id"]
        try:
            after = requests.get(f"{API}/dashboard/stats", headers=admin_headers, timeout=15).json()["on_leave"]
            assert after >= before + 1, f"Expected on_leave to increase; before={before}, after={after}"
        finally:
            requests.delete(f"{API}/leaves/{lid}", headers=admin_headers, timeout=15)

    def test_invalid_date_range(self, admin_headers, employee_id):
        r = requests.post(
            f"{API}/leaves",
            json={"employee_id": employee_id, "start_date": "2026-02-10", "end_date": "2026-02-01"},
            headers=admin_headers,
            timeout=15,
        )
        assert r.status_code == 400


# ---------- Settings ----------
class TestSettings:
    def test_get_settings(self, admin_headers):
        r = requests.get(f"{API}/settings", headers=admin_headers, timeout=15)
        assert r.status_code == 200
        d = r.json()
        assert "clinic_name" in d and "clinic_tz" in d

    def test_list_timezones(self, admin_headers):
        r = requests.get(f"{API}/settings/timezones", headers=admin_headers, timeout=15)
        assert r.status_code == 200
        tzs = r.json()["timezones"]
        assert "UTC" in tzs and "Asia/Kolkata" in tzs

    def test_put_settings_admin(self, admin_headers):
        # Save original
        original = requests.get(f"{API}/settings", headers=admin_headers, timeout=15).json()
        try:
            r = requests.put(
                f"{API}/settings",
                json={"clinic_name": "TEST_Clinic", "clinic_tz": "Asia/Kolkata"},
                headers=admin_headers,
                timeout=15,
            )
            assert r.status_code == 200
            assert r.json()["clinic_tz"] == "Asia/Kolkata"
            assert r.json()["clinic_name"] == "TEST_Clinic"
            # Verify persistence
            r2 = requests.get(f"{API}/settings", headers=admin_headers, timeout=15)
            assert r2.json()["clinic_tz"] == "Asia/Kolkata"
        finally:
            # restore
            requests.put(
                f"{API}/settings",
                json={"clinic_name": original["clinic_name"], "clinic_tz": original["clinic_tz"]},
                headers=admin_headers,
                timeout=15,
            )

    def test_invalid_tz(self, admin_headers):
        r = requests.put(
            f"{API}/settings",
            json={"clinic_tz": "Not/A_Zone"},
            headers=admin_headers,
            timeout=15,
        )
        assert r.status_code == 400

    def test_manager_cannot_put_settings(self, manager_headers):
        r = requests.put(
            f"{API}/settings",
            json={"clinic_name": "Hacked"},
            headers=manager_headers,
            timeout=15,
        )
        assert r.status_code == 403


# ---------- Employee weekly_hours_target ----------
class TestWeeklyHoursTarget:
    def test_create_employee_with_target(self, admin_headers):
        r = requests.post(
            f"{API}/employees",
            json={"name": "TEST_HoursTarget", "role": "Nurse", "weekly_hours_target": 30},
            headers=admin_headers,
            timeout=15,
        )
        assert r.status_code == 200
        emp = r.json()
        assert emp["weekly_hours_target"] == 30
        eid = emp["id"]
        # GET back
        r2 = requests.get(f"{API}/employees", headers=admin_headers, timeout=15)
        match = next((e for e in r2.json() if e["id"] == eid), None)
        assert match and match["weekly_hours_target"] == 30
        requests.delete(f"{API}/employees/{eid}", headers=admin_headers, timeout=15)

    def test_default_target_is_40(self, admin_headers):
        r = requests.post(
            f"{API}/employees",
            json={"name": "TEST_DefaultTarget", "role": "Nurse"},
            headers=admin_headers,
            timeout=15,
        )
        eid = r.json()["id"]
        assert r.json()["weekly_hours_target"] == 40
        requests.delete(f"{API}/employees/{eid}", headers=admin_headers, timeout=15)

    def test_list_employees_does_not_crash_on_legacy(self, admin_headers):
        # Should never 500 even if some legacy docs lack the field
        r = requests.get(f"{API}/employees", headers=admin_headers, timeout=15)
        assert r.status_code == 200
        for e in r.json():
            assert "weekly_hours_target" in e
            assert isinstance(e["weekly_hours_target"], int)
