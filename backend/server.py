from dotenv import load_dotenv
from pathlib import Path

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / ".env")

import os
import uuid
import logging
from datetime import datetime, timezone, timedelta, date, time as dtime
from typing import List, Optional, Literal
from zoneinfo import ZoneInfo, available_timezones

import bcrypt
import jwt
from fastapi import FastAPI, APIRouter, Depends, HTTPException, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
from pydantic import BaseModel, Field, EmailStr

# --- Mongo ---
mongo_url = os.environ["MONGO_URL"]
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ["DB_NAME"]]

# --- App ---
app = FastAPI(title="Clinic Attendance API")
api = APIRouter(prefix="/api")

# --- Auth helpers ---
JWT_ALGO = "HS256"
JWT_SECRET = os.environ["JWT_SECRET"]
bearer_scheme = HTTPBearer(auto_error=False)


def hash_password(pw: str) -> str:
    return bcrypt.hashpw(pw.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(pw: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(pw.encode("utf-8"), hashed.encode("utf-8"))
    except Exception:
        return False


def create_access_token(user_id: str, email: str) -> str:
    payload = {
        "sub": user_id,
        "email": email,
        "type": "access",
        "exp": datetime.now(timezone.utc) + timedelta(hours=12),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGO)


async def get_current_user(
    request: Request,
    creds: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
) -> dict:
    token = None
    if creds and creds.scheme.lower() == "bearer":
        token = creds.credentials
    if not token:
        auth = request.headers.get("Authorization", "")
        if auth.lower().startswith("bearer "):
            token = auth[7:]
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGO])
        if payload.get("type") != "access":
            raise HTTPException(status_code=401, detail="Invalid token type")
        user = await db.users.find_one({"id": payload["sub"]}, {"_id": 0, "password_hash": 0})
        if not user:
            raise HTTPException(status_code=401, detail="User not found")
        return user
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token")


# --- Models ---
class LoginIn(BaseModel):
    email: EmailStr
    password: str


class UserOut(BaseModel):
    id: str
    email: EmailStr
    name: str
    role: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class EmployeeIn(BaseModel):
    name: str
    role: str = "Nurse"
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    shift_id: Optional[str] = None
    weekly_hours_target: int = 40
    hourly_rate: float = 0.0


class EmployeeUpdate(BaseModel):
    name: Optional[str] = None
    role: Optional[str] = None
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    shift_id: Optional[str] = None
    weekly_hours_target: Optional[int] = None
    hourly_rate: Optional[float] = None
    status: Optional[Literal["active", "on_leave", "inactive"]] = None


class Employee(BaseModel):
    id: str
    name: str
    role: str
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    shift_id: Optional[str] = None
    weekly_hours_target: int = 40
    hourly_rate: float = 0.0
    fingerprint_id: Optional[str] = None
    fingerprint_enrolled: bool = False
    status: str = "active"
    created_at: str


class ShiftIn(BaseModel):
    name: str
    start_time: str  # "HH:MM"
    end_time: str
    late_threshold_minutes: int = 10


class Shift(ShiftIn):
    id: str
    created_at: str


class AttendanceScanIn(BaseModel):
    fingerprint_id: str
    device_id: Optional[str] = "kiosk-web"


class AttendanceRecord(BaseModel):
    id: str
    employee_id: str
    employee_name: str
    date: str  # YYYY-MM-DD
    shift: Optional[str] = None  # "morning" | "evening"
    check_in: Optional[str] = None
    check_out: Optional[str] = None
    is_late: bool = False
    work_minutes: Optional[int] = None
    shift_id: Optional[str] = None


class UserCreate(BaseModel):
    email: EmailStr
    name: str
    password: str
    role: Literal["admin", "manager", "employee"] = "manager"
    employee_id: Optional[str] = None


class UserUpdate(BaseModel):
    name: Optional[str] = None
    role: Optional[Literal["admin", "manager", "employee"]] = None
    password: Optional[str] = None
    employee_id: Optional[str] = None


class LeaveIn(BaseModel):
    employee_id: str
    start_date: str  # YYYY-MM-DD
    end_date: str
    type: Literal["paid", "unpaid", "emergency", "medical"] = "paid"
    reason: Optional[str] = None


class HolidayIn(BaseModel):
    date: str  # YYYY-MM-DD
    name: str
    type: Literal["national", "clinic", "emergency"] = "clinic"


class Holiday(HolidayIn):
    id: str
    created_at: str


class NotificationOut(BaseModel):
    id: str
    user_id: str
    title: str
    body: Optional[str] = None
    type: str = "info"  # info | success | warning | error
    read: bool = False
    created_at: str


class LeaveUpdate(BaseModel):
    status: Literal["pending", "approved", "rejected"]


class LeaveRecord(BaseModel):
    id: str
    employee_id: str
    employee_name: str
    start_date: str
    end_date: str
    type: str
    reason: Optional[str] = None
    status: str = "pending"
    created_at: str


# --- Shift configuration (clinic-wide hardcoded windows) ---
SHIFT_WINDOWS = {
    "morning": (dtime(9, 0), dtime(13, 0)),
    "evening": (dtime(17, 0), dtime(21, 0)),
}


def detect_shift(t: dtime) -> Optional[str]:
    for name, (start, end) in SHIFT_WINDOWS.items():
        if start <= t <= end:
            return name
    return None


class FingerprintPairIn(BaseModel):
    fingerprint_id: str


class SettingsIn(BaseModel):
    clinic_name: Optional[str] = None
    clinic_tz: Optional[str] = None
    currency: Optional[str] = None
    late_penalty_minutes: Optional[int] = None
    overtime_multiplier: Optional[float] = None
    working_days: Optional[List[int]] = None  # 0=Mon..6=Sun


class SettingsOut(BaseModel):
    clinic_name: str
    clinic_tz: str
    currency: str = "INR"
    late_penalty_minutes: int = 30
    overtime_multiplier: float = 1.5
    working_days: List[int] = [0, 1, 2, 3, 4]


