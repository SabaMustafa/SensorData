import os
from datetime import timedelta

from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Load settings from a local .env file (copy .env.example to .env)
load_dotenv(os.path.join(BASE_DIR, ".env"))


def _bool(name, default):
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


SQLITE_URL = "sqlite:///" + os.path.join(BASE_DIR, "instance", "beehive.db")


def database_url(env):
    """Where the data is kept, chosen from the settings in .env:

    1. DATABASE_URL, a full address (hosting services give you one), or
    2. DB_PASSWORD (+ optional DB_NAME, DB_USER, DB_HOST, DB_PORT):
       PostgreSQL on this computer. The password may contain any characters.
    3. Neither: the SQLite file instance/beehive.db.
    """
    url = (env.get("DATABASE_URL") or "").strip()
    if url:
        # Hosting services often write postgres://; SQLAlchemy needs the driver name.
        for prefix in ("postgres://", "postgresql://"):
            if url.startswith(prefix):
                return "postgresql+psycopg://" + url[len(prefix):]
        return url

    password = env.get("DB_PASSWORD") or ""
    if password:
        from sqlalchemy.engine import URL

        return URL.create(
            "postgresql+psycopg",
            username=env.get("DB_USER") or "postgres",
            password=password,
            host=env.get("DB_HOST") or "localhost",
            port=int(env.get("DB_PORT") or 5432),
            database=env.get("DB_NAME") or "hivewatch",
        ).render_as_string(hide_password=False)

    return SQLITE_URL


