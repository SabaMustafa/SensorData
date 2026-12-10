"""
Account API, mounted at /api/v1 next to the hive API.

  POST   /auth/signup                  ask for an account (an admin approves it)
  POST   /auth/login                   sign in with username or email -> token
  GET    /auth/me                      who am I (also gives a fresh token)
  GET    /admin/users                  admin: list all accounts
  POST   /admin/users/<id>/status      admin: approve or block
  DELETE /admin/users/<id>             admin: delete

Two ways to be signed in, both checked on every request:
  - the mobile app sends its token (a signed pass) as
        Authorization: Bearer <token>
  - the website keeps the user's id in its signed session cookie
    (set by the sign-in page in pages.py).
"""
from functools import wraps

from flask import Blueprint, current_app, g, jsonify, redirect, request, session, url_for
from itsdangerous import BadSignature, URLSafeTimedSerializer
from sqlalchemy.exc import IntegrityError

from ..extensions import db
from .models import User, find_problem, find_user

accounts_bp = Blueprint("accounts", __name__)

# The app stays signed in with this pass. Each time the app opens it gets a
# fresh one, so you are only asked to sign in again after 30 days unused.
TOKEN_LIFETIME_SECONDS = 30 * 24 * 60 * 60


def _tokens():
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt="login")


def make_token(user):
    return _tokens().dumps(user.id)


def signed_in_user():
    """The approved user who sent this request (app token or website
    cookie), or None. Checked against the database every time, so a
    blocked or deleted account loses access at once."""
    header = request.headers.get("Authorization", "")
    if header.startswith("Bearer "):
        try:
            user_id = _tokens().loads(
                header.removeprefix("Bearer "), max_age=TOKEN_LIFETIME_SECONDS
            )
        except BadSignature:
            return None
    else:
        user_id = session.get("user_id")
    if not isinstance(user_id, int):
        return None
    user = db.session.get(User, user_id)
    return user if user and user.status == "approved" else None


def _error(message, code):
    return jsonify(error=message), code


def login_required(view):
    """Put @login_required above a route that needs a signed-in user."""

    @wraps(view)
    def check_first(*args, **kwargs):
        g.user = signed_in_user()
        if g.user is None:
            return _error("Please sign in again", 401)
        return view(*args, **kwargs)

    return check_first


def admin_required(view):
    """Put @admin_required above a route that only admins may use."""

    @wraps(view)
    def check_first(*args, **kwargs):
        g.user = signed_in_user()
        if g.user is None:
            return _error("Please sign in again", 401)
        if not g.user.is_admin:
            return _error("Admins only", 403)
        return view(*args, **kwargs)

    return check_first


def page_login_required(view):
    """For website pages: sends visitors who are not signed in to the
    sign-in page, and back here afterwards."""

    @wraps(view)
    def check_first(*args, **kwargs):
        g.user = signed_in_user()
        if g.user is None:
            return redirect(url_for("pages.login", next=request.full_path.rstrip("?")))
        return view(*args, **kwargs)

    return check_first


def _field(name):
    data = request.get_json(silent=True)
    value = data.get(name) if isinstance(data, dict) else None
    return value if isinstance(value, str) else ""


# ---------------------------------------------------------------------
# Sign-up and sign-in
# ---------------------------------------------------------------------
@accounts_bp.post("/auth/signup")
def signup():
    name = _field("name").strip()
    username = _field("username").strip().lower()
    email = _field("email").strip().lower()
    password = _field("password")

    problem = find_problem(name, username, email, password)
    if problem:
        return _error(problem, 400)
    if User.query.filter_by(username=username).first():
        return _error("That username is already taken", 409)
    if User.query.filter_by(email=email).first():
        return _error("An account with this email already exists", 409)

    # Role and status are never taken from the request.
    user = User(name=name, username=username, email=email, role="user", status="pending")
    user.set_password(password)
    db.session.add(user)
    try:
        db.session.commit()
    except IntegrityError:  # two people signing up at the same moment
        db.session.rollback()
        return _error("That username or email is already used", 409)

    return jsonify(message="Account created. An admin needs to approve it."), 201


@accounts_bp.post("/auth/login")
def login():
    # "login" holds a username or an email. Older apps sent "email".
    user = find_user(_field("login") or _field("email"))

    # Same message for both cases, so strangers learn nothing.
    if user is None or not user.check_password(_field("password")):
        return _error("Wrong username or password", 401)
    if user.status == "pending":
        return _error("Your account is waiting for admin approval", 403)
    if user.status != "approved":
        return _error("Your account has been blocked", 403)

    return jsonify(token=make_token(user), user=user.to_dict())


@accounts_bp.get("/auth/me")
@login_required
def me():
    # A fresh pass, so regular users never have to sign in again.
    return jsonify(token=make_token(g.user), user=g.user.to_dict())


# ---------------------------------------------------------------------
# Admin: manage other people's accounts
# ---------------------------------------------------------------------
@accounts_bp.get("/admin/users")
@admin_required
def list_users():
    users = User.query.order_by(User.id).all()
    return jsonify(users=[user.to_dict() for user in users])


@accounts_bp.post("/admin/users/<int:user_id>/status")
@admin_required
def change_status(user_id):
    status = _field("status")
    if status not in ("approved", "blocked"):
        return _error("Status must be approved or blocked", 400)
    user = db.session.get(User, user_id)
    if user is None:
        return _error("That account no longer exists", 404)
    if user.is_admin:
        return _error("Admin accounts cannot be changed here", 400)
    user.status = status
    db.session.commit()
    return jsonify(user=user.to_dict())


@accounts_bp.delete("/admin/users/<int:user_id>")
@admin_required
def delete_user(user_id):
    user = db.session.get(User, user_id)
    if user is None:
        return _error("That account no longer exists", 404)
    if user.is_admin:
        return _error("Admin accounts cannot be changed here", 400)
    db.session.delete(user)
    db.session.commit()
    return jsonify(message="Account deleted")