# --- Utilities ---
async def get_settings() -> dict:
    doc = await db.settings.find_one({"_id": "global"})
    if not doc:
        await db.settings.insert_one({
            "_id": "global",
            "clinic_name": os.environ.get("CLINIC_NAME", "Rosewood Clinic"),
            "clinic_tz": os.environ.get("CLINIC_TZ", "Asia/Kolkata"),
            "currency": os.environ.get("CURRENCY", "INR"),
            "late_penalty_minutes": 30,
            "overtime_multiplier": 1.5,
            "working_days": [0, 1, 2, 3, 4],
        })
        doc = await db.settings.find_one({"_id": "global"})
    working_days = doc.get("working_days")
    if not working_days:
        working_days = [0, 1, 2, 3, 4]
    return {
        "clinic_name": doc.get("clinic_name", "Rosewood Clinic"),
        "clinic_tz": doc.get("clinic_tz", "Asia/Kolkata"),
        "currency": doc.get("currency", "INR"),
        "late_penalty_minutes": int(doc.get("late_penalty_minutes", 30)),
        "overtime_multiplier": float(doc.get("overtime_multiplier", 1.5)),
        "working_days": sorted({int(d) for d in working_days if 0 <= int(d) <= 6}) or [0, 1, 2, 3, 4],
    }


async def get_clinic_tz() -> ZoneInfo:
    s = await get_settings()
    tz_name = s.get("clinic_tz") or "UTC"
    try:
        return ZoneInfo(tz_name)
    except Exception:
        return ZoneInfo("UTC")


async def local_today_iso() -> str:
    tz = await get_clinic_tz()
    return datetime.now(tz).date().isoformat()


def today_iso() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def parse_hhmm(s: str) -> dtime:
    h, m = s.split(":")
    return dtime(int(h), int(m))


async def require_admin(user: dict = Depends(get_current_user)) -> dict:
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    return user


