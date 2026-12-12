from datetime import datetime, timedelta, timezone

from app.extensions import db
from app.models import PiHealthReport, utcnow


def iso_ago(**kwargs):
    return (datetime.now(timezone.utc) - timedelta(**kwargs)).isoformat(timespec="seconds")


def healthy_report(**overrides):
    report = {
        "reported_at": iso_ago(seconds=1),
        "device_id": "pi5-node-01",
        "uptime_s": 3600,
        "disk": {"free_gb": 22.0, "total_gb": 58.0, "free_pct": 38.0},
        "wifi": {"ssid": "HiveWiFi", "signal_dbm": -61},
        "cpu_temp_c": 52.0,
        "drive": {"enabled": True, "pending": 3, "failed": 0, "last_upload_utc": iso_ago(minutes=20)},
        "laptop_queue": {"readings": 0, "analysis": 0, "recordings": 1},
        "sensors": {"available": True, "error": ""},
    }
    report.update(overrides)
    return report


def test_health_report_needs_the_pi_key(client):
    assert client.post("/api/v1/hives/1/health", json=healthy_report()).status_code == 401


def test_health_report_needs_sign_in_to_read(client, auth):
    client.post("/api/v1/hives/1/health", headers=auth, json=healthy_report())
    assert client.get("/api/v1/hives/1/health").status_code == 401


def test_no_report_yet(client, user):
    health = client.get("/api/v1/hives/1/health", headers=user).json
    assert health["level"] == "unknown" and health["report"] is None


def test_healthy_report_shows_all_good(client, auth, user):
    res = client.post("/api/v1/hives/1/health", headers=auth, json=healthy_report())
    assert res.status_code == 201 and res.json["warnings"] == []

    health = client.get("/api/v1/hives/1/health", headers=user).json
    assert health["level"] == "ok" and health["reporting"] is True
    assert health["report"]["wifi"]["ssid"] == "HiveWiFi"

    # The dashboard gets the same thing in its status poll
    assert client.get("/api/v1/hives/1/status", headers=user).json["pi_health"]["level"] == "ok"


def test_stuck_drive_uploads_are_critical(client, auth, user):
    drive = {"enabled": True, "pending": 1113, "failed": 79, "last_upload_utc": iso_ago(hours=29)}
    client.post("/api/v1/hives/1/health", headers=auth, json=healthy_report(drive=drive))

    health = client.get("/api/v1/hives/1/health", headers=user).json
    assert health["level"] == "critical"
    assert "Google Drive uploads have stopped" in health["warnings"][0]["message"]
    assert "1113 files waiting" in health["warnings"][0]["message"]


def test_low_disk_and_weak_wifi(client, auth, user):
    report = healthy_report(disk={"free_gb": 4.0, "total_gb": 58.0, "free_pct": 7.0},
                            wifi={"ssid": "HiveWiFi", "signal_dbm": -84})
    client.post("/api/v1/hives/1/health", headers=auth, json=report)

    warnings = client.get("/api/v1/hives/1/health", headers=user).json["warnings"]
    assert [w["level"] for w in warnings] == ["critical", "warning"]
    assert "7% free" in warnings[0]["message"] and "-84 dBm" in warnings[1]["message"]


def test_silent_pi_is_reported(app, client, auth, user):
    client.post("/api/v1/hives/1/health", headers=auth, json=healthy_report())
    with app.app_context():
        row = PiHealthReport.query.one()
        row.received_at = utcnow() - timedelta(minutes=40)
        db.session.commit()

    health = client.get("/api/v1/hives/1/health", headers=user).json
    assert health["reporting"] is False and health["level"] == "critical"
    assert "has not reported for 40 min" in health["warnings"][0]["message"]


def test_old_reports_are_deleted(app, client, auth):
    client.post("/api/v1/hives/1/health", headers=auth, json=healthy_report())
    with app.app_context():
        PiHealthReport.query.one().received_at = utcnow() - timedelta(days=45)
        db.session.commit()

    client.post("/api/v1/hives/1/health", headers=auth, json=healthy_report())
    with app.app_context():
        assert PiHealthReport.query.count() == 1


def test_bad_health_reports_are_refused(client, auth):
    for body in ([], "ok", {}):
        assert client.post("/api/v1/hives/1/health", headers=auth, json=body).status_code == 400


def test_daily_upload_schedule_is_not_an_alarm(client, auth, user):
    # Uploading once a day: 30 hours since the last upload is still normal.
    drive = {"enabled": True, "pending": 40, "failed": 0, "interval_hours": 24,
             "last_upload_utc": iso_ago(hours=30)}
    client.post("/api/v1/hives/1/health", headers=auth, json=healthy_report(drive=drive))
    assert client.get("/api/v1/hives/1/health", headers=user).json["level"] == "ok"


def test_fresh_install_without_failures_is_not_an_alarm(client, auth, user):
    drive = {"enabled": True, "pending": 5, "failed": 0, "last_upload_utc": None}
    client.post("/api/v1/hives/1/health", headers=auth, json=healthy_report(drive=drive))
    assert client.get("/api/v1/hives/1/health", headers=user).json["level"] == "ok"
