"""Real-sensor enrollment utility for the Rosewood Clinic attendance system.

Captures a fingerprint template from the connected USB sensor, stores it on the
sensor's internal flash, and pairs the resulting template id with an employee in
the backend.

Usage:
    python enroll.py <employee_id>

Environment variables (same .env as bridge.py):
    BACKEND_URL=...
    BACKEND_TOKEN=...          # admin or manager JWT (paste from web app DevTools)
    FP_DEVICE_PORT=/dev/ttyUSB0
    FP_DEVICE_BAUD=57600
"""
from __future__ import annotations

import os
import sys
import time
import logging
from typing import Optional

import requests
from dotenv import load_dotenv

load_dotenv()

BACKEND_URL = os.environ.get("BACKEND_URL", "http://localhost:8001")
BACKEND_TOKEN = os.environ.get("BACKEND_TOKEN", "")
DEVICE_PORT = os.environ.get("FP_DEVICE_PORT", "/dev/ttyUSB0")
DEVICE_BAUD = int(os.environ.get("FP_DEVICE_BAUD", "57600"))
DEVICE_ADDR = int(os.environ.get("FP_DEVICE_ADDR", "0xFFFFFFFF"), 16)
DEVICE_PWD = int(os.environ.get("FP_DEVICE_PWD", "0x00000000"), 16)
DEVICE_ID = os.environ.get("FP_DEVICE_ID", "clinic-front-desk")

logging.basicConfig(level=logging.INFO, format="%(asctime)s [enroll] %(message)s")
log = logging.getLogger(__name__)


def pair(employee_id: str, fingerprint_id: str) -> None:
    if not BACKEND_TOKEN:
        log.error("BACKEND_TOKEN missing. Paste a JWT from the web app (DevTools → localStorage['clinic_token']).")
        sys.exit(2)
    url = f"{BACKEND_URL.rstrip('/')}/api/employees/{employee_id}/pair-fingerprint"
    r = requests.post(
        url,
        json={"fingerprint_id": fingerprint_id},
        headers={"Authorization": f"Bearer {BACKEND_TOKEN}"},
        timeout=10,
    )
    if r.status_code == 200:
        log.info("Paired %s with %s", employee_id, fingerprint_id)
        print("OK", r.json())
    else:
        log.error("pair failed %s: %s", r.status_code, r.text)
        sys.exit(1)


def wait_for_finger(prompt: str, sensor) -> None:
    log.info(prompt)
    while not sensor.readImage():
        time.sleep(0.1)


def enroll_with_sensor(employee_id: str) -> None:
    from pyfingerprint.pyfingerprint import PyFingerprint  # type: ignore

    log.info("Connecting to sensor on %s @ %d", DEVICE_PORT, DEVICE_BAUD)
    f = PyFingerprint(DEVICE_PORT, DEVICE_BAUD, DEVICE_ADDR, DEVICE_PWD)
    if not f.verifyPassword():
        raise RuntimeError("Sensor password verification failed")

    wait_for_finger("Place the employee's finger on the sensor…", f)
    f.convertImage(0x01)
    # Check for duplicates already on the sensor
    result = f.searchTemplate()
    if result[0] >= 0:
        log.warning(
            "Finger already enrolled on the sensor at position %d. Aborting.",
            result[0],
        )
        sys.exit(1)

    log.info("Lift finger…")
    while f.readImage():
        time.sleep(0.1)

    wait_for_finger("Place the same finger again to confirm…", f)
    f.convertImage(0x02)
    if f.compareCharacteristics() == 0:
        log.error("Fingerprints do not match. Try again.")
        sys.exit(1)

    f.createTemplate()
    position = f.storeTemplate()
    fingerprint_id = f"fp_pos_{position:04d}"
    log.info("Stored on sensor at position %d -> fingerprint_id=%s", position, fingerprint_id)
    pair(employee_id, fingerprint_id)


def enroll_simulation(employee_id: str) -> None:
    log.info("Simulation mode: type a stable id to pair with the employee.")
    fid = input("fingerprint_id> ").strip()
    if not fid:
        log.error("empty id")
        sys.exit(1)
    pair(employee_id, fid)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python enroll.py <employee_id> [--sim]")
        sys.exit(1)
    emp_id = sys.argv[1]
    if "--sim" in sys.argv:
        enroll_simulation(emp_id)
    else:
        try:
            enroll_with_sensor(emp_id)
        except ModuleNotFoundError:
            log.warning("pyfingerprint not installed — falling back to simulation mode.")
            enroll_simulation(emp_id)
        except Exception as exc:
            log.error("sensor unavailable (%s) — falling back to simulation mode.", exc)
            enroll_simulation(emp_id)