# --- Auth Routes ---
@api.post("/auth/login", response_model=TokenOut)
async def login(body: LoginIn):
    email = body.email.lower().strip()
    user = await db.users.find_one({"email": email})
    if not user or not verify_password(body.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    token = create_access_token(user["id"], user["email"])
    return TokenOut(
        access_token=token,
        user=UserOut(id=user["id"], email=user["email"], name=user["name"], role=user["role"]),
    )


@api.get("/auth/me", response_model=UserOut)
async def me(user: dict = Depends(get_current_user)):
    return UserOut(**user)


# --- Employees ---
@api.get("/employees", response_model=List[Employee])
async def list_employees(user: dict = Depends(get_current_user)):
    docs = await db.employees.find({}, {"_id": 0}).sort("created_at", -1).to_list(1000)
    return [Employee(**d) for d in docs]


@api.post("/employees", response_model=Employee)
async def create_employee(body: EmployeeIn, user: dict = Depends(get_current_user)):
    emp = {
        "id": str(uuid.uuid4()),
        **body.model_dump(),
        "fingerprint_id": None,
        "fingerprint_enrolled": False,
        "status": "active",
        "created_at": now_iso(),
    }
    await db.employees.insert_one(emp)
    emp.pop("_id", None)
    return Employee(**emp)


@api.patch("/employees/{emp_id}", response_model=Employee)
async def update_employee(emp_id: str, body: EmployeeUpdate, user: dict = Depends(get_current_user)):
    updates = {k: v for k, v in body.model_dump().items() if v is not None}
    if not updates:
        raise HTTPException(status_code=400, detail="No fields to update")
    res = await db.employees.update_one({"id": emp_id}, {"$set": updates})
    if res.matched_count == 0:
        raise HTTPException(status_code=404, detail="Employee not found")
    doc = await db.employees.find_one({"id": emp_id}, {"_id": 0})
    return Employee(**doc)


@api.delete("/employees/{emp_id}")
async def delete_employee(emp_id: str, user: dict = Depends(get_current_user)):
    res = await db.employees.delete_one({"id": emp_id})
    if res.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Employee not found")
    return {"ok": True}


@api.post("/employees/{emp_id}/enroll-fingerprint", response_model=Employee)
async def enroll_fingerprint(emp_id: str, user: dict = Depends(get_current_user)):
    """Simulates enrolling a fingerprint and stores its template id.
    In production, the local bridge script would POST a real template id here.
    """
    fingerprint_id = f"fp_{uuid.uuid4().hex[:12]}"
    res = await db.employees.update_one(
        {"id": emp_id},
        {"$set": {"fingerprint_id": fingerprint_id, "fingerprint_enrolled": True}},
    )
    if res.matched_count == 0:
        raise HTTPException(status_code=404, detail="Employee not found")
    doc = await db.employees.find_one({"id": emp_id}, {"_id": 0})
    return Employee(**doc)


@api.post("/employees/{emp_id}/reset-fingerprint", response_model=Employee)
async def reset_fingerprint(emp_id: str, user: dict = Depends(get_current_user)):
    res = await db.employees.update_one(
        {"id": emp_id},
        {"$set": {"fingerprint_id": None, "fingerprint_enrolled": False}},
    )
    if res.matched_count == 0:
        raise HTTPException(status_code=404, detail="Employee not found")
    doc = await db.employees.find_one({"id": emp_id}, {"_id": 0})
    return Employee(**doc)


@api.post("/employees/{emp_id}/pair-fingerprint", response_model=Employee)
async def pair_fingerprint(emp_id: str, body: FingerprintPairIn, user: dict = Depends(get_current_user)):
    """Pair a real sensor template id (captured by the local bridge) with an employee."""
    fp = body.fingerprint_id.strip()
    if not fp:
        raise HTTPException(status_code=400, detail="fingerprint_id is required")
    clash = await db.employees.find_one(
        {"fingerprint_id": fp, "id": {"$ne": emp_id}}, {"_id": 0}
    )
    if clash:
        raise HTTPException(
            status_code=409, detail=f"Fingerprint already paired to {clash['name']}"
        )
    res = await db.employees.update_one(
        {"id": emp_id},
        {"$set": {"fingerprint_id": fp, "fingerprint_enrolled": True}},
    )
    if res.matched_count == 0:
        raise HTTPException(status_code=404, detail="Employee not found")
    doc = await db.employees.find_one({"id": emp_id}, {"_id": 0})
    return Employee(**doc)


# --- Shifts ---
@api.get("/shifts", response_model=List[Shift])
async def list_shifts(user: dict = Depends(get_current_user)):
    docs = await db.shifts.find({}, {"_id": 0}).sort("created_at", 1).to_list(100)
    return [Shift(**d) for d in docs]


@api.post("/shifts", response_model=Shift)
async def create_shift(body: ShiftIn, user: dict = Depends(get_current_user)):
    doc = {"id": str(uuid.uuid4()), **body.model_dump(), "created_at": now_iso()}
    await db.shifts.insert_one(doc)
    doc.pop("_id", None)
    return Shift(**doc)


@api.patch("/shifts/{shift_id}", response_model=Shift)
async def update_shift(shift_id: str, body: ShiftIn, user: dict = Depends(get_current_user)):
    res = await db.shifts.update_one({"id": shift_id}, {"$set": body.model_dump()})
    if res.matched_count == 0:
        raise HTTPException(status_code=404, detail="Shift not found")
    doc = await db.shifts.find_one({"id": shift_id}, {"_id": 0})
    return Shift(**doc)


@api.delete("/shifts/{shift_id}")
async def delete_shift(shift_id: str, user: dict = Depends(get_current_user)):
    res = await db.shifts.delete_one({"id": shift_id})
    if res.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Shift not found")
    return {"ok": True}


# --- Attendance ---
async def _create_notification(user_id: str, title: str, body: Optional[str] = None, n_type: str = "info") -> None:
    await db.notifications.insert_one({
        "id": str(uuid.uuid4()),
        "user_id": user_id,
        "title": title,
        "body": body,
        "type": n_type,
        "read": False,
        "created_at": now_iso(),
    })


async def _notify_employee(employee_id: str, title: str, body: Optional[str] = None, n_type: str = "info") -> None:
    u = await db.users.find_one({"employee_id": employee_id}, {"id": 1, "_id": 0})
    if u:
        await _create_notification(u["id"], title, body, n_type)


@api.post("/attendance/scan")
async def attendance_scan(body: AttendanceScanIn):
    """Public endpoint hit by the local bridge script or the kiosk UI.
    Detects shift (morning 09-13 or evening 17-21) and toggles check-in/out within it.
    """
    emp = await db.employees.find_one({"fingerprint_id": body.fingerprint_id}, {"_id": 0})
    if not emp:
        raise HTTPException(status_code=404, detail="Fingerprint not recognized")

    tz = await get_clinic_tz()
    now_local = datetime.now(tz)
    shift_name = detect_shift(now_local.time())
    if shift_name is None:
        raise HTTPException(
            status_code=400,
            detail="Outside clinic shifts. Morning: 09:00-13:00, Evening: 17:00-21:00 (break 13:00-17:00).",
        )

    today = now_local.date().isoformat()
    now_utc = datetime.now(timezone.utc)
    rec = await db.attendance.find_one(
        {"employee_id": emp["id"], "date": today, "shift": shift_name}, {"_id": 0}
    )

    late_threshold = timedelta(minutes=10)
    shift_start = SHIFT_WINDOWS[shift_name][0]

    if rec is None:
        # Check in
        shift_start_dt = datetime.combine(now_local.date(), shift_start, tzinfo=tz)
        is_late = now_local > (shift_start_dt + late_threshold)
        record = {
            "id": str(uuid.uuid4()),
            "employee_id": emp["id"],
            "employee_name": emp["name"],
            "date": today,
            "shift": shift_name,
            "check_in": now_utc.isoformat(),
            "check_out": None,
            "is_late": is_late,
            "work_minutes": None,
            "shift_id": emp.get("shift_id"),
        }
        await db.attendance.insert_one(record)
        record.pop("_id", None)
        if is_late:
            await _notify_employee(
                emp["id"],
                f"Late {shift_name} check-in",
                f"You checked in at {now_local.strftime('%H:%M')} for the {shift_name} shift.",
                "warning",
            )
        return {
            "action": "check_in",
            "shift": shift_name,
            "employee": {"id": emp["id"], "name": emp["name"], "role": emp["role"]},
            "time": now_utc.isoformat(),
            "is_late": is_late,
            "record": record,
        }
    elif rec.get("check_out") is None:
        # Check out
        check_in_dt = datetime.fromisoformat(rec["check_in"])
        work_minutes = int((now_utc - check_in_dt).total_seconds() // 60)
        await db.attendance.update_one(
            {"id": rec["id"]},
            {"$set": {"check_out": now_utc.isoformat(), "work_minutes": work_minutes}},
        )
        return {
            "action": "check_out",
            "shift": shift_name,
            "employee": {"id": emp["id"], "name": emp["name"], "role": emp["role"]},
            "time": now_utc.isoformat(),
            "work_minutes": work_minutes,
        }
    else:
        return {
            "action": "already_complete",
            "shift": shift_name,
            "employee": {"id": emp["id"], "name": emp["name"], "role": emp["role"]},
            "message": f"Already completed the {shift_name} shift today.",
        }


@api.get("/attendance", response_model=List[AttendanceRecord])
async def list_attendance(
    start: Optional[str] = None,
    end: Optional[str] = None,
    employee_id: Optional[str] = None,
    user: dict = Depends(get_current_user),
):
    q: dict = {}
    if start or end:
        date_q: dict = {}
        if start:
            date_q["$gte"] = start
        if end:
            date_q["$lte"] = end
        q["date"] = date_q
    if employee_id:
        q["employee_id"] = employee_id
    docs = await db.attendance.find(q, {"_id": 0}).sort("date", -1).to_list(5000)
    return [AttendanceRecord(**d) for d in docs]


@api.get("/dashboard/stats")
async def dashboard_stats(user: dict = Depends(get_current_user)):
    tz = await get_clinic_tz()
    today_local = datetime.now(tz).date()
    today = today_local.isoformat()
    total_employees = await db.employees.count_documents({"status": {"$ne": "inactive"}})
    # On-leave today: employees with approved leave covering today OR status='on_leave'
    approved_leave_today = await db.leaves.find(
        {"status": "approved", "start_date": {"$lte": today}, "end_date": {"$gte": today}},
        {"_id": 0, "employee_id": 1},
    ).to_list(1000)
    leave_ids = {lv["employee_id"] for lv in approved_leave_today}
    manual_on_leave_ids = {
        d["id"]
        async for d in db.employees.find({"status": "on_leave"}, {"id": 1, "_id": 0})
    }
    on_leave_ids = leave_ids | manual_on_leave_ids
    on_leave = len(on_leave_ids)

    today_records = await db.attendance.find({"date": today}, {"_id": 0}).to_list(1000)
    present_ids = {r["employee_id"] for r in today_records}
    present = len(present_ids)
    late = sum(1 for r in today_records if r.get("is_late"))
    active = total_employees - on_leave
    absent = max(active - present, 0)

    # 7-day trend (clinic-local dates)
    trend = []
    for i in range(6, -1, -1):
        d = (today_local - timedelta(days=i)).isoformat()
        recs = await db.attendance.count_documents({"date": d})
        trend.append({"date": d, "present": recs})

    return {
        "total_employees": total_employees,
        "present_today": present,
        "absent_today": absent,
        "on_leave": on_leave,
        "late_today": late,
        "trend_7d": trend,
        "recent": today_records[-10:][::-1],
    }


# --- Users (admin only) ---
@api.get("/users", response_model=List[UserOut])
async def list_users(user: dict = Depends(require_admin)):
    docs = await db.users.find({}, {"_id": 0, "password_hash": 0}).sort("created_at", 1).to_list(100)
    return [UserOut(**d) for d in docs]


@api.post("/users", response_model=UserOut)
async def create_user(body: UserCreate, user: dict = Depends(require_admin)):
    email = body.email.lower().strip()
    existing = await db.users.find_one({"email": email})
    if existing:
        raise HTTPException(status_code=409, detail="Email already in use")
    if body.employee_id:
        emp = await db.employees.find_one({"id": body.employee_id}, {"_id": 0})
        if not emp:
            raise HTTPException(status_code=404, detail="Linked employee not found")
    elif body.role == "employee":
        raise HTTPException(status_code=400, detail="employee_id is required when role='employee'")
    doc = {
        "id": str(uuid.uuid4()),
        "email": email,
        "name": body.name,
        "role": body.role,
        "employee_id": body.employee_id,
        "password_hash": hash_password(body.password),
        "created_at": now_iso(),
    }
    await db.users.insert_one(doc)
    return UserOut(id=doc["id"], email=doc["email"], name=doc["name"], role=doc["role"])


@api.patch("/users/{user_id}", response_model=UserOut)
async def update_user(user_id: str, body: UserUpdate, user: dict = Depends(require_admin)):
    updates = {}
    if body.name is not None:
        updates["name"] = body.name
    if body.role is not None:
        updates["role"] = body.role
    if body.password:
        updates["password_hash"] = hash_password(body.password)
    if body.employee_id is not None:
        if body.employee_id:
            emp = await db.employees.find_one({"id": body.employee_id}, {"_id": 0})
            if not emp:
                raise HTTPException(status_code=404, detail="Linked employee not found")
        updates["employee_id"] = body.employee_id or None
    if not updates:
        raise HTTPException(status_code=400, detail="No fields to update")
    res = await db.users.update_one({"id": user_id}, {"$set": updates})
    if res.matched_count == 0:
        raise HTTPException(status_code=404, detail="User not found")
    doc = await db.users.find_one({"id": user_id}, {"_id": 0, "password_hash": 0})
    return UserOut(**doc)


@api.delete("/users/{user_id}")
async def delete_user(user_id: str, user: dict = Depends(require_admin)):
    if user_id == user["id"]:
        raise HTTPException(status_code=400, detail="You cannot delete your own account")
    target = await db.users.find_one({"id": user_id})
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    # Guard against removing the last admin
    if target.get("role") == "admin":
        admin_count = await db.users.count_documents({"role": "admin"})
        if admin_count <= 1:
            raise HTTPException(status_code=400, detail="Cannot remove the last admin")
    await db.users.delete_one({"id": user_id})
    return {"ok": True}


# --- Leave / Holiday ---
@api.get("/leaves", response_model=List[LeaveRecord])
async def list_leaves(
    employee_id: Optional[str] = None,
    status: Optional[str] = None,
    user: dict = Depends(get_current_user),
):
    q: dict = {}
    if employee_id:
        q["employee_id"] = employee_id
    if status:
        q["status"] = status
    docs = await db.leaves.find(q, {"_id": 0}).sort("start_date", -1).to_list(1000)
    return [LeaveRecord(**d) for d in docs]


@api.post("/leaves", response_model=LeaveRecord)
async def create_leave(body: LeaveIn, user: dict = Depends(get_current_user)):
    emp = await db.employees.find_one({"id": body.employee_id}, {"_id": 0})
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found")
    if body.start_date > body.end_date:
        raise HTTPException(status_code=400, detail="start_date must be on or before end_date")
    # Employees can only file leaves for themselves
    if user.get("role") == "employee" and user.get("employee_id") != emp["id"]:
        raise HTTPException(status_code=403, detail="Employees can only request leave for themselves")
    # Paid leave quota: 1 per calendar month
    if body.type == "paid":
        ym = body.start_date[:7]
        # Compute first-of-next-month as exclusive upper bound
        year, mon = int(ym[:4]), int(ym[5:7])
        next_month = f"{year + 1}-01-01" if mon == 12 else f"{year}-{mon + 1:02d}-01"
        used = await db.leaves.count_documents({
            "employee_id": emp["id"],
            "type": "paid",
            "status": {"$in": ["pending", "approved"]},
            "start_date": {"$gte": f"{ym}-01", "$lt": next_month},
        })
        if used >= 1:
            raise HTTPException(
                status_code=400,
                detail="Paid leave quota for this month already used. Use unpaid/medical/emergency.",
            )
    initial_status = "approved" if user.get("role") == "admin" else "pending"
    doc = {
        "id": str(uuid.uuid4()),
        "employee_id": emp["id"],
        "employee_name": emp["name"],
        "start_date": body.start_date,
        "end_date": body.end_date,
        "type": body.type,
        "reason": body.reason,
        "status": initial_status,
        "created_at": now_iso(),
    }
    await db.leaves.insert_one(doc)
    doc.pop("_id", None)
    # Notify the affected employee
    if user.get("role") != "employee":
        await _notify_employee(
            emp["id"],
            f"Leave {initial_status}",
            f"{body.type.title()} leave {body.start_date} → {body.end_date} ({initial_status}).",
            "success" if initial_status == "approved" else "info",
        )
    return LeaveRecord(**doc)


@api.patch("/leaves/{leave_id}", response_model=LeaveRecord)
async def update_leave_status(leave_id: str, body: LeaveUpdate, user: dict = Depends(require_admin)):
    res = await db.leaves.update_one({"id": leave_id}, {"$set": {"status": body.status}})
    if res.matched_count == 0:
        raise HTTPException(status_code=404, detail="Leave not found")
    doc = await db.leaves.find_one({"id": leave_id}, {"_id": 0})
    await _notify_employee(
        doc["employee_id"],
        f"Leave {body.status}",
        f"{doc['type'].title()} leave {doc['start_date']} → {doc['end_date']} was {body.status}.",
        "success" if body.status == "approved" else ("warning" if body.status == "rejected" else "info"),
    )
    return LeaveRecord(**doc)


@api.delete("/leaves/{leave_id}")
async def delete_leave(leave_id: str, user: dict = Depends(require_admin)):
    res = await db.leaves.delete_one({"id": leave_id})
    if res.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Leave not found")
    return {"ok": True}


# --- Settings ---
@api.get("/settings", response_model=SettingsOut)
async def get_settings_route(user: dict = Depends(get_current_user)):
    s = await get_settings()
    return SettingsOut(**s)


@api.get("/settings/timezones")
async def list_timezones(user: dict = Depends(get_current_user)):
    return {"timezones": sorted(available_timezones())}


@api.put("/settings", response_model=SettingsOut)
async def update_settings(body: SettingsIn, user: dict = Depends(require_admin)):
    updates = {}
    if body.clinic_name is not None:
        clean = body.clinic_name.strip()
        if not clean:
            raise HTTPException(status_code=400, detail="clinic_name cannot be empty")
        updates["clinic_name"] = clean
    if body.clinic_tz is not None:
        if body.clinic_tz not in available_timezones():
            raise HTTPException(status_code=400, detail="Unknown timezone")
        updates["clinic_tz"] = body.clinic_tz
    if body.currency is not None:
        updates["currency"] = body.currency.strip()[:6] or "USD"
    if body.late_penalty_minutes is not None:
        if body.late_penalty_minutes < 0 or body.late_penalty_minutes > 480:
            raise HTTPException(status_code=400, detail="late_penalty_minutes must be 0-480")
        updates["late_penalty_minutes"] = body.late_penalty_minutes
    if body.overtime_multiplier is not None:
        if body.overtime_multiplier < 1.0 or body.overtime_multiplier > 5.0:
            raise HTTPException(status_code=400, detail="overtime_multiplier must be 1.0-5.0")
        updates["overtime_multiplier"] = body.overtime_multiplier
    if body.working_days is not None:
        wd = sorted({int(d) for d in body.working_days})
        if not wd or min(wd) < 0 or max(wd) > 6:
            raise HTTPException(status_code=400, detail="working_days must contain values 0-6")
        updates["working_days"] = wd
    if not updates:
        raise HTTPException(status_code=400, detail="No fields to update")
    await db.settings.update_one({"_id": "global"}, {"$set": updates}, upsert=True)
    return SettingsOut(**await get_settings())


# --- Payroll ---
def _month_range(month: str) -> tuple[str, str, int]:
    """Return (start_iso, end_iso, days_in_month) for a YYYY-MM month."""
    try:
        year, mon = month.split("-")
        year_i, mon_i = int(year), int(mon)
    except Exception:
        raise HTTPException(status_code=400, detail="month must be YYYY-MM")
    start = date(year_i, mon_i, 1)
    if mon_i == 12:
        end = date(year_i + 1, 1, 1) - timedelta(days=1)
    else:
        end = date(year_i, mon_i + 1, 1) - timedelta(days=1)
    return start.isoformat(), end.isoformat(), end.day


def _count_working_days(start: date, end: date, working_days: List[int]) -> int:
    n = 0
    cur = start
    while cur <= end:
        if cur.weekday() in working_days:
            n += 1
        cur = cur + timedelta(days=1)
    return n


async def _compute_payroll(month: str) -> dict:
    """Compute the payroll table for a given YYYY-MM month."""
    start_iso, end_iso, days = _month_range(month)
    start_dt = date.fromisoformat(start_iso)
    end_dt = date.fromisoformat(end_iso)

    s = await get_settings()
    late_penalty_min = s["late_penalty_minutes"]
    overtime_mult = s["overtime_multiplier"]
    currency = s["currency"]
    working_days = s["working_days"]

    work_days_count = _count_working_days(start_dt, end_dt, working_days)
    # Subtract holidays that land on working days
    holidays = await db.holidays.find(
        {"date": {"$gte": start_iso, "$lte": end_iso}}, {"_id": 0}
    ).to_list(100)
    holiday_dates = {h["date"] for h in holidays}
    holiday_working_count = sum(
        1 for h_date in holiday_dates
        if date.fromisoformat(h_date).weekday() in working_days
    )
    effective_working_days = max(0, work_days_count - holiday_working_count)
    per_day_divisor = max(len(working_days), 1)

    employees = await db.employees.find(
        {"status": {"$ne": "inactive"}}, {"_id": 0}
    ).sort("name", 1).to_list(1000)

    rows = []
    for emp in employees:
        recs = await db.attendance.find(
            {"employee_id": emp["id"], "date": {"$gte": start_iso, "$lte": end_iso}},
            {"_id": 0},
        ).to_list(1000)
        worked_minutes = sum((r.get("work_minutes") or 0) for r in recs)
        late_count = sum(1 for r in recs if r.get("is_late"))
        days_worked = len({r["date"] for r in recs if r.get("check_in")})

        weekly_target = emp.get("weekly_hours_target", 40) or 40
        # Expected = (weekly_target / working_days_per_week) × (working_days - holidays)
        expected_hours = round((weekly_target / per_day_divisor) * effective_working_days, 2)

        penalty_minutes = late_count * late_penalty_min
        effective_minutes = max(0, worked_minutes - penalty_minutes)
        effective_hours = effective_minutes / 60.0

        rate = float(emp.get("hourly_rate") or 0.0)
        expected_minutes = expected_hours * 60.0

        if effective_minutes <= expected_minutes:
            regular_hours = effective_hours
            overtime_hours = 0.0
            regular_pay = round(regular_hours * rate, 2)
            overtime_pay = 0.0
        else:
            regular_hours = round(expected_hours, 2)
            overtime_hours = round((effective_minutes - expected_minutes) / 60.0, 2)
            regular_pay = round(regular_hours * rate, 2)
            overtime_pay = round(overtime_hours * rate * overtime_mult, 2)

        penalty_amount = round((penalty_minutes / 60.0) * rate, 2)
        net_pay = round(regular_pay + overtime_pay, 2)

        rows.append({
            "employee_id": emp["id"],
            "employee_name": emp["name"],
            "role": emp.get("role"),
            "hourly_rate": rate,
            "weekly_hours_target": weekly_target,
            "expected_hours": expected_hours,
            "worked_hours": round(worked_minutes / 60.0, 2),
            "effective_hours": round(effective_hours, 2),
            "days_worked": days_worked,
            "late_count": late_count,
            "penalty_minutes": penalty_minutes,
            "penalty_amount": penalty_amount,
            "regular_hours": regular_hours,
            "regular_pay": regular_pay,
            "overtime_hours": overtime_hours,
            "overtime_pay": overtime_pay,
            "net_pay": net_pay,
        })

    return {
        "month": month,
        "start_date": start_iso,
        "end_date": end_iso,
        "days_in_month": days,
        "working_days_in_month": work_days_count,
        "holiday_days_in_month": holiday_working_count,
        "effective_working_days": effective_working_days,
        "working_days": working_days,
        "clinic_name": s["clinic_name"],
        "clinic_tz": s["clinic_tz"],
        "currency": currency,
        "late_penalty_minutes": late_penalty_min,
        "overtime_multiplier": overtime_mult,
        "total_net_pay": round(sum(r["net_pay"] for r in rows), 2),
        "rows": rows,
    }


@api.get("/payroll")
async def payroll(
    month: Optional[str] = None,
    user: dict = Depends(get_current_user),
):
    """Compute per-employee salary for the given YYYY-MM month."""
    if not month:
        month = datetime.now(await get_clinic_tz()).date().strftime("%Y-%m")
    return await _compute_payroll(month)


@api.get("/payroll/{employee_id}/payslip")
async def payslip_pdf(
    employee_id: str,
    month: Optional[str] = None,
    user: dict = Depends(get_current_user),
):
    """Return a single-employee payslip PDF with clinic header."""
    if not month:
        month = datetime.now(await get_clinic_tz()).date().strftime("%Y-%m")
    data = await _compute_payroll(month)
    row = next((r for r in data["rows"] if r["employee_id"] == employee_id), None)
    if not row:
        raise HTTPException(status_code=404, detail="Employee not found in this month's payroll")
    pdf_bytes = _render_payslip_pdf(row, data)
    filename = f"payslip_{row['employee_name'].replace(' ', '_')}_{month}.pdf"
    from fastapi.responses import Response
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _render_payslip_pdf(row: dict, payroll_data: dict) -> bytes:
    """Generate a payslip PDF using reportlab."""
    from io import BytesIO
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.lib import colors
    from reportlab.pdfgen import canvas

    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    width, height = A4

    PINK = colors.HexColor("#ff0592")
    DARK = colors.HexColor("#1f0d1a")
    MUTED = colors.HexColor("#8a7882")
    LINE = colors.HexColor("#f4d6e6")

    currency = payroll_data["currency"]

    def fmt(amount: float) -> str:
        return f"{currency} {amount:,.2f}"

    # Header band
    c.setFillColor(PINK)
    c.rect(0, height - 30 * mm, width, 30 * mm, fill=1, stroke=0)
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 22)
    c.drawString(20 * mm, height - 17 * mm, payroll_data["clinic_name"])
    c.setFont("Helvetica", 10)
    c.drawString(20 * mm, height - 24 * mm, "PAYSLIP")
    c.drawRightString(width - 20 * mm, height - 17 * mm, f"For {payroll_data['month']}")
    c.drawRightString(
        width - 20 * mm,
        height - 24 * mm,
        f"{payroll_data['start_date']} → {payroll_data['end_date']}",
    )

    # Employee info
    y = height - 45 * mm
    c.setFillColor(DARK)
    c.setFont("Helvetica-Bold", 14)
    c.drawString(20 * mm, y, row["employee_name"])
    c.setFont("Helvetica", 10)
    c.setFillColor(MUTED)
    c.drawString(20 * mm, y - 6 * mm, f"{row['role']} · ID {row['employee_id'][:8]}")
    c.drawRightString(width - 20 * mm, y, "Hourly rate")
    c.setFillColor(DARK)
    c.setFont("Helvetica-Bold", 12)
    c.drawRightString(width - 20 * mm, y - 6 * mm, f"{fmt(row['hourly_rate'])}/h")

    # Hours block
    y -= 22 * mm
    c.setStrokeColor(LINE)
    c.setLineWidth(0.5)
    c.line(20 * mm, y + 4 * mm, width - 20 * mm, y + 4 * mm)
    c.setFillColor(MUTED)
    c.setFont("Helvetica", 9)
    c.drawString(20 * mm, y, "HOURS THIS MONTH")
    y -= 8 * mm

    def row_line(label: str, value: str, bold: bool = False) -> None:
        nonlocal y
        c.setFillColor(MUTED if not bold else DARK)
        c.setFont("Helvetica" if not bold else "Helvetica-Bold", 10 if not bold else 11)
        c.drawString(20 * mm, y, label)
        c.setFillColor(DARK)
        c.setFont("Helvetica" if not bold else "Helvetica-Bold", 10 if not bold else 11)
        c.drawRightString(width - 20 * mm, y, value)
        y -= 6 * mm

    row_line("Working days in month", str(payroll_data["working_days_in_month"]))
    row_line("Days worked", str(row["days_worked"]))
    row_line("Expected hours", f"{row['expected_hours']:.2f} h")
    row_line("Worked hours", f"{row['worked_hours']:.2f} h")
    row_line(
        f"Late arrivals ({row['late_count']} × {payroll_data['late_penalty_minutes']} min)",
        f"-{row['penalty_minutes']} min",
    )
    row_line("Effective hours", f"{row['effective_hours']:.2f} h", bold=True)

    # Earnings block
    y -= 6 * mm
    c.setStrokeColor(LINE)
    c.line(20 * mm, y + 4 * mm, width - 20 * mm, y + 4 * mm)
    c.setFillColor(MUTED)
    c.setFont("Helvetica", 9)
    c.drawString(20 * mm, y, "EARNINGS")
    y -= 8 * mm

    row_line(
        f"Regular pay ({row['regular_hours']:.2f} h × {fmt(row['hourly_rate'])})",
        fmt(row["regular_pay"]),
    )
    if row["overtime_hours"] > 0:
        row_line(
            f"Overtime ({row['overtime_hours']:.2f} h × {fmt(row['hourly_rate'])} × {payroll_data['overtime_multiplier']})",
            fmt(row["overtime_pay"]),
        )
    if row["penalty_amount"] > 0:
        c.setFillColor(MUTED)
        c.setFont("Helvetica-Oblique", 9)
        c.drawString(
            20 * mm,
            y,
            f"Implicit late deduction equivalent: −{fmt(row['penalty_amount'])}",
        )
        y -= 6 * mm

    # Net pay box
    y -= 4 * mm
    c.setFillColor(PINK)
    c.rect(20 * mm, y - 14 * mm, width - 40 * mm, 14 * mm, fill=1, stroke=0)
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 12)
    c.drawString(25 * mm, y - 9 * mm, "NET PAY")
    c.setFont("Helvetica-Bold", 16)
    c.drawRightString(width - 25 * mm, y - 9 * mm, fmt(row["net_pay"]))

    # Footer
    c.setFillColor(MUTED)
    c.setFont("Helvetica", 8)
    c.drawString(
        20 * mm,
        15 * mm,
        f"Generated by {payroll_data['clinic_name']} attendance system · {payroll_data['clinic_tz']}",
    )
    c.drawRightString(
        width - 20 * mm,
        15 * mm,
        f"Working days: {', '.join(['Mon','Tue','Wed','Thu','Fri','Sat','Sun'][d] for d in payroll_data['working_days'])}",
    )

    c.showPage()
    c.save()
    buf.seek(0)
    return buf.read()


