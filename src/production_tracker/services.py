"""Business logic and transactions. All SQL lives in db.py."""

import sqlite3
from datetime import datetime

from production_tracker import db

TIME_FORMAT = "%Y-%m-%d %H:%M:%S"


class ValidationError(Exception):
    """A broken business rule; the message is Persian and safe to show to the user."""


def create_order(
    conn: sqlite3.Connection,
    part_id: int,
    quantity: int,
    ordered_at: str | None = None,
) -> int:
    """Create a production order with one order step per OPC step; return its id."""
    if type(quantity) is not int or quantity <= 0:
        raise ValidationError("تعداد سفارش باید یک عدد صحیح مثبت باشد.")
    if db.get_part(conn, part_id) is None:
        raise ValidationError("قطعه‌ی انتخاب‌شده وجود ندارد.")
    opc_steps = db.get_opc_steps(conn, part_id)
    if not opc_steps:
        raise ValidationError("برای این قطعه روند تولید (OPC) تعریف نشده است.")
    if ordered_at is None:
        ordered_at = datetime.now().strftime(TIME_FORMAT)

    # One transaction: the order and all its steps are saved together or not at all.
    # Only the root step starts as active; every other step waits for its parent.
    with conn:
        order_id = db.insert_order(conn, part_id, quantity, ordered_at)
        for step in opc_steps:
            is_root = step["parent_step_id"] is None
            status = db.STATUS_ACTIVE if is_root else db.STATUS_LOCKED
            db.insert_order_step(conn, order_id, step["step_id"], status)
    return order_id
