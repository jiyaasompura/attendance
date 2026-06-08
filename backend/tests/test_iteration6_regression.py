"""Iteration 6 regression: backend changes since iteration 5
(a) POST /api/users role=employee without employee_id -> 400
(b) Paid-leave quota uses first-of-next-month exclusive upper bound (no lex-sort fragility)
(c) Holiday creation still fans-out notifications
"""
import os
import uuid
import requests
import pytest

BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
ADMIN = {"email": "admin@clinic.com", "password": "admin123"}


@pytest.fixture(scope="module")
def admin():
    s = requests.Session()
    r = s.post(f"{BASE}/api/auth/login", json=ADMIN, timeout=10)
    assert r.status_code == 200, r.text
    s.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    return s


# (a) create_user enforcement
class TestEmployeeIdRequired:
    def test_post_users_employee_role_without_employee_id_400(self, admin):
        uniq = uuid.uuid4().hex[:8]
        payload = {
            "name": f"TEST_emp_{uniq}",
            "email": f"test_emp_{uniq}@clinic.com",
            "password": "passw0rd!",
            "role": "employee",
            # employee_id intentionally omitted
        }
        r = admin.post(f"{BASE}/api/users", json=payload, timeout=10)
        assert r.status_code == 400, f"Expected 400, got {r.status_code}: {r.text}"
        body = r.json()
        # Some error key (detail) describes employee_id requirement
        msg = str(body).lower()
        assert "employee" in msg, f"Error msg should mention employee link: {body}"

    def test_post_users_admin_role_without_employee_id_ok(self, admin):
        uniq = uuid.uuid4().hex[:8]
        payload = {
            "name": f"TEST_admin_{uniq}",
            "email": f"test_admin_{uniq}@clinic.com",
            "password": "passw0rd!",
            "role": "admin",
        }
        r = admin.post(f"{BASE}/api/users", json=payload, timeout=10)
        assert r.status_code in (200, 201), r.text
        uid = r.json().get("id")
        if uid:
            admin.delete(f"{BASE}/api/users/{uid}", timeout=10)


# (b) paid-leave quota: month boundary
class TestPaidLeaveQuotaBoundary:
    def test_paid_quota_blocks_second_in_same_month_and_allows_next_month(self, admin):
        # create a TEST employee
        uniq = uuid.uuid4().hex[:8]
        r = admin.post(
            f"{BASE}/api/employees",
            json={"name": f"TEST_quota_{uniq}", "role": "Nurse", "monthly_salary": 30000},
            timeout=10,
        )
        assert r.status_code in (200, 201), r.text
        emp_id = r.json()["id"]
        try:
            # 1st paid leave Feb 2026 (28-day month — boundary edge case)
            r1 = admin.post(
                f"{BASE}/api/leaves",
                json={
                    "employee_id": emp_id,
                    "start_date": "2026-02-10",
                    "end_date": "2026-02-10",
                    "type": "paid",
                    "reason": "TEST first",
                },
                timeout=10,
            )
            assert r1.status_code in (200, 201), r1.text
            lid1 = r1.json()["id"]

            # 2nd paid leave same month, even on the 28th (last day) — must be blocked
            r2 = admin.post(
                f"{BASE}/api/leaves",
                json={
                    "employee_id": emp_id,
                    "start_date": "2026-02-28",
                    "end_date": "2026-02-28",
                    "type": "paid",
                    "reason": "TEST second",
                },
                timeout=10,
            )
            assert r2.status_code == 400, f"Should block 2nd paid leave: {r2.status_code} {r2.text}"

            # Next month — must be allowed (proves upper bound is first-of-next-month exclusive)
            r3 = admin.post(
                f"{BASE}/api/leaves",
                json={
                    "employee_id": emp_id,
                    "start_date": "2026-03-01",
                    "end_date": "2026-03-01",
                    "type": "paid",
                    "reason": "TEST march",
                },
                timeout=10,
            )
            assert r3.status_code in (200, 201), f"Next-month paid should be OK: {r3.text}"
            lid3 = r3.json()["id"]

            # cleanup leaves
            admin.delete(f"{BASE}/api/leaves/{lid1}", timeout=10)
            admin.delete(f"{BASE}/api/leaves/{lid3}", timeout=10)
        finally:
            admin.delete(f"{BASE}/api/employees/{emp_id}", timeout=10)


# (c) holiday fan-out notifications (regression smoke)
class TestHolidayFanout:
    def test_holiday_creates_notifications(self, admin):
        # need at least one employee-role user
        uniq = uuid.uuid4().hex[:8]
        # create employee + linked user
        re = admin.post(
            f"{BASE}/api/employees",
            json={"name": f"TEST_fan_{uniq}", "role": "Nurse", "monthly_salary": 30000},
            timeout=10,
        )
        assert re.status_code in (200, 201), re.text
        emp_id = re.json()["id"]
        ru = admin.post(
            f"{BASE}/api/users",
            json={
                "name": f"TEST_fan_user_{uniq}",
                "email": f"test_fan_{uniq}@clinic.com",
                "password": "passw0rd!",
                "role": "employee",
                "employee_id": emp_id,
            },
            timeout=10,
        )
        assert ru.status_code in (200, 201), ru.text
        user_id = ru.json()["id"]
        try:
            # Login as that employee user to count notifications later
            s2 = requests.Session()
            lr = s2.post(
                f"{BASE}/api/auth/login",
                json={"email": f"test_fan_{uniq}@clinic.com", "password": "passw0rd!"},
                timeout=10,
            )
            assert lr.status_code == 200, lr.text
            s2.headers["Authorization"] = f"Bearer {lr.json()['access_token']}"

            before = s2.get(f"{BASE}/api/notifications", timeout=10).json()
            before_count = len(before)

            hr = admin.post(
                f"{BASE}/api/holidays",
                json={"date": "2026-12-25", "name": f"TEST_h_{uniq}", "type": "clinic"},
                timeout=10,
            )
            assert hr.status_code in (200, 201), hr.text
            hid = hr.json()["id"]

            after = s2.get(f"{BASE}/api/notifications", timeout=10).json()
            assert len(after) >= before_count + 1, "Holiday should fan-out a notification"

            admin.delete(f"{BASE}/api/holidays/{hid}", timeout=10)
        finally:
            admin.delete(f"{BASE}/api/users/{user_id}", timeout=10)
            admin.delete(f"{BASE}/api/employees/{emp_id}", timeout=10)