# --- Health ---
@api.get("/")
async def root():
    return {"service": "clinic-attendance", "status": "ok"}


# --- Holidays ---
@api.get("/holidays", response_model=List[Holiday])
async def list_holidays(
    start: Optional[str] = None,
    end: Optional[str] = None,
    user: dict = Depends(get_current_user),
):
    q: dict = {}
    if start or end:
        date_q: dict = {}
        if start:
            date_q["$gte"] = start
        if end:
            date_q["$lte"] = end
        q["date"] = date_q
    docs = await db.holidays.find(q, {"_id": 0}).sort("date", 1).to_list(500)
    return [Holiday(**d) for d in docs]


@api.post("/holidays", response_model=Holiday)
async def create_holiday(body: HolidayIn, user: dict = Depends(require_admin)):
    doc = {"id": str(uuid.uuid4()), **body.model_dump(), "created_at": now_iso()}
    await db.holidays.insert_one(doc)
    doc.pop("_id", None)
    # Notify all employee-role users
    async for u in db.users.find({"role": "employee"}, {"id": 1, "_id": 0}):
        await _create_notification(
            u["id"], f"Holiday on {body.date}", f"{body.name} ({body.type})", "info"
        )
    return Holiday(**doc)


@api.delete("/holidays/{holiday_id}")
async def delete_holiday(holiday_id: str, user: dict = Depends(require_admin)):
    res = await db.holidays.delete_one({"id": holiday_id})
    if res.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Holiday not found")
    return {"ok": True}


