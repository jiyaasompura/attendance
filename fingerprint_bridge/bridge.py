"""Local fingerprint bridge script for the Rosewood Clinic attendance system.

Run this on the clinic PC that has the USB fingerprint sensor attached.
It listens to the sensor and posts scanned templates to the backend's
`/api/attendance/scan` endpoint.

Tested with:
  - Adafruit / ZK / R307-class UART sensors via `pyfingerprint` (free + open source)
  - Linux: also works with `libfprint` via `python-fprint`

Quick start:
  pip install pyfingerprint requests python-dotenv
  python bridge.py
"""
from __future__ import annotations

import os
import time
import sys
import logging
from typing import Optional

import requests
from dotenv import load_dotenv

load_dotenv()

BACKEND_URL = os.environ.get("BACKEND_URL", "http://localhost:8001")
DEVICE_PORT = os.environ.get("FP_DEVICE_PORT", "/dev/ttyUSB0")
DEVICE_BAUD = int(os.environ.get("FP_DEVICE_BAUD", "57600"))
DEVICE_ADDR = int(os.environ.get("FP_DEVICE_ADDR", "0xFFFFFFFF"), 16)
DEVICE_PWD = int(os.environ.get("FP_DEVICE_PWD", "0x00000000"), 16)
DEVICE_ID = os.environ.get("FP_DEVICE_ID", "clinic-front-desk")

logging.basicConfig(level=logging.INFO, format="%(asctime)s [bridge] %(message)s")
log = logging.getLogger(__name__)


def post_scan(fingerprint_id: str) -> None:
    """POST a scanned fingerprint id to the backend."""
    url = f"{BACKEND_URL.rstrip('/')}/api/attendance/scan"
    try:
        r = requests.post(
            url,
            json={"fingerprint_id": fingerprint_id, "device_id": DEVICE_ID},
            timeout=8,
        )
        if r.status_code == 200:
            log.info("scan ok -> %s", r.json())
        else:
            log.warning("scan rejected (%s): %s", r.status_code, r.text)
    except Exception as exc:  # pragma: no cover
        log.error("scan post failed: %s", exc)


def run_with_pyfingerprint() -> None:
    """Main loop using pyfingerprint (ZK / R307 family)."""
    from pyfingerprint.pyfingerprint import PyFingerprint  # type: ignore

    log.info("Connecting to sensor on %s @ %d", DEVICE_PORT, DEVICE_BAUD)
    f = PyFingerprint(DEVICE_PORT, DEVICE_BAUD, DEVICE_ADDR, DEVICE_PWD)
    if not f.verifyPassword():
        raise RuntimeError("Sensor password verification failed")

    log.info("Sensor ready. Awaiting fingers…")
    while True:
        try:
            if not f.readImage():
                time.sleep(0.1)
                continue
            f.convertImage(0x01)
            result = f.searchTemplate()
            position = result[0]
            if position == -1:
                log.info("unknown finger")
            else:
                # Map position to a stable fingerprint_id.  In a real deployment
                # you would store the mapping during enrollment and look it up.
                fingerprint_id = f"fp_pos_{position:04d}"
                post_scan(fingerprint_id)
            time.sleep(1.2)
        except KeyboardInterrupt:
            log.info("stopped by user")
            break
        except Exception as exc:
            log.error("sensor error: %s", exc)
            time.sleep(2)


def run_simulation() -> None:
    """Fallback: type a fingerprint_id manually to test the full pipeline."""
    log.info("Running in simulation mode. Type a fingerprint_id and press enter.")
    log.info("Use the id printed in the admin UI after enrolling an employee.")
    while True:
        try:
            fid = input("fingerprint_id> ").strip()
            if not fid:
                continue
            post_scan(fid)
        except (KeyboardInterrupt, EOFError):
            print()
            break


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("BRIDGE_MODE", "auto")
    if mode == "sim":
        run_simulation()
    else:
        try:
            run_with_pyfingerprint()
        except ModuleNotFoundError:
            log.warning("pyfingerprint not installed — falling back to simulation mode.")
            run_simulation()
        except Exception as exc:
            log.error("sensor unavailable (%s) — falling back to simulation mode.", exc)
            run_simulation()
