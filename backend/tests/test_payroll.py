"""
Backend tests for iteration-3 payroll feature.
- GET /api/payroll defaults month, requires auth, validates format
- Deterministic math via direct mongo insertion of attendance records
- Effective <= expected -> no overtime
- Settings range validation + clinic_name empty rejection
- Employee hourly_rate accepted + default 0.0
"""
import os
import uuid
from datetime import datetime, timezone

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


@pytest.fixture(scope="session")
def admin_headers():
    r = requests.post(f"{API}/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}, timeout=15)
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def mongo_db():
    from motor.motor_asyncio import AsyncIOMotorClient
    # Load backend .env for MONGO_URL/DB_NAME
    env = {}
    with open("/app/backend/.env") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    client = AsyncIOMotorClient(env["MONGO_URL"])
    db = client[env["DB_NAME"]]
    return db


# ---------- Settings validation ----------
class TestSettingsValidation:
    def test_currency_late_overtime_persist(self, admin_headers):
        orig = requests.get(f"{API}/settings", headers=admin_headers, timeout=15).json()
        try:
            r = requests.put(
                f"{API}/settings",
                json={"currency": "EUR", "late_penalty_minutes": 45, "overtime_multiplier": 2.0},
                headers=admin_headers, timeout=15,
            )
            assert r.status_code == 200, r.text
            d = r.json()
            assert d["currency"] == "EUR"
            assert d["late_penalty_minutes"] == 45
            assert d["overtime_multiplier"] == 2.0
            # GET verifies persistence
            r2 = requests.get(f"{API}/settings", headers=admin_headers, timeout=15).json()
            assert r2["currency"] == "EUR"
            assert r2["late_penalty_minutes"] == 45
            assert r2["overtime_multiplier"] == 2.0
        finally:
            requests.put(
                f"{API}/settings",
                json={
                    "currency": orig.get("currency", "USD"),
                    "late_penalty_minutes": orig.get("late_penalty_minutes", 30),
                    "overtime_multiplier": orig.get("overtime_multiplier", 1.5),
                },
                headers=admin_headers, timeout=15,
            )

    def test_late_penalty_out_of_range(self, admin_headers):
        r = requests.put(f"{API}/settings", json={"late_penalty_minutes": 999}, headers=admin_headers, timeout=15)
        assert r.status_code == 400
        r = requests.put(f"{API}/settings", json={"late_penalty_minutes": -1}, headers=admin_headers, timeout=15)
        assert r.status_code == 400

    def test_overtime_multiplier_out_of_range(self, admin_headers):
        r = requests.put(f"{API}/settings", json={"overtime_multiplier": 0.5}, headers=admin_headers, timeout=15)
        assert r.status_code == 400
        r = requests.put(f"{API}/settings", json={"overtime_multiplier": 6.0}, headers=admin_headers, timeout=15)
        assert r.status_code == 400

    def test_clinic_name_empty_rejected(self, admin_headers):
        r = requests.put(f"{API}/settings", json={"clinic_name": ""}, headers=admin_headers, timeout=15)
        assert r.status_code == 400
        r2 = requests.put(f"{API}/settings", json={"clinic_name": "   "}, headers=admin_headers, timeout=15)
        assert r2.status_code == 400


# ---------- Employee hourly_rate ----------
class TestEmployeeHourlyRate:
    def test_default_rate_zero(self, admin_headers):
        r = requests.post(f"{API}/employees", json={"name": "TEST_RateDefault", "role": "Nurse"},
                          headers=admin_headers, timeout=15)
        assert r.status_code == 200
        emp = r.json()
        assert emp["hourly_rate"] == 0.0
        requests.delete(f"{API}/employees/{emp['id']}", headers=admin_headers, timeout=15)

    def test_create_with_rate(self, admin_headers):
        r = requests.post(f"{API}/employees",
                          json={"name": "TEST_Rate25", "role": "Nurse", "hourly_rate": 25.0},
                          headers=admin_headers, timeout=15)
        assert r.status_code == 200, r.text
        emp = r.json()
        assert emp["hourly_rate"] == 25.0
        eid = emp["id"]
        # GET back
        r2 = requests.get(f"{API}/employees", headers=admin_headers, timeout=15).json()
        m = next((e for e in r2 if e["id"] == eid), None)
        assert m and m["hourly_rate"] == 25.0
        requests.delete(f"{API}/employees/{eid}", headers=admin_headers, timeout=15)


# ---------- Payroll endpoint basics ----------
class TestPayrollBasics:
    def test_payroll_requires_auth(self):
        r = requests.get(f"{API}/payroll", timeout=15)
        assert r.status_code == 401

    def test_payroll_invalid_month_format(self, admin_headers):
        r = requests.get(f"{API}/payroll", params={"month": "2026/06"}, headers=admin_headers, timeout=15)
        assert r.status_code == 400
        assert "YYYY-MM" in r.json().get("detail", "")

        r2 = requests.get(f"{API}/payroll", params={"month": "bad"}, headers=admin_headers, timeout=15)
        assert r2.status_code == 400

    def test_payroll_default_month(self, admin_headers):
        r = requests.get(f"{API}/payroll", headers=admin_headers, timeout=15)
        assert r.status_code == 200, r.text
        d = r.json()
        # Default month equals current clinic month
        assert "month" in d and len(d["month"]) == 7
        assert "rows" in d and isinstance(d["rows"], list)
        assert "total_net_pay" in d
        assert "currency" in d
        # Inactive employees must NOT appear
        # (we don't have inactives here, but rows is per-employee active list)


# ---------- Deterministic math ----------
@pytest.mark.asyncio
async def test_payroll_deterministic_math(admin_headers, mongo_db):
    """25 days x 8h with 3 late days, rate=20 -> regular=3428.60, overtime=812.10, net=4240.70.
    Expected_hours = 40 * 30/7 = 171.428... -> rounded 171.43.
    Penalty = 3*30 = 90 min => effective = 25*480 - 90 = 11910 min = 198.5h.
    Overtime hours = 198.5 - 171.43 = 27.07 (using rounded expected).
    Regular pay = 171.43 * 20 = 3428.60
    Overtime pay = 27.07 * 20 * 1.5 = 812.10
    Net = 4240.70.
    Uses settings defaults: late_penalty=30, overtime_mult=1.5
    """
    # Ensure default settings
    requests.put(f"{API}/settings",
                 json={"late_penalty_minutes": 30, "overtime_multiplier": 1.5, "currency": "USD"},
                 headers=admin_headers, timeout=15)

    # Create deterministic employee with rate=20, weekly_target=40
    suffix = uuid.uuid4().hex[:6]
    r = requests.post(f"{API}/employees",
                      json={"name": f"TEST_Pay_{suffix}", "role": "Nurse",
                            "hourly_rate": 20.0, "weekly_hours_target": 40},
                      headers=admin_headers, timeout=15)
    assert r.status_code == 200, r.text
    emp = r.json()
    eid = emp["id"]

    # Insert 25 attendance docs for June 2026 (30 days) - first 25 days, days 1..25
    # 3 of them late (days 1,2,3).
    docs = []
    for day in range(1, 26):
        date_iso = f"2026-06-{day:02d}"
        is_late = day <= 3
        docs.append({
            "id": str(uuid.uuid4()),
            "employee_id": eid,
            "employee_name": emp["name"],
            "date": date_iso,
            "check_in": f"2026-06-{day:02d}T09:00:00+00:00",
            "check_out": f"2026-06-{day:02d}T17:00:00+00:00",
            "is_late": is_late,
            "work_minutes": 480,
            "shift_id": None,
        })
    await mongo_db.attendance.insert_many(docs)

    try:
        r = requests.get(f"{API}/payroll", params={"month": "2026-06"}, headers=admin_headers, timeout=15)
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["month"] == "2026-06"
        assert data["start_date"] == "2026-06-01"
        assert data["end_date"] == "2026-06-30"
        assert data["days_in_month"] == 30

        row = next((x for x in data["rows"] if x["employee_id"] == eid), None)
        assert row is not None, "Test employee row missing in payroll"

        # Math assertions
        assert row["worked_hours"] == 200.0  # 25*8
        assert row["late_count"] == 3
        assert row["penalty_minutes"] == 90
        assert row["effective_hours"] == 198.5
        # Iteration 5: working-days scaling. June 2026 Mon-Fri = 22 days → 176h.
        assert row["expected_hours"] == 176.0
        assert row["regular_hours"] == 176.0
        assert row["overtime_hours"] == 22.5
        assert row["regular_pay"] == 3520.0
        assert row["overtime_pay"] == 675.0
        assert row["net_pay"] == 4195.0
    finally:
        # Cleanup attendance + employee
        await mongo_db.attendance.delete_many({"employee_id": eid})
        requests.delete(f"{API}/employees/{eid}", headers=admin_headers, timeout=15)


@pytest.mark.asyncio
async def test_payroll_no_overtime_when_under_target(admin_headers, mongo_db):
    """Worked < expected hours => overtime_pay == 0; regular_pay = effective*rate."""
    requests.put(f"{API}/settings",
                 json={"late_penalty_minutes": 30, "overtime_multiplier": 1.5},
                 headers=admin_headers, timeout=15)

    suffix = uuid.uuid4().hex[:6]
    r = requests.post(f"{API}/employees",
                      json={"name": f"TEST_LowHrs_{suffix}", "role": "Nurse",
                            "hourly_rate": 10.0, "weekly_hours_target": 40},
                      headers=admin_headers, timeout=15)
    emp = r.json()
    eid = emp["id"]

    # Just 5 days x 4h = 20h worked, no late.  Expected = 40*30/7 ~ 171.43, well above.
    docs = []
    for day in range(1, 6):
        docs.append({
            "id": str(uuid.uuid4()),
            "employee_id": eid,
            "employee_name": emp["name"],
            "date": f"2026-06-{day:02d}",
            "check_in": f"2026-06-{day:02d}T09:00:00+00:00",
            "check_out": f"2026-06-{day:02d}T13:00:00+00:00",
            "is_late": False,
            "work_minutes": 240,
            "shift_id": None,
        })
    await mongo_db.attendance.insert_many(docs)

    try:
        r = requests.get(f"{API}/payroll", params={"month": "2026-06"}, headers=admin_headers, timeout=15)
        assert r.status_code == 200
        row = next((x for x in r.json()["rows"] if x["employee_id"] == eid), None)
        assert row is not None
        assert row["overtime_pay"] == 0.0
        assert row["overtime_hours"] == 0.0
        # effective_hours = 20h since no late
        assert row["effective_hours"] == 20.0
        assert row["regular_pay"] == 200.0  # 20 * 10
        assert row["net_pay"] == 200.0
    finally:
        await mongo_db.attendance.delete_many({"employee_id": eid})
        requests.delete(f"{API}/employees/{eid}", headers=admin_headers, timeout=15)


# ---------- Inactive employees excluded ----------
class TestPayrollInactive:
    def test_inactive_employees_excluded(self, admin_headers):
        # Create an active and an inactive employee
        active = requests.post(f"{API}/employees",
                               json={"name": "TEST_Active_PR", "role": "Nurse", "hourly_rate": 10.0},
                               headers=admin_headers, timeout=15).json()
        inactive = requests.post(f"{API}/employees",
                                 json={"name": "TEST_Inactive_PR", "role": "Nurse", "hourly_rate": 10.0},
                                 headers=admin_headers, timeout=15).json()
        # Mark inactive
        requests.patch(f"{API}/employees/{inactive['id']}",
                       json={"status": "inactive"}, headers=admin_headers, timeout=15)
        try:
            r = requests.get(f"{API}/payroll", headers=admin_headers, timeout=15)
            assert r.status_code == 200
            ids = {row["employee_id"] for row in r.json()["rows"]}
            assert active["id"] in ids
            assert inactive["id"] not in ids
        finally:
            requests.delete(f"{API}/employees/{active['id']}", headers=admin_headers, timeout=15)
            requests.delete(f"{API}/employees/{inactive['id']}", headers=admin_headers, timeout=15)
