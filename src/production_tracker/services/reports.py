"""Reports: completed orders with their trace, multi-ordered parts, in-progress steps."""

import sqlite3

from production_tracker import db
from production_tracker.services.common import ValidationError
from production_tracker.services.shapes import (
    CompletedOrder,
    InProgressStep,
    MultiOrderedPart,
    TraceStep,
)


def get_multi_ordered_parts(conn: sqlite3.Connection) -> list[MultiOrderedPart]:
    """Report F4: parts that have been ordered more than once."""
    return [MultiOrderedPart(**row) for row in db.list_multi_ordered_parts(conn)]


def get_completed_orders(conn: sqlite3.Connection) -> list[CompletedOrder]:
    """Report F3: completed orders with the delivered quantity."""
    return [CompletedOrder(**row) for row in db.list_completed_orders(conn)]


def get_order_trace(conn: sqlite3.Connection, order_id: int) -> list[TraceStep]:
    """Report F3 detail: the steps of one order with scrap, or a Persian error."""
    rows = db.list_order_trace(conn, order_id)
    if not rows:
        raise ValidationError("سفارش انتخاب‌شده وجود ندارد.")
    return [TraceStep(**row) for row in rows]


def get_in_progress_steps(conn: sqlite3.Connection) -> list[InProgressStep]:
    """In-progress tab of the reports page: the active steps of open orders."""
    return [InProgressStep(**row) for row in db.list_in_progress_steps(conn)]
