# Queen Bee Watch — Version 2

Live hive camera with YOLO queen detection, plus Raspberry Pi sensor data
(temperature, humidity, weight, ...) on a web dashboard. Built API-first, so the
same server will also serve the future mobile app.

Version 1 stays untouched in `../bee_hive_app` (including all training scripts
and datasets). This folder only contains what the application needs.

## How it fits together

```
 Raspberry Pi                              This PC (Flask server)                 Clients
 ────────────                              ──────────────────────                 ───────
 camera_stream.py ── MJPEG video ───────►  camera thread + YOLO  ── /video_feed ─► Web dashboard
 sensor_sender.py ── POST /api/v1/... ──►  API + SQLite database ── /api/v1 ────► Mobile app (later)
```

* If the Pi camera is offline, the dashboard shows the demo video and keeps
  trying to reconnect (every 30 s).
* If the server is offline, the Pi keeps readings in `pi/unsent_readings.jsonl`
  and sends them later — no data is lost.

## Project layout

```
run.py                  start the server
config.py               all settings (values come from .env)
app/
  __init__.py           create_app(): database, default hive, camera thread
  models.py             database tables: Hive, SensorReading, QueenEvent
  api/routes.py         JSON API  (/api/v1/...)
  dashboard/routes.py   web pages (/, /hives/<id>, /mobile)
  streaming/routes.py   video stream (/video_feed/<id>, /snapshot/<id>.jpg)
  services/camera.py    live camera reader, reconnect, demo fallback
  services/detector.py  YOLO queen detector + box tracker
  templates/, static/   HTML, CSS, JavaScript
models/                 best.pt (queen model), bee_count_best.pt (for later)
data/demo/              DemoVideo.mp4
pi/                     scripts that run ON the Raspberry Pi
tests/                  automatic API tests (pytest)
```

## 1. Run on this PC

```bash
cd C:\Users\kgj6801\PycharmProjects\bee_hive_app_v2
.venv\Scripts\activate
copy .env.example .env        # then edit .env
python run.py
```

Open http://localhost:5000. Without a camera configured you will see the demo video.

**Database:** with `DB_PASSWORD` set in `.env`, the server uses PostgreSQL
(database `hivewatch` on this computer, which must be running); without it, the
SQLite file `instance/beehive.db`. On a new database, create the first admin with
`python manage_users.py create-admin`.

**Test without the Pi** — in a second terminal, send simulated sensor data:

```bash
.venv\Scripts\python pi\sensor_sender.py --driver simulated --interval 10
```

**Run the tests:**

```bash
.venv\Scripts\python -m pytest
```

If you set the project up again from scratch:
`py -3.13 -m venv .venv` then `.venv\Scripts\pip install -r requirements.txt`.

## 2. Connect the Raspberry Pi

1. **Find the IP addresses.** On the PC run `ipconfig` (e.g. `192.168.1.20`).
   On the Pi run `hostname -I` (e.g. `192.168.1.50`). Give both a fixed IP in your router if possible.
2. **Copy the `pi` folder to the Pi**, e.g. to `/home/pi/hive/pi`.
3. **Install on the Pi:**
   ```bash
   python3 -m venv --system-site-packages ~/hive-venv
   ~/hive-venv/bin/pip install -r ~/hive/pi/requirements-pi.txt
   ```
4. **Camera:** test it, then open `http://192.168.1.50:8000/stream.mjpg` in a browser.
   ```bash
   ~/hive-venv/bin/python ~/hive/pi/camera_stream.py --camera usb      # USB webcam
   ~/hive-venv/bin/python ~/hive/pi/camera_stream.py --camera picam    # Pi Camera Module
   ```
5. **Sensors:** `cp .env.example .env` in the `pi` folder and set `SERVER_URL`,
   `API_KEY` and `SENSOR_DRIVER`. Put your existing sensor-reading code into
   `read_custom()` in `sensor_sender.py` and use `SENSOR_DRIVER=custom`
   (or use the ready `dht22` / `bme280` drivers). Test once:
   ```bash
   ~/hive-venv/bin/python ~/hive/pi/sensor_sender.py --once
   ```
6. **On the PC**, set in `.env`:
   `CAMERA_URL=http://192.168.1.50:8000/stream.mjpg` and restart `python run.py`.
7. **Start automatically at boot** (on the Pi): see the instructions at the top of
   `pi/systemd/hive-camera.service` and `pi/systemd/hive-sensors.service`.

**Windows firewall:** the first time `run.py` starts, allow Python on *private networks*,
otherwise the Pi cannot reach port 5000.

## 3. Publish the home page (GitHub Pages)

Only the home page goes online. The dashboard, the API and the hive data stay on this PC.

