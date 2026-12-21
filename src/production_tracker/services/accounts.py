"""Login accounts: creating the users who can log in."""

import sqlite3

from production_tracker import db
from production_tracker.services.common import (
    ValidationError,
    _clean_text,
    _normalize_name,
)
from production_tracker.services.passwords import hash_password


def create_admin(
    conn: sqlite3.Connection,
    first_name: str,
    last_name: str,
    username: str,
    password: str,
) -> int:
    """Create the only admin and return its id."""
    first = _clean_text(first_name)
    last = _clean_text(last_name)
    login = _clean_text(username)
    if not first or not last or not login:
        raise ValidationError("نام، نام خانوادگی و نام کاربری الزامی است.")
    if db.has_admin(conn):
        raise ValidationError("مدیر سیستم قبلاً ساخته شده است.")
    if db.username_exists(conn, login):
        raise ValidationError("این نام کاربری قبلاً ثبت شده است.")
    key = (_normalize_name(first), _normalize_name(last))
    if any(
        (_normalize_name(u["first_name"]), _normalize_name(u["last_name"])) == key
        for u in db.list_user_names(conn)
    ):
        raise ValidationError("کاربری با این نام و نام خانوادگی قبلاً ثبت شده است.")
    password_hash = hash_password(password)  # rejects an empty password
    with conn:
        return db.insert_admin(conn, first, last, login, password_hash)