class Config:
    # ---------------------------------------------------------
    # Flask
    # ---------------------------------------------------------
    # Signs the app's sign-in passes and the website's cookie. It must be
    # secret: anyone who knows it could pretend to be any user. Without one
    # in .env a random key is made at each start (everyone is signed out
    # when the server restarts).
    SECRET_KEY = os.getenv("SECRET_KEY", "").strip()
    if not SECRET_KEY or SECRET_KEY.startswith("change-me"):
        import secrets

        print("WARNING: no SECRET_KEY in .env; using a temporary one.", flush=True)
        SECRET_KEY = secrets.token_hex(32)

    # Website sign-in cookie: kept for 30 days, never readable by page
    # scripts, and not sent along when another website makes the request.
    PERMANENT_SESSION_LIFETIME = timedelta(days=30)
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"

    # ---------------------------------------------------------
    # Database: see database_url() above
    # ---------------------------------------------------------
    SQLALCHEMY_DATABASE_URI = database_url(os.environ)
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    # Give up after 5 seconds if PostgreSQL is not running (SQLite ignores this).
    SQLALCHEMY_ENGINE_OPTIONS = (
        {"connect_args": {"connect_timeout": 5}}
        if SQLALCHEMY_DATABASE_URI.startswith("postgresql")
        else {}
    )

    # ---------------------------------------------------------
    # Default hive (created automatically on first start)
    # ---------------------------------------------------------
    DEFAULT_HIVE_NAME = os.getenv("DEFAULT_HIVE_NAME", "Hive 1")
    DEFAULT_HIVE_LOCATION = os.getenv("DEFAULT_HIVE_LOCATION", "Garden")
    # The Raspberry Pi must send this key in the X-API-Key header
    DEFAULT_HIVE_API_KEY = os.getenv("DEFAULT_HIVE_API_KEY", "dev-hive-1-key")

    # ---------------------------------------------------------
    # Camera
    # CAMERA_URL: the Pi stream, e.g. http://192.168.1.50:8000/stream.mjpg
    #             or "0" for a webcam plugged into this computer.
    # If the live camera is unavailable, the demo video is shown instead
    # (when CAMERA_FALLBACK_TO_DEMO is true) and the live camera is retried.
    # ---------------------------------------------------------
    CAMERA_ENABLED = _bool("CAMERA_ENABLED", True)
    CAMERA_URL = os.getenv("CAMERA_URL", "").strip()
    CAMERA_FALLBACK_TO_DEMO = _bool("CAMERA_FALLBACK_TO_DEMO", True)
    CAMERA_RETRY_SECONDS = int(os.getenv("CAMERA_RETRY_SECONDS", "30"))
    DEMO_VIDEO_PATH = os.getenv(
        "DEMO_VIDEO_PATH", os.path.join(BASE_DIR, "data", "demo", "DemoVideo.mp4")
    )
    STREAM_JPEG_QUALITY = int(os.getenv("STREAM_JPEG_QUALITY", "80"))

    # ---------------------------------------------------------
    # Queen detection
    # 0.17 was selected from the validation/F1-based threshold analysis
    # ---------------------------------------------------------
    DETECTION_ENABLED = _bool("DETECTION_ENABLED", True)
    QUEEN_MODEL_PATH = os.getenv(
        "QUEEN_MODEL_PATH", os.path.join(BASE_DIR, "models", "best.pt")
    )
    QUEEN_CONF = float(os.getenv("QUEEN_CONF", "0.17"))
    # Run YOLO on every Nth frame to save CPU (1 = every frame)
    DETECT_EVERY_N_FRAMES = int(os.getenv("DETECT_EVERY_N_FRAMES", "2"))

    # ---------------------------------------------------------
    # Sensors
    # Hive is shown as "offline" if no reading arrives within this time
    # ---------------------------------------------------------
    SENSOR_OFFLINE_AFTER_SECONDS = int(os.getenv("SENSOR_OFFLINE_AFTER_SECONDS", "180"))

    # ---------------------------------------------------------
    # Audio from the Pi (bee-node)
    # Recordings are saved as files here, one folder per hive.
    # A 5-minute 16 kHz recording is about 10 MB.
    # ---------------------------------------------------------
    AUDIO_DIR = os.getenv("AUDIO_DIR", os.path.join(BASE_DIR, "instance", "audio"))
    MAX_AUDIO_MB = int(os.getenv("MAX_AUDIO_MB", "500"))
    # Starting value of the dashboard's "Receive recordings" switch. After the
    # first start the switch is saved in the database and this is not used.
    AUDIO_UPLOADS_ENABLED = _bool("AUDIO_UPLOADS_ENABLED", True)
    # Recordings are refused once they use this much disk space (0 = no limit)
    AUDIO_MAX_STORAGE_GB = float(os.getenv("AUDIO_MAX_STORAGE_GB", "5"))

    # ---------------------------------------------------------
    # Pi health reports (the Pi sends one every 15 minutes)
    # ---------------------------------------------------------
    # The dashboard warns when no report has arrived for this long: two
    # missed reports, plus a few minutes for a slow connection
    PI_HEALTH_STALE_MINUTES = int(os.getenv("PI_HEALTH_STALE_MINUTES", "35"))
    # Older reports are deleted
    PI_HEALTH_KEEP_DAYS = int(os.getenv("PI_HEALTH_KEEP_DAYS", "30"))

    # ---------------------------------------------------------
    # Model information shown on the dashboard
    # ---------------------------------------------------------
    MODEL_INFO = {
        "name": "YOLOv8n Baseline",
        "size": "5.96 MB",
        "parameters": "3.01M",
        "cpu_fps": "34.70 FPS",
    }

    DASHBOARD_TITLE = "BeeHive Monitoring"
    DASHBOARD_SUBTITLE = "Live hive camera, queen detection and sensor monitoring"

    # Google Analytics 4 measurement ID for the home page (e.g. G-XXXXXXXXXX); empty = off
    GA_MEASUREMENT_ID = os.getenv("GA_MEASUREMENT_ID", "")


class TestConfig(Config):
    TESTING = True
    SECRET_KEY = "test-only-secret"
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SQLALCHEMY_ENGINE_OPTIONS = {}  # tests never touch PostgreSQL
    CAMERA_ENABLED = False
    DETECTION_ENABLED = False
    DEFAULT_HIVE_API_KEY = "test-key"
    AUDIO_DIR = os.path.join(BASE_DIR, "instance", "test-audio")
