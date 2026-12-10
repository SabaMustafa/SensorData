import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app  # noqa: E402
from app.accounts.models import User  # noqa: E402
from app.accounts.routes import make_token  # noqa: E402
from app.extensions import db  # noqa: E402
from config import TestConfig  # noqa: E402

API_KEY = TestConfig.DEFAULT_HIVE_API_KEY


@pytest.fixture
def app():
    return create_app(TestConfig)


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def auth():
    """The Raspberry Pi's key."""
    return {"X-API-Key": API_KEY}


def _approved(app, username, role):
    """Create an approved account and return the mobile app's sign-in header."""
    with app.app_context():
        user = User(name=username.title(), username=username, role=role, status="approved",
                    email=f"{username}@example.com")
        user.set_password("demo-only-123")
        db.session.add(user)
        db.session.commit()
        return {"Authorization": f"Bearer {make_token(user)}"}


@pytest.fixture
def user(app):
    """Sign-in header of an ordinary approved user."""
    return _approved(app, "reader", "user")


@pytest.fixture
def admin(app):
    """Sign-in header of an admin."""
    return _approved(app, "boss", "admin")
