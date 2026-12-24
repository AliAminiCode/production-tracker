"""Login and access: check a password, start a session, check what a user may do."""

import sqlite3

from production_tracker import db
from production_tracker.services.common import (
    PermissionDeniedError,
    ValidationError,
    _clean_text,
)
from production_tracker.services.passwords import hash_password, verify_password
from production_tracker.services.sessions import create_session
from production_tracker.services.shapes import AuthUser, LoginResult, Workstation

# One message for every failure, so it does not tell which username exists
LOGIN_FAILED = "نام کاربری یا رمز عبور درست نیست."
# Checked when the user is unknown, so that case takes as long as a wrong password
_DUMMY_HASH = hash_password("no-user-has-this-hash")
# For a wrong role and for a station that is not allowed
NO_ACCESS = "شما به این بخش دسترسی ندارید."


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
        raise PermissionDeniedError(NO_ACCESS)


def list_allowed_workstations(
    conn: sqlite3.Connection, user: AuthUser
) -> list[Workstation]:
    """The workstation list of a user: an operator gets only the allowed ones."""
    if user["role"] == "operator":
        rows = db.list_user_workstations(conn, user["user_id"])
    else:
        rows = db.list_workstations(conn)
    return [Workstation(**row) for row in rows]


def require_station_access(
    conn: sqlite3.Connection, user: AuthUser, workstation_id: int
) -> None:
    """Let the admin use every station and an operator only the allowed ones."""
    if user["role"] == "admin":
        return
    if user["role"] != "operator" or not db.has_user_workstation(
        conn, user["user_id"], workstation_id
    ):
        raise PermissionDeniedError(NO_ACCESS)


def require_step_access(
    conn: sqlite3.Connection, user: AuthUser, order_step_id: int
) -> None:
    """The station rule for one job: its station decides who may use it."""
    workstation_id = db.get_order_step_workstation_id(conn, order_step_id)
    if workstation_id is None:
        raise ValidationError("کار انتخاب‌شده وجود ندارد.")
    require_station_access(conn, user, workstation_id)


def require_own_name(user: AuthUser, operator_id: int | None) -> None:
    """An operator records only in their own name; the admin may name any operator."""
    # A missing operator is left to complete_step, which has its own message
    if user["role"] != "admin" and operator_id not in (None, user["user_id"]):
        raise PermissionDeniedError("فقط می‌توانید به نام خودتان ثبت کنید.")
