"""Login sessions: a random token whose hash is stored with an expiry time."""

import hashlib
import secrets
import sqlite3
from datetime import datetime, timedelta

from production_tracker import db
from production_tracker.services.common import TIME_FORMAT, ValidationError
from production_tracker.services.shapes import AuthUser

# A session lives this long after the login
SESSION_HOURS = 12
SESSION_INVALID = "نشست معتبر نیست یا منقضی شده است؛ دوباره وارد شوید."


def _hash_token(token: str) -> str:
    """The value stored in the database; the token itself is never stored."""
    # SHA-256 is enough here: the token is 256 random bits, so it cannot be guessed
    # and a slow hash like scrypt would only slow down every request.
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_session(
    conn: sqlite3.Connection, user_id: int, now: datetime | None = None
) -> str:
    """Start a session for a user and return its token (shown to the client once)."""
    if type(user_id) is not int:
        raise ValidationError("کاربر انتخاب‌شده وجود ندارد.")
    now = now or datetime.now()
    token = secrets.token_urlsafe(32)
    expires_at = now + timedelta(hours=SESSION_HOURS)
    with conn:
        db.insert_session(
            conn,
            user_id,
            _hash_token(token),
            now.strftime(TIME_FORMAT),
            expires_at.strftime(TIME_FORMAT),
        )
    return token


def get_session_user(
    conn: sqlite3.Connection, token: str, now: datetime | None = None
) -> AuthUser:
    """Return the user of a valid token; unknown, revoked or expired tokens raise."""
    if type(token) is not str or not token:
        raise ValidationError(SESSION_INVALID)
    row = db.get_session_user(conn, _hash_token(token))
    now = now or datetime.now()
    # A session is valid only while the clock is before its expiry time
    if row is None or now >= datetime.strptime(row["expires_at"], TIME_FORMAT):
        raise ValidationError(SESSION_INVALID)
    return AuthUser(
        user_id=row["user_id"],
        first_name=row["first_name"],
        last_name=row["last_name"],
        role=row["role"],
    )


def logout(conn: sqlite3.Connection, token: str, now: datetime | None = None) -> None:
    """End a session at once. An unknown or already ended token is not an error."""
    if type(token) is not str or not token:
        raise ValidationError(SESSION_INVALID)
    now = now or datetime.now()
    # Logging out twice is harmless: the first revoked_at is kept (0 rows change)
    with conn:
        db.revoke_session(conn, _hash_token(token), now.strftime(TIME_FORMAT))
