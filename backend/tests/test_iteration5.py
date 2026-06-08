"""
Iteration-5 backend tests:
- Working-days settings (default Mon-Fri) drive expected_hours
- Payslip PDF endpoint (Content-Type, %PDF- prefix, 404, 401)
- Defaults: currency=INR, clinic_tz=Asia/Kolkata (or Asia/Calcutta canonical)
- Updated deterministic math: expected=176h (working days), net=4195.
"""
import os
import uuid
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
def reset_settings(admin_headers):
    """Reset settings to defaults after each test."""
    yield
    requests.put(
        f"{API}/settings",
        json={
            "clinic_name": "Rosewood Clinic",
            "clinic_tz": "Asia/Kolkata",
            "currency": "INR",
            "late_penalty_minutes": 30,
            "overtime_multiplier": 1.5,
            "working_days": [0, 1, 2, 3, 4],
        },
        headers=admin_headers,
        timeout=15,
    )


# ---------- Settings defaults & working_days ----------
class TestSettingsDefaults:
    def test_defaults_inr_and_kolkata(self, admin_headers):
        r = requests.get(f"{API}/settings", headers=admin_headers, timeout=15)
        assert r.status_code == 200
        d = r.json()
        assert d["currency"] == "INR"
        assert d["clinic_tz"] in ("Asia/Kolkata", "Asia/Calcutta")
        assert d["working_days"] == [0, 1, 2, 3, 4]

    def test_working_days_empty_rejected(self, admin_headers):
        r = requests.put(f"{API}/settings", json={"working_days": []},
                         headers=admin_headers, timeout=15)
        assert r.status_code == 400

    def test_working_days_out_of_range_rejected(self, admin_headers):
        r = requests.put(f"{API}/settings", json={"working_days": [0, 1, 7]},
                         headers=admin_headers, timeout=15)
        assert r.status_code == 400
        r = requests.put(f"{API}/settings", json={"working_days": [-1, 0]},
                         headers=admin_headers, timeout=15)
        assert r.status_code == 400

    def test_working_days_valid_sat(self, admin_headers):
        r = requests.put(f"{API}/settings", json={"working_days": [0, 1, 2, 3, 4, 5]},
                         headers=admin_headers, timeout=15)
        assert r.status_code == 200
        assert r.json()["working_days"] == [0, 1, 2, 3, 4, 5]


# ---------- Payroll working-days math ----------
class TestPayrollWorkingDays:
    def test_default_mon_fri_june_2026(self, admin_headers):
        r = requests.get(f"{API}/payroll", params={"month": "2026-06"},
                         headers=admin_headers, timeout=15)
        assert r.status_code == 200
        d = r.json()
        # June 2026 has 22 weekdays
        assert d["working_days_in_month"] == 22
        assert d["working_days"] == [0, 1, 2, 3, 4]
        # Any employee with weekly_target 40 should have expected = 8*22 = 176
        for row in d["rows"]:
            if row["weekly_hours_target"] == 40:
                assert row["expected_hours"] == 176.0

    def test_mon_sat_june_2026(self, admin_headers):
        # switch to Mon-Sat
        requests.put(f"{API}/settings", json={"working_days": [0, 1, 2, 3, 4, 5]},
                     headers=admin_headers, timeout=15)
        r = requests.get(f"{API}/payroll", params={"month": "2026-06"},
                         headers=admin_headers, timeout=15)
        d = r.json()
        # June 2026 has 26 Mon-Sat days
        assert d["working_days_in_month"] == 26
        for row in d["rows"]:
            if row["weekly_hours_target"] == 40:
                # 40/6 * 26 ≈ 173.33
                assert abs(row["expected_hours"] - 173.33) < 0.05


# ---------- Deterministic math: 25 days x 8h, 3 lates, rate=20 ----------
@pytest.mark.asyncio
async def test_deterministic_math_working_days(admin_headers, mongo_db):
    """Expected: 176h, worked 200h, effective 198.5h.
    Regular=176*20=3520. OT=22.5h * 20 * 1.5 = 675. Net=4195.
    """
    suffix = uuid.uuid4().hex[:6]
    r = requests.post(f"{API}/employees",
                      json={"name": f"TEST_Pay5_{suffix}", "role": "Nurse",
                            "hourly_rate": 20.0, "weekly_hours_target": 40},
                      headers=admin_headers, timeout=15)
    assert r.status_code == 200
    emp = r.json()
    eid = emp["id"]

    docs = []
    for day in range(1, 26):
        docs.append({
            "id": str(uuid.uuid4()),
            "employee_id": eid,
            "employee_name": emp["name"],
            "date": f"2026-06-{day:02d}",
            "check_in": f"2026-06-{day:02d}T09:00:00+00:00",
            "check_out": f"2026-06-{day:02d}T17:00:00+00:00",
            "is_late": day <= 3,
            "work_minutes": 480,
            "shift_id": None,
        })
    await mongo_db.attendance.insert_many(docs)

    try:
        r = requests.get(f"{API}/payroll", params={"month": "2026-06"},
                         headers=admin_headers, timeout=15)
        assert r.status_code == 200
        row = next((x for x in r.json()["rows"] if x["employee_id"] == eid), None)
        assert row is not None
        assert row["expected_hours"] == 176.0
        assert row["worked_hours"] == 200.0
        assert row["effective_hours"] == 198.5
        assert row["regular_pay"] == 3520.0
        assert row["overtime_hours"] == 22.5
        assert row["overtime_pay"] == 675.0
        assert row["net_pay"] == 4195.0
    finally:
        await mongo_db.attendance.delete_many({"employee_id": eid})
        requests.delete(f"{API}/employees/{eid}", headers=admin_headers, timeout=15)


# ---------- Payslip PDF ----------
class TestPayslipPDF:
    def test_payslip_requires_auth(self):
        r = requests.get(f"{API}/payroll/anyid/payslip", params={"month": "2026-06"}, timeout=15)
        assert r.status_code == 401

    def test_payslip_404_unknown(self, admin_headers):
        r = requests.get(f"{API}/payroll/does-not-exist/payslip",
                         params={"month": "2026-06"},
                         headers=admin_headers, timeout=15)
        assert r.status_code == 404

    def test_payslip_pdf_for_existing(self, admin_headers):
        # Create an employee so it appears in payroll
        suffix = uuid.uuid4().hex[:6]
        emp = requests.post(f"{API}/employees",
                            json={"name": f"TEST_Slip_{suffix}", "role": "Nurse",
                                  "hourly_rate": 15.0},
                            headers=admin_headers, timeout=15).json()
        eid = emp["id"]
        try:
            r = requests.get(f"{API}/payroll/{eid}/payslip",
                             params={"month": "2026-06"},
                             headers=admin_headers, timeout=15)
            assert r.status_code == 200, r.text
            assert r.headers["content-type"].startswith("application/pdf")
            cd = r.headers.get("content-disposition", "")
            assert "attachment" in cd.lower()
            assert f"payslip_TEST_Slip_{suffix}_2026-06.pdf" in cd
            body = r.content
            assert body.startswith(b"%PDF-")
            assert 1000 < len(body) < 50000
        finally:
            requests.delete(f"{API}/employees/{eid}", headers=admin_headers, timeout=15)
