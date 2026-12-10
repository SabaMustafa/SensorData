"""
Website sign-in and sign-out (same accounts as the mobile app).

  GET  /login    the sign-in form
  POST /login    check username/email and password, then remember the user
                 in the session cookie
  POST /logout   forget the user
"""
from flask import Blueprint, current_app, redirect, render_template, request, session, url_for

from .models import find_user
from .routes import signed_in_user

pages_bp = Blueprint("pages", __name__)


def _safe_next(target):
    """Only go back to a page on this website after signing in, never to
    another site (a link like /login?next=https://evil.example)."""
    if target and target.startswith("/") and not target.startswith("//") and "\\" not in target:
        return target
    return url_for("dashboard.dashboard")


@pages_bp.route("/login", methods=["GET", "POST"])
def login():
    next_page = _safe_next(request.values.get("next"))
    if request.method == "GET" and signed_in_user() is not None:
        return redirect(next_page)

    error = None
    typed = ""
    if request.method == "POST":
        typed = request.form.get("login", "").strip()
        user = find_user(typed)
        if user is None or not user.check_password(request.form.get("password", "")):
            error = "Wrong username or password"
        elif user.status == "pending":
            error = "Your account is waiting for admin approval"
        elif user.status != "approved":
            error = "Your account has been blocked"
        else:
            session.clear()  # start a fresh session for this user
            session["user_id"] = user.id
            session.permanent = True  # stay signed in (30 days)
            return redirect(next_page)

    return render_template(
        "login.html",
        title=current_app.config["DASHBOARD_TITLE"],
        error=error,
        typed=typed,
        next_page=next_page,
    ), (401 if error else 200)


@pages_bp.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("dashboard.home"))
