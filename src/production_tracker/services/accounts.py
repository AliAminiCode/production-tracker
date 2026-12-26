"""Accounts: the admin, operator logins and the workstations of each operator."""

import sqlite3
from datetime import datetime

from production_tracker import db
from production_tracker.services.catalog import _check_workstation_ids
from production_tracker.services.common import (
    TIME_FORMAT,
    ValidationError,
    _clean_text,
    _normalize_name,
)
from production_tracker.services.passwords import hash_password
from production_tracker.services.shapes import OperatorLogin, Workstation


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


def set_operator_login(
    conn: sqlite3.Connection, operator_id: int, username: str, password: str
) -> None:
    """Give an operator a username and password, or replace the old ones."""
    login = _clean_text(username)
    if not login:
        raise ValidationError("نام کاربری الزامی است.")
    # list_operators holds only operators, so the admin cannot be changed here
    if type(operator_id) is not int or not any(
        op["user_id"] == operator_id for op in db.list_operators(conn)
    ):
        raise ValidationError("اپراتور انتخاب‌شده وجود ندارد.")
    if db.username_exists(conn, login, except_user_id=operator_id):
        raise ValidationError("این نام کاربری قبلاً ثبت شده است.")
    password_hash = hash_password(password)  # rejects an empty password
    # One transaction: a new password must never leave the old sessions open
    with conn:
        db.update_operator_login(conn, operator_id, login, password_hash)
        db.revoke_user_sessions(conn, operator_id, datetime.now().strftime(TIME_FORMAT))


def remove_operator_login(conn: sqlite3.Connection, operator_id: int) -> None:
    """Take an operator's login away; the operator and the history stay."""
    if type(operator_id) is not int or not any(
        op["user_id"] == operator_id for op in db.list_operators(conn)
    ):
        raise ValidationError("اپراتور انتخاب‌شده وجود ندارد.")
    # One transaction: a removed login must never leave open sessions
    with conn:
        db.clear_operator_login(conn, operator_id)
        db.revoke_user_sessions(conn, operator_id, datetime.now().strftime(TIME_FORMAT))


def list_operator_logins(conn: sqlite3.Connection) -> list[OperatorLogin]:
    """The username of every operator who has a login (for the admin)."""
    return [OperatorLogin(**row) for row in db.list_operator_logins(conn)]


def list_operator_workstations(
    conn: sqlite3.Connection, operator_id: int
) -> list[Workstation]:
    """The workstations an operator is allowed to work at, ordered by name."""
    if type(operator_id) is not int or not any(
        op["user_id"] == operator_id for op in db.list_operators(conn)
    ):
        raise ValidationError("اپراتور انتخاب‌شده وجود ندارد.")
    rows = db.list_user_workstations(conn, operator_id)
    return [Workstation(**row) for row in rows]


def set_operator_workstations(
    conn: sqlite3.Connection, operator_id: int, workstation_ids: list[int]
) -> None:
    """Replace the workstations an operator may work at; an empty list allows none."""
    if type(operator_id) is not int or not any(
        op["user_id"] == operator_id for op in db.list_operators(conn)
    ):
        raise ValidationError("اپراتور انتخاب‌شده وجود ندارد.")
    _check_workstation_ids(conn, workstation_ids)
    # One transaction: a failed insert must bring the old list back
    with conn:
        db.delete_user_workstations(conn, operator_id)
        for workstation_id in workstation_ids:
            db.insert_user_workstation(conn, operator_id, workstation_id)
