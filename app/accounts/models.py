"""The users table and the rules for new accounts.

The table matches the one made by the earlier Hive Watch app server, so
an existing PostgreSQL database (with its admin account) can be used as is.
"""
import re
from datetime import datetime, timezone

from sqlalchemy import inspect, text
from werkzeug.security import check_password_hash, generate_password_hash

from ..extensions import db

MIN_PASSWORD_LENGTH = 8

# 3 to 30 characters: small letters, digits, dot, dash, underscore.
# It must start with a letter or digit. It can never contain "@",
# so the server can tell a username from an email at sign-in.
USERNAME_PATTERN = re.compile(r"[a-z0-9][a-z0-9._-]{2,29}")
USERNAME_RULE = "Username: 3-30 small letters, digits, . _ or -"


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), nullable=False)
    # Empty only for accounts made before usernames existed.
    username = db.Column(db.String(30), unique=True, nullable=True)
    email = db.Column(db.String(254), unique=True, nullable=False)
    # Only the scrambled (hashed) password is stored.
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(10), nullable=False, default="user")  # user / admin
    status = db.Column(db.String(10), nullable=False, default="pending")  # pending / approved / blocked
    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    @property
    def is_admin(self):
        return self.role == "admin"

    def to_dict(self):
        """What the app and website may see. Never includes the password."""
        return {
            "id": self.id,
            "name": self.name,
            "username": self.username,
            "email": self.email,
            "role": self.role,
            "status": self.status,
        }


def find_user(login):
    """Find an account by username or email (whichever was typed)."""
    login = login.strip().lower()
    if not login:
        return None
    column = User.email if "@" in login else User.username
    return User.query.filter(column == login).first()


def is_valid_username(username):
    return USERNAME_PATTERN.fullmatch(username) is not None


def find_problem(name, username, email, password):
    """Return what is wrong with a new account, or None if it is fine."""
    if not name or len(name) > 80:
        return "Enter your name"
    if not is_valid_username(username):
        return USERNAME_RULE
    if "@" not in email or len(email) > 254:
        return "Enter a valid email address"
    if len(password) < MIN_PASSWORD_LENGTH:
        return f"Password needs at least {MIN_PASSWORD_LENGTH} characters"
    return None


def add_missing_columns():
    """Bring an older users table up to date.

    db.create_all() makes missing tables but never changes a table that
    already exists, so new columns are added here, once.
    """
    columns = {c["name"] for c in inspect(db.engine).get_columns("users")}
    if "username" not in columns:
        with db.engine.begin() as connection:
            connection.execute(text("ALTER TABLE users ADD COLUMN username VARCHAR(30)"))
            connection.execute(
                text("CREATE UNIQUE INDEX ix_users_username ON users (username)")
            )
        print("Database updated: added usernames.", flush=True)