# --- Notifications ---
@api.get("/notifications", response_model=List[NotificationOut])
async def list_notifications(user: dict = Depends(get_current_user)):
    docs = await db.notifications.find(
        {"user_id": user["id"]}, {"_id": 0}
    ).sort("created_at", -1).limit(50).to_list(50)
    return [NotificationOut(**d) for d in docs]


@api.post("/notifications/read-all")
async def mark_all_read(user: dict = Depends(get_current_user)):
    await db.notifications.update_many(
        {"user_id": user["id"], "read": False}, {"$set": {"read": True}}
    )
    return {"ok": True}


@api.post("/notifications/{nid}/read")
async def mark_read(nid: str, user: dict = Depends(get_current_user)):
    await db.notifications.update_one(
        {"id": nid, "user_id": user["id"]}, {"$set": {"read": True}}
    )
    return {"ok": True}


# --- Me (employee self-service) ---
async def _require_linked_employee(user: dict) -> dict:
    if not user.get("employee_id"):
        raise HTTPException(status_code=400, detail="Account is not linked to an employee record")
    emp = await db.employees.find_one({"id": user["employee_id"]}, {"_id": 0})
    if not emp:
        raise HTTPException(status_code=404, detail="Linked employee record not found")
    return emp


@api.get("/me/profile")
async def me_profile(user: dict = Depends(get_current_user)):
    emp = None
    if user.get("employee_id"):
        emp = await db.employees.find_one({"id": user["employee_id"]}, {"_id": 0})
    return {"user": UserOut(**user), "employee": emp}


