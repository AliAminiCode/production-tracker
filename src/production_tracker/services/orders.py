"""Orders: creating an order, finishing a step and the jobs waiting at a station."""

import sqlite3
from datetime import datetime

from production_tracker import db
from production_tracker.services.common import (
    TIME_FORMAT,
    ValidationError,
    _fa_number,
)
from production_tracker.services.shapes import ActiveStep

# Sanity limit for one order: catches typos like an extra zero before anything is saved
MAX_ORDER_QUANTITY = 10_000


def create_order(
    conn: sqlite3.Connection,
    part_id: int,
    quantity: int,
    ordered_at: str | None = None,
) -> int:
    """Create a production order with one order step per OPC step; return its id."""
    if type(quantity) is not int or quantity <= 0:
        raise ValidationError("تعداد سفارش باید یک عدد صحیح مثبت باشد.")
    if quantity > MAX_ORDER_QUANTITY:
        raise ValidationError(
            f"تعداد سفارش نمی‌تواند بیشتر از {_fa_number(MAX_ORDER_QUANTITY)} عدد باشد."
        )
    if db.get_part(conn, part_id) is None:
        raise ValidationError("قطعه‌ی انتخاب‌شده وجود ندارد.")
    opc_steps = db.get_opc_steps(conn, part_id)
    if not opc_steps:
        raise ValidationError("برای این قطعه روند تولید (OPC) تعریف نشده است.")
    if ordered_at is None:
        ordered_at = datetime.now().strftime(TIME_FORMAT)
    else:
        # Stored zero-padded, because times are also compared as text in SQL
        ordered_at = _parse_time(ordered_at, "زمان ثبت سفارش").strftime(TIME_FORMAT)

    # One transaction: the order and all its steps are saved together or not at all.
    # Only the root step starts as active; every other step waits for its parent.
    with conn:
        order_id = db.insert_order(conn, part_id, quantity, ordered_at)
        for step in opc_steps:
            is_root = step["parent_step_id"] is None
            status = db.STATUS_ACTIVE if is_root else db.STATUS_LOCKED
            db.insert_order_step(conn, order_id, step["step_id"], status)
    return order_id


def _parse_time(value: str, label: str) -> datetime:
    """Parse a 'YYYY-MM-DD HH:MM:SS' string or raise a Persian ValidationError."""
    try:
        return datetime.strptime(value, TIME_FORMAT)
    except (TypeError, ValueError):
        raise ValidationError(f"{label} معتبر نیست.") from None


def complete_step(
    conn: sqlite3.Connection,
    order_step_id: int,
    input_qty: int,
    output_qty: int,
    started_at: str,
    finished_at: str,
    operator_id: int | None,
) -> None:
    """Record an active step as done, unlock its children and close the order if finished."""
    step = db.get_order_step(conn, order_step_id)
    if step is None:
        raise ValidationError("کار انتخاب‌شده وجود ندارد.")
    # Checked first: the expected input below only makes sense for an active step.
    if step["status"] != db.STATUS_ACTIVE:
        raise ValidationError("این کار فعال نیست یا قبلاً ثبت شده است.")
    if type(input_qty) is not int or input_qty <= 0:
        raise ValidationError("تعداد ورودی باید یک عدد صحیح مثبت باشد.")
    # Input is the parent's output; the root step has no parent and takes the order quantity.
    parent_output = step["parent_output_qty"]
    expected_input = step["order_quantity"] if parent_output is None else parent_output
    if input_qty != expected_input:
        source = "تعداد سفارش" if parent_output is None else "خروجی مرحله‌ی قبلی"
        raise ValidationError(
            f"تعداد ورودی باید برابر {source} ({_fa_number(expected_input)}) باشد."
        )
    if type(output_qty) is not int:
        raise ValidationError("تعداد خروجی باید یک عدد صحیح باشد.")
    if output_qty < 0 or output_qty > input_qty:
        raise ValidationError("تعداد خروجی باید بین صفر و تعداد ورودی باشد.")
    if operator_id is None:
        raise ValidationError("انتخاب اپراتور الزامی است.")
    if type(operator_id) is not int or not any(
        op["user_id"] == operator_id for op in db.list_operators(conn)
    ):
        raise ValidationError("اپراتور انتخاب‌شده وجود ندارد.")
    start = _parse_time(started_at, "زمان شروع")
    finish = _parse_time(finished_at, "زمان پایان")
    if finish < start:
        raise ValidationError("زمان پایان نمی‌تواند قبل از زمان شروع باشد.")
    if finish < datetime.strptime(step["ordered_at"], TIME_FORMAT):
        raise ValidationError("زمان پایان نمی‌تواند قبل از زمان ثبت سفارش باشد.")
    parent_finished_at = step["parent_finished_at"]
    if parent_finished_at is not None and start < datetime.strptime(
        parent_finished_at, TIME_FORMAT
    ):
        raise ValidationError("زمان شروع نمی‌تواند قبل از زمان پایان مرحله‌ی قبلی باشد.")

    # The "active" check is also inside the UPDATE, so a double click changes 0 rows and
    # is rejected. Marking the step done, unlocking its children and filling the order's
    # completed_at (only when no step is left unfinished) share one transaction.
    with conn:
        changed = db.update_order_step_done(
            conn,
            order_step_id,
            input_qty,
            output_qty,
            start.strftime(TIME_FORMAT),
            finish.strftime(TIME_FORMAT),
            operator_id,
        )
        if changed == 0:
            raise ValidationError("این کار فعال نیست یا قبلاً ثبت شده است.")
        db.activate_child_steps(conn, step["order_id"], step["step_id"])
        db.update_order_completed_at(conn, step["order_id"])


def list_active_steps(
    conn: sqlite3.Connection, workstation_id: int
) -> list[ActiveStep]:
    """Active jobs waiting at one workstation."""
    return [ActiveStep(**row) for row in db.list_active_steps(conn, workstation_id)]
