"""Login: check a username and a password, then start a session."""

import sqlite3

from production_tracker import db
from production_tracker.services.common import (
    PermissionDeniedError,
    ValidationError,
    _clean_text,
)
from production_tracker.services.passwords import hash_password, verify_password
from production_tracker.services.sessions import create_session
from production_tracker.services.shapes import AuthUser, LoginResult

# One message for every failure, so it does not tell which username exists
LOGIN_FAILED = "نام کاربری یا رمز عبور درست نیست."
# Checked when the user is unknown, so that case takes as long as a wrong password
_DUMMY_HASH = hash_password("no-user-has-this-hash")


def authenticate(conn: sqlite3.Connection, username: str, password: str) -> AuthUser:
    """Return the user for a correct username and password; otherwise raise."""
    row = db.get_user_for_login(conn, _clean_text(username))
    stored = row["password_hash"] if row else None
    # scrypt always runs, so response time does not reveal whether the user exists
    matches = verify_password(password, stored or _DUMMY_HASH)
    # A user without a hash is an operator who cannot log in
    if row is None or stored is None or not matches:
        raise ValidationError(LOGIN_FAILED)
    return AuthUser(
        user_id=row["user_id"],
        first_name=row["first_name"],
        last_name=row["last_name"],
        role=row["role"],
    )


def login(conn: sqlite3.Connection, username: str, password: str) -> LoginResult:
    """Check the credentials and return a new session token with its user."""
    user = authenticate(conn, username, password)
    token = create_session(conn, user["user_id"])
    return LoginResult(token=token, user=user)


def require_admin(user: AuthUser) -> None:
    """Raise unless the logged-in user is the admin."""
    if user["role"] != "admin":
        raise PermissionDeniedError("شما به این بخش دسترسی ندارید.")