@api.get("/me/dashboard")
async def me_dashboard(month: Optional[str] = None, user: dict = Depends(get_current_user)):
    emp = await _require_linked_employee(user)
    if not month:
        month = datetime.now(await get_clinic_tz()).date().strftime("%Y-%m")
    payroll = await _compute_payroll(month)
    my_row = next((r for r in payroll["rows"] if r["employee_id"] == emp["id"]), None)
    # leave balance: 1 paid/month - used
    month_prefix = month
    paid_used = await db.leaves.count_documents({
        "employee_id": emp["id"],
        "type": "paid",
        "status": {"$in": ["pending", "approved"]},
        "start_date": {"$gte": f"{month_prefix}-01", "$lte": f"{month_prefix}-31"},
    })
    upcoming = await db.holidays.find(
        {"date": {"$gte": datetime.now(await get_clinic_tz()).date().isoformat()}},
        {"_id": 0},
    ).sort("date", 1).limit(5).to_list(5)
    return {
        "employee": emp,
        "month": month,
        "payroll": my_row,
        "currency": payroll["currency"],
        "paid_leave_used": paid_used,
        "paid_leave_balance": max(0, 1 - paid_used),
        "upcoming_holidays": upcoming,
    }


@api.get("/me/attendance", response_model=List[AttendanceRecord])
async def me_attendance(
    start: Optional[str] = None,
    end: Optional[str] = None,
    user: dict = Depends(get_current_user),
):
    emp = await _require_linked_employee(user)
    q: dict = {"employee_id": emp["id"]}
    if start or end:
        date_q: dict = {}
        if start:
            date_q["$gte"] = start
        if end:
            date_q["$lte"] = end
        q["date"] = date_q
    docs = await db.attendance.find(q, {"_id": 0}).sort("date", -1).to_list(2000)
    return [AttendanceRecord(**d) for d in docs]