1. On GitHub: **Settings → Pages → Source: GitHub Actions**.
2. Optional, Google Analytics: **Settings → Secrets and variables → Actions → Variables**,
   add `GA_MEASUREMENT_ID` with your GA4 ID (`G-XXXXXXXXXX`).
3. Push to `main`, or run **Actions → Publish home page → Run workflow**.
   The site appears at `https://<user>.github.io/<repo>/`.

To preview it locally: `python build_site.py`, then open `_site/index.html`.
To use Google Analytics on the Flask page too, set `GA_MEASUREMENT_ID` in `.env`.

## API reference (v1)

Who may use it: **open** = anyone, **user** = signed in (website cookie or app token
`Authorization: Bearer <token>`), **admin** = signed-in admin, **pi** = header `X-API-Key`.

| Method | Endpoint | Who | Purpose |
|---|---|---|---|
| GET  | `/api/v1/health` | open | Server is running |
| GET  | `/api/v1/hives/1/public` | open | A few live numbers for the public home page |
| GET  | `/api/v1/hives` | user | List hives |
| GET  | `/api/v1/hives/1/status` | user | Latest sensors, queen status, camera state |
| POST | `/api/v1/hives/1/readings` | pi | Pi sends readings |
| GET  | `/api/v1/hives/1/readings?hours=24` | user | History for charts |
| GET  | `/api/v1/hives/1/queen/events?hours=24` | user | When the queen was seen on the live camera |
| POST | `/api/v1/detect` | user | Queen detection on one image (JSON base64 or file upload) |
| POST | `/api/v1/hives/1/audio-analysis` | pi | bee-node sends audio analysis results |
| GET  | `/api/v1/hives/1/audio-analysis?hours=24` | user | Audio analysis history |
| PUT  | `/api/v1/hives/1/recordings/<file>.WAV` | pi | bee-node uploads one WAV recording |
| GET  | `/api/v1/hives/1/recordings?hours=24` | user | List of recordings |
| GET  | `/api/v1/hives/1/recordings/<file>.WAV` | user | Download / play one recording |
| GET  | `/api/v1/hives/1/settings` | user or pi | Recordings switch and disk use |
| PUT  | `/api/v1/hives/1/settings` | admin | Turn receiving recordings on or off |
| GET  | `/video_feed/1`, `/snapshot/1.jpg` | user | Live video and one still picture |

Website pages: `/` (home) is open; `/dashboard`, `/hives/1` and `/mobile` send you to
`/login` first. Sign in with the same username or email and password as the mobile app.

**Accounts** (shared by the website and the mobile app; code in `app/accounts/`):

| Method | Endpoint | Purpose |
|---|---|---|
| POST   | `/api/v1/auth/signup` | Ask for an account (name, username, email, password); an admin approves it |
| POST   | `/api/v1/auth/login` | Sign in with `login` (username or email) and `password`; returns a token |
| GET    | `/api/v1/auth/me` | The signed-in user, plus a fresh token (header `Authorization: Bearer <token>`) |
| GET    | `/api/v1/admin/users` | Admin: list accounts |
| POST   | `/api/v1/admin/users/<id>/status` | Admin: `{"status": "approved"}` or `"blocked"` |
| DELETE | `/api/v1/admin/users/<id>` | Admin: delete an account |

Create the first admin with `python manage_users.py create-admin`
(also: `list`, `approve`, `block`, `username`; run it without arguments for help).

Readings already stored for the same hive and `recorded_at` are skipped, so a
sender that retries after a dropped connection never stores a reading twice.
Recordings are saved under `instance/audio/<hive id>/` (`AUDIO_DIR` in `.env`).

Reading format (single object, a list, or `{"readings": [...]}`):

```json
{"temperature_c": 34.6, "humidity_pct": 58.2, "weight_kg": 41.3,
 "recorded_at": "2026-10-25T14:30:00Z", "sound_db": 52}
```

Unknown fields such as `sound_db` are stored too, so new sensors need no server change.

## Notes and next steps

* **Phone camera page** (`/mobile`): phones allow camera access only over HTTPS.
  Put `cert.pem` and `key.pem` into a `certs/` folder (the ones from version 1 work)
  and `run.py` will use HTTPS automatically.
* **API key:** change `DEFAULT_HIVE_API_KEY` in `.env` *before the first start*
  (it is saved when the database is created).
* **Database:** SQLite file `instance/beehive.db`. Moving to PostgreSQL later
  only needs `DATABASE_URL` in `.env`.
* Planned later: user login, alerts (temperature / queen not seen), more hives,
  database migrations (Flask-Migrate), on-phone detection (export `best.pt` to TFLite/CoreML).
