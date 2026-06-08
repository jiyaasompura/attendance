# Rosewood Clinic — Local Fingerprint Bridge

This is a tiny Python script that runs on the **clinic PC** connected to the USB
fingerprint sensor and forwards scans to the hosted attendance backend.

## Why a bridge?

Browser sandboxes cannot speak to native USB/UART fingerprint sensors. The web
dashboard, kiosk UI, employee enrollment and reporting all live online — this
script is the only piece that needs to run locally next to the hardware.

## Supported sensors

- ZK / ZKTeco UART sensors (e.g. ZFM-20, R307) via `pyfingerprint`
- Adafruit fingerprint sensor (R305/R307) via `pyfingerprint`
- Anything `libfprint` supports on Linux (Digital Persona, etc.) — see notes
  below.

## Install

```bash
pip install pyfingerprint requests python-dotenv
```

## Configure

Create a `.env` next to `bridge.py`:

```
BACKEND_URL=https://your-clinic.example.com
FP_DEVICE_PORT=/dev/ttyUSB0   # COM3 on Windows
FP_DEVICE_BAUD=57600
FP_DEVICE_ID=clinic-front-desk
```

## Run

```bash
python bridge.py            # auto: tries real sensor, falls back to sim
python bridge.py sim        # explicit simulation mode (type ids manually)
```

In **simulation mode** you can paste the `fingerprint_id` printed after enrolling
an employee in the admin UI to verify the whole loop without the sensor.

## How enrollment works

1. In the admin web app, open **Employees** → **Add employee** (no fingerprint yet).
2. Copy the new employee's `id` (the row's edit URL or the API response).
3. Grab a JWT from the admin web app (DevTools → Application →
   `localStorage['clinic_token']`).
4. On the clinic PC:
   ```bash
   BACKEND_TOKEN=<paste-jwt> python enroll.py <employee_id>
   ```
   Follow the prompts — the sensor will ask for two scans of the same finger.
   On success the script stores the template on the sensor's flash and POSTs
   the generated `fingerprint_id` to `/api/employees/<id>/pair-fingerprint`.
5. Run `python bridge.py` to start the daily check-in loop — scans will now
   match the stored template and toggle attendance.

For testing without hardware, run either script with `--sim` (or just press
enter at the sensor-port detection failure) and type any unique string as the
`fingerprint_id`.

## Security tips

- Run the bridge under a non-root user with serial port access.
- Use HTTPS + a network-restricted backend reverse proxy.
- Treat the `fingerprint_id` as a secret — anyone with it can clock someone in.