@api.get("/me/leaves", response_model=List[LeaveRecord])
async def me_leaves(user: dict = Depends(get_current_user)):
    emp = await _require_linked_employee(user)
    docs = await db.leaves.find(
        {"employee_id": emp["id"]}, {"_id": 0}
    ).sort("start_date", -1).to_list(500)
    return [LeaveRecord(**d) for d in docs]


# --- Report exports ---
def _attendance_rows(records: list) -> list:
    return [
        [
            r["date"],
            r.get("shift") or "",
            r["employee_name"],
            r["check_in"][11:16] if r.get("check_in") else "",
            r["check_out"][11:16] if r.get("check_out") else "",
            round((r.get("work_minutes") or 0) / 60.0, 2),
            "Yes" if r.get("is_late") else "No",
        ]
        for r in records
    ]


def _attendance_headers() -> list:
    return ["Date", "Shift", "Employee", "Check in", "Check out", "Hours", "Late"]


async def _fetch_attendance(start: Optional[str], end: Optional[str], employee_id: Optional[str]) -> list:
    q: dict = {}
    if start or end:
        date_q: dict = {}
        if start:
            date_q["$gte"] = start
        if end:
            date_q["$lte"] = end
        q["date"] = date_q
    if employee_id:
        q["employee_id"] = employee_id
    return await db.attendance.find(q, {"_id": 0}).sort("date", -1).to_list(5000)


