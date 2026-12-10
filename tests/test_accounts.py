"""Sign-up, sign-in and admin approval (moved from the Hive Watch app server)."""
import pytest
from sqlalchemy import inspect, text

from app.accounts.models import User, add_missing_columns
from app.extensions import db

NEW_USER = {
    "name": "Test Keeper",
    "username": "keeper",
    "email": "keeper@example.com",
    "password": "demo-only-123",
}


@pytest.fixture
def ctx(app):
    """Lets a test read and change the database directly."""
    with app.app_context():
        yield


def signup(client, **changes):
    return client.post("/api/v1/auth/signup", json={**NEW_USER, **changes})


def login(client, login="keeper", password=NEW_USER["password"]):
    return client.post("/api/v1/auth/login", json={"login": login, "password": password})


def set_status(status, username="keeper"):
    User.query.filter_by(username=username).one().status = status
    db.session.commit()


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def pass_for(client, email, role):
    """Create an approved account and return its sign-in header."""
    user = User(name=role, email=email, role=role, status="approved")
    user.set_password(NEW_USER["password"])
    db.session.add(user)
    db.session.commit()
    return bearer(login(client, login=email).json["token"])


def test_signup_saves_a_pending_user_with_hashed_password(client, ctx):
    assert signup(client).status_code == 201
    user = User.query.one()
    assert (user.role, user.status) == ("user", "pending")
    assert user.password_hash != NEW_USER["password"]


def test_signup_cannot_make_itself_admin(client, ctx):
    signup(client, role="admin", status="approved")
    user = User.query.one()
    assert (user.role, user.status) == ("user", "pending")


def test_bad_input_is_refused(client, ctx):
    assert signup(client, password="short").status_code == 400
    assert signup(client, email="not-an-email").status_code == 400
    assert signup(client, name="  ").status_code == 400
    assert client.post("/api/v1/auth/signup", data="junk").status_code == 400
    for bad in ["ab", "has space", "me@home", "-dash-first", "x" * 31, ""]:
        assert signup(client, username=bad).status_code == 400, bad
    assert User.query.count() == 0


def test_same_email_or_username_twice_is_refused(client, ctx):
    signup(client)
    assert signup(client, username="other", email="KEEPER@example.com").status_code == 409
    taken = signup(client, username="Keeper", email="new@example.com")
    assert taken.status_code == 409
    assert "username" in taken.json["error"]


def test_pending_and_blocked_users_cannot_sign_in(client, ctx):
    signup(client)
    assert login(client).status_code == 403
    set_status("blocked")
    assert login(client).status_code == 403


def test_sign_in_with_username_or_email_in_any_case(client, ctx):
    signup(client)
    set_status("approved")
    for typed in ["keeper", " KEEPER ", "keeper@example.com", "Keeper@Example.com"]:
        assert login(client, login=typed).status_code == 200, typed
    assert login(client, login="nobody").status_code == 401
    assert login(client, login="").status_code == 401
    assert login(client, password="wrong-password").status_code == 401
    # Older app versions sent the email in an "email" field.
    old_app = {"email": NEW_USER["email"], "password": NEW_USER["password"]}
    assert client.post("/api/v1/auth/login", json=old_app).status_code == 200


def test_pass_works_gets_renewed_and_ends_when_blocked(client, ctx):
    signup(client)
    set_status("approved")
    response = login(client)
    assert "password_hash" not in response.json["user"]

    me = client.get("/api/v1/auth/me", headers=bearer(response.json["token"]))
    assert me.status_code == 200
    assert me.json["user"]["username"] == "keeper"
    assert client.get("/api/v1/auth/me", headers=bearer(me.json["token"])).status_code == 200

    set_status("blocked")
    assert client.get("/api/v1/auth/me", headers=bearer(me.json["token"])).status_code == 401
    assert client.get("/api/v1/auth/me", headers=bearer("made-up")).status_code == 401
    assert client.get("/api/v1/auth/me").status_code == 401


def test_only_admins_reach_the_admin_pages(client, ctx):
    ordinary = pass_for(client, "user@example.com", "user")
    for method, path in [
        ("get", "/api/v1/admin/users"),
        ("post", "/api/v1/admin/users/1/status"),
        ("delete", "/api/v1/admin/users/1"),
    ]:
        send = getattr(client, method)
        assert send(path).status_code == 401
        assert send(path, headers=ordinary).status_code == 403
    assert User.query.count() == 1


def test_admin_approves_blocks_and_deletes(client, ctx):
    admin = pass_for(client, "boss@example.com", "admin")
    signup(client)
    listed = client.get("/api/v1/admin/users", headers=admin).json["users"]
    assert [u["status"] for u in listed] == ["approved", "pending"]
    assert all("password_hash" not in u for u in listed)

    path = f"/api/v1/admin/users/{listed[1]['id']}"
    for status, login_code in [("approved", 200), ("blocked", 403)]:
        response = client.post(f"{path}/status", json={"status": status}, headers=admin)
        assert response.status_code == 200
        assert login(client).status_code == login_code

    bad = client.post(f"{path}/status", json={"status": "admin"}, headers=admin)
    assert bad.status_code == 400
    assert client.delete(path, headers=admin).status_code == 200
    assert client.delete(path, headers=admin).status_code == 404


def test_admin_accounts_cannot_be_blocked_or_deleted(client, ctx):
    admin = pass_for(client, "boss@example.com", "admin")
    path = f"/api/v1/admin/users/{User.query.one().id}"
    blocked = client.post(f"{path}/status", json={"status": "blocked"}, headers=admin)
    assert blocked.status_code == 400
    assert client.delete(path, headers=admin).status_code == 400
    assert User.query.one().status == "approved"


def test_older_users_table_gets_the_username_column(ctx):
    User.__table__.drop(db.engine)
    with db.engine.begin() as connection:
        connection.execute(text(
            "CREATE TABLE users (id INTEGER PRIMARY KEY, name VARCHAR(80), "
            "email VARCHAR(254), password_hash VARCHAR(255), role VARCHAR(10), "
            "status VARCHAR(10), created_at DATETIME)"
        ))
    add_missing_columns()
    add_missing_columns()  # running it twice is harmless
    columns = {c["name"] for c in inspect(db.engine).get_columns("users")}
    assert "username" in columns
