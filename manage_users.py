"""Account jobs from the terminal. Run in the project folder:

python manage_users.py create-admin
python manage_users.py list
python manage_users.py approve someone@example.com
python manage_users.py block someone@example.com
python manage_users.py username someone@example.com new-username

It uses the same database as the server (DATABASE_URL in .env).
"""
import getpass
import sys

from app import create_app
from app.accounts.models import USERNAME_RULE, User, find_problem, is_valid_username
from app.extensions import db
from config import Config


class ManageConfig(Config):
    # Account jobs need no camera and no YOLO model, so start faster without them.
    CAMERA_ENABLED = False
    DETECTION_ENABLED = False


def create_admin():
    print("Create an admin account for the website and the app.")
    while True:
        name = input("Your name: ").strip()
        username = input("Username for signing in: ").strip().lower()
        email = input("Your email: ").strip().lower()
        password = getpass.getpass("New password (8 or more characters, hidden): ")
        again = getpass.getpass("Type it again: ")

        problem = find_problem(name, username, email, password)
        if not problem and password != again:
            problem = "The two passwords are different"
        if not problem and User.query.filter_by(username=username).first():
            problem = "That username is already used"
        if not problem and User.query.filter_by(email=email).first():
            problem = "That email is already used"
        if not problem:
            break
        print(f"{problem}. Try again.\n")

    admin = User(name=name, username=username, email=email, role="admin", status="approved")
    admin.set_password(password)
    db.session.add(admin)
    db.session.commit()
    print(f"Admin account created. Sign in as {username}.")


def main(args):
    if args == ["create-admin"]:
        create_admin()
        return

    if args == ["list"]:
        for user in User.query.order_by(User.id):
            username = user.username or "(no username)"
            print(f"{username:20} {user.email:35} {user.role:6} {user.status}")
        return

    if len(args) not in (2, 3) or args[0] not in ("approve", "block", "username"):
        print(__doc__)
        return

    user = User.query.filter_by(email=args[1].strip().lower()).first()
    if user is None:
        print("No account with that email.")
        return

    if args[0] == "username":
        if len(args) != 3:
            print(__doc__)
            return
        username = args[2].strip().lower()
        other = User.query.filter_by(username=username).first()
        if not is_valid_username(username):
            print(USERNAME_RULE)
        elif other and other.id != user.id:
            print("That username is already taken.")
        else:
            user.username = username
            db.session.commit()
            print(f"{user.email} can now sign in as {username}.")
        return

    if user.is_admin and args[0] == "block":
        print("Admins cannot be blocked here.")
        return
    user.status = "approved" if args[0] == "approve" else "blocked"
    db.session.commit()
    print(f"{user.email} is now {user.status}.")


if __name__ == "__main__":
    with create_app(ManageConfig).app_context():
        main(sys.argv[1:])