@api.get("/reports/attendance.xlsx")
async def export_attendance_xlsx(
    start: Optional[str] = None,
    end: Optional[str] = None,
    employee_id: Optional[str] = None,
    user: dict = Depends(get_current_user),
):
    from io import BytesIO
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    from fastapi.responses import Response

    records = await _fetch_attendance(start, end, employee_id)
    wb = Workbook()
    ws = wb.active
    ws.title = "Attendance"
    headers = _attendance_headers()
    ws.append(headers)
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="FF0592")
        cell.alignment = Alignment(horizontal="left")
    for row in _attendance_rows(records):
        ws.append(row)
    for col_idx, _ in enumerate(headers, 1):
        ws.column_dimensions[ws.cell(row=1, column=col_idx).column_letter].width = 16
    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    fname = f"attendance_{start or 'all'}_{end or 'all'}.xlsx"
    return Response(
        content=buf.read(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@api.get("/reports/attendance.pdf")
async def export_attendance_pdf(
    start: Optional[str] = None,
    end: Optional[str] = None,
    employee_id: Optional[str] = None,
    user: dict = Depends(get_current_user),
):
    from io import BytesIO
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
    from fastapi.responses import Response

    records = await _fetch_attendance(start, end, employee_id)
    settings = await get_settings()
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), topMargin=30, bottomMargin=30, leftMargin=30, rightMargin=30)
    styles = getSampleStyleSheet()
    title = Paragraph(
        f"<b>{settings['clinic_name']}</b> &mdash; Attendance Report "
        f"({start or 'beginning'} → {end or 'today'})",
        styles["Title"],
    )
    table_data = [_attendance_headers()] + _attendance_rows(records)
    tbl = Table(table_data, repeatRows=1)
    tbl.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#FF0592")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.HexColor("#FFF4FA"), colors.white]),
            ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#F4D6E6")),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ])
    )
    doc.build([title, Spacer(1, 12), tbl])
    buf.seek(0)
    fname = f"attendance_{start or 'all'}_{end or 'all'}.pdf"
    return Response(
        content=buf.read(),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


# --- Bootstrap ---
app.include_router(api)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=False,
    allow_origins=os.environ.get("CORS_ORIGINS", "*").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)


@app.on_event("startup")
async def on_startup():
    await db.users.create_index("email", unique=True)
    await db.users.create_index("employee_id")
    await db.employees.create_index("fingerprint_id")
    await db.attendance.create_index([("employee_id", 1), ("date", 1), ("shift", 1)])
    await db.leaves.create_index([("employee_id", 1), ("start_date", 1)])
    await db.leaves.create_index("status")
    await db.holidays.create_index("date", unique=False)
    await db.notifications.create_index([("user_id", 1), ("created_at", -1)])
    await seed_admin()
    await seed_default_shift()
    await get_settings()  # ensure settings doc exists


async def seed_admin():
    email = os.environ.get("ADMIN_EMAIL", "admin@clinic.com").lower()
    password = os.environ.get("ADMIN_PASSWORD", "admin123")
    existing = await db.users.find_one({"email": email})
    if existing is None:
        await db.users.insert_one(
            {
                "id": str(uuid.uuid4()),
                "email": email,
                "password_hash": hash_password(password),
                "name": "Admin",
                "role": "admin",
                "created_at": now_iso(),
            }
        )
        logger.info("Seeded admin user %s", email)
    elif not verify_password(password, existing["password_hash"]):
        await db.users.update_one({"email": email}, {"$set": {"password_hash": hash_password(password)}})
        logger.info("Updated admin password for %s", email)


async def seed_default_shift():
    count = await db.shifts.count_documents({})
    if count == 0:
        await db.shifts.insert_one(
            {
                "id": str(uuid.uuid4()),
                "name": "Morning",
                "start_time": "09:00",
                "end_time": "17:00",
                "late_threshold_minutes": 10,
                "created_at": now_iso(),
            }
        )


@app.on_event("shutdown")
async def on_shutdown():
    client.close()
