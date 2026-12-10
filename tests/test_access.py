"""Who may see and change what: the locks on the hive data and the website sign-in."""
import pytest

from app.accounts.models import User
from app.extensions import db

# Everything a stranger must NOT be able to read.
LOCKED = [
    ("get", "/api/v1/hives"),
    ("get", "/api/v1/hives/1"),
    ("get", "/api/v1/hives/1/status"),
    ("get", "/api/v1/hives/1/readings?hours=24"),
    ("get", "/api/v1/hives/1/queen/events"),
    ("get", "/api/v1/hives/1/audio-analysis"),
    ("get", "/api/v1/hives/1/recordings"),
    ("get", "/api/v1/hives/1/recordings/a.WAV"),
    ("get", "/api/v1/hives/1/settings"),
    ("put", "/api/v1/hives/1/settings"),
    ("post", "/api/v1/detect"),
    ("get", "/video_feed/1"),
    ("get", "/snapshot/1.jpg"),
]


@pytest.mark.parametrize("method,path", LOCKED)
def test_strangers_are_refused(client, method, path):
    assert getattr(client, method)(path).status_code == 401


@pytest.mark.parametrize("method,path", [(m, p) for m, p in LOCKED if p != "/api/v1/hives/1/settings"])
def test_the_pi_key_cannot_read_hive_data(client, auth, method, path):
    # The Pi's key only sends data in; it is not a way to read everything out.
    assert getattr(client, method)(path, headers=auth).status_code == 401


def test_pi_and_users_can_read_the_settings(client, auth, user):
    assert client.get("/api/v1/hives/1/settings", headers=auth).status_code == 200
    assert client.get("/api/v1/hives/1/settings", headers=user).status_code == 200


def test_only_admins_flip_the_recordings_switch(client, user, admin, auth):
    body = {"recordings_enabled": False}
    assert client.put("/api/v1/hives/1/settings", json=body, headers=auth).status_code == 401
    assert client.put("/api/v1/hives/1/settings", json=body, headers=user).status_code == 403
    assert client.put("/api/v1/hives/1/settings", json=body, headers=admin).status_code == 200


def test_health_stays_open(client):
    assert client.get("/api/v1/health").status_code == 200


def test_public_reading_shows_only_a_few_numbers(client, auth):
    empty = client.get("/api/v1/hives/1/public").json
    assert empty == {"sensors": {"online": False, "latest": None}}

    client.post("/api/v1/hives/1/readings", headers=auth, json={
        "temperature_c": 34.5, "humidity_pct": 60, "weight_kg": 41.2,
        "pressure_hpa": 1012, "secret_note": "not for the public",
    })
    public = client.get("/api/v1/hives/1/public").json["sensors"]
    assert public["online"] is True
    assert set(public["latest"]) == {"recorded_at", "temperature_c", "humidity_pct", "extra"}
    assert public["latest"]["temperature_c"] == 34.5
    assert public["latest"]["extra"] == {"pressure_hpa": 1012}


# ---------------------------------------------------------------------
# Website sign-in (cookie)
# ---------------------------------------------------------------------
def web_login(client, login="reader", password="demo-only-123", next_page=None):
    data = {"login": login, "password": password}
    if next_page is not None:
        data["next"] = next_page
    return client.post("/login", data=data)


def test_website_sign_in_opens_the_dashboard_and_data(client, user):
    res = client.get("/hives/1")
    assert res.status_code == 302 and "/login?next=/hives/1" in res.headers["Location"]
    assert client.get("/login").status_code == 200

    res = web_login(client, next_page="/hives/1")
    assert res.status_code == 302 and res.headers["Location"].endswith("/hives/1")

    page = client.get("/hives/1")
    assert page.status_code == 200 and b"Sign out" in page.data
    assert b"Only an admin can change this switch" in page.data
    # The same cookie lets the page's scripts read the data
    assert client.get("/api/v1/hives/1/status").status_code == 200
    assert client.get("/mobile").status_code == 200

    assert client.post("/logout").status_code == 302
    assert client.get("/hives/1").status_code == 302
    assert client.get("/api/v1/hives/1/status").status_code == 401


def test_website_sign_in_with_email_and_wrong_details(client, user):
    assert web_login(client, password="wrong-password").status_code == 401
    assert client.get("/api/v1/hives/1/status").status_code == 401
    assert web_login(client, login="Reader@Example.com").status_code == 302


def test_pending_and_blocked_users_cannot_use_the_website(app, client, user):
    with app.app_context():
        reader = User.query.filter_by(username="reader").one()
        reader.status = "pending"
        db.session.commit()
    res = web_login(client)
    assert res.status_code == 401 and b"waiting for admin approval" in res.data

    with app.app_context():
        User.query.filter_by(username="reader").one().status = "approved"
        db.session.commit()
    assert web_login(client).status_code == 302
    # Blocking someone ends their website session at once
    with app.app_context():
        User.query.filter_by(username="reader").one().status = "blocked"
        db.session.commit()
    assert client.get("/api/v1/hives/1/status").status_code == 401
    assert client.get("/hives/1").status_code == 302


def test_sign_in_never_sends_you_to_another_website(client, user):
    for bad in ("https://evil.example/", "//evil.example/", "/\\evil.example"):
        res = web_login(client, next_page=bad)
        assert res.status_code == 302
        assert res.headers["Location"].endswith("/dashboard"), bad
