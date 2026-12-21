"""Tests of services.create_order (F1).

Covers one order step per plan step, only the root starting active, the quantity
rules and the rollback on failure.
"""

from datetime import datetime

import pytest

from production_tracker import db, services
from production_tracker.services.common import _fa_number

ORDERED_AT = "2026-11-07 08:00:00"


def _part_id(conn, code):
    return next(p["part_id"] for p in db.list_parts(conn) if p["code"] == code)


def _count(conn, table):
    return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


def _order_steps_with_parent(conn, order_id):
    return conn.execute(
        "SELECT s.status, o.parent_step_id FROM order_steps s "
        "JOIN opc_steps o ON o.step_id = s.step_id WHERE s.order_id = ?",
        (order_id,),
    ).fetchall()


def test_create_order_creates_one_step_per_opc_step(seeded):
    part_id = _part_id(seeded, "P-001")

    order_id = services.create_order(seeded, part_id, 5, ORDERED_AT)

    order = seeded.execute(
        "SELECT * FROM production_orders WHERE order_id = ?", (order_id,)
    ).fetchone()
    assert order["quantity"] == 5
    assert order["ordered_at"] == ORDERED_AT
    assert order["completed_at"] is None
    assert len(_order_steps_with_parent(seeded, order_id)) == 4


def test_order_time_defaults_to_now(seeded):
    before = datetime.now().replace(microsecond=0)

    order_id = services.create_order(seeded, _part_id(seeded, "P-001"), 5)

    after = datetime.now()
    row = seeded.execute(
        "SELECT ordered_at FROM production_orders WHERE order_id = ?", (order_id,)
    ).fetchone()
    ordered_at = datetime.strptime(row["ordered_at"], services.TIME_FORMAT)
    assert before <= ordered_at <= after


@pytest.mark.parametrize("code", ["P-001", "P-002"])
def test_only_root_step_starts_active(seeded, code):
    order_id = services.create_order(seeded, _part_id(seeded, code), 3, ORDERED_AT)

    rows = _order_steps_with_parent(seeded, order_id)

    assert [r["status"] for r in rows].count(db.STATUS_ACTIVE) == 1
    for row in rows:
        is_root = row["parent_step_id"] is None
        assert (row["status"] == db.STATUS_ACTIVE) == is_root


def test_part_without_opc_cannot_be_ordered(seeded):
    bare_part = db.insert_part(seeded, "P-999", "بدون روند", "none.pdf")

    with pytest.raises(services.ValidationError, match="روند تولید"):
        services.create_order(seeded, bare_part, 1, ORDERED_AT)

    assert _count(seeded, "production_orders") == 0


@pytest.mark.parametrize("quantity", [0, -3])
def test_non_positive_quantity_is_rejected(seeded, quantity):
    with pytest.raises(services.ValidationError, match="عدد صحیح مثبت"):
        services.create_order(seeded, _part_id(seeded, "P-001"), quantity, ORDERED_AT)

    assert _count(seeded, "production_orders") == 0


# bool is a subclass of int, so True would pass a plain isinstance check; the service
# compares the exact type, and this test keeps it that way.
@pytest.mark.parametrize("quantity", [True, 2.5, "5", None])
def test_non_integer_quantity_is_rejected(seeded, quantity):
    with pytest.raises(services.ValidationError, match="عدد صحیح مثبت"):
        services.create_order(seeded, _part_id(seeded, "P-001"), quantity, ORDERED_AT)

    assert _count(seeded, "production_orders") == 0


def test_quantity_of_one_is_accepted(seeded):
    services.create_order(seeded, _part_id(seeded, "P-001"), 1, ORDERED_AT)

    assert _count(seeded, "production_orders") == 1


def test_quantity_above_the_limit_is_rejected(seeded):
    part_id = _part_id(seeded, "P-001")
    limit_text = _fa_number(services.MAX_ORDER_QUANTITY)

    # The message names the limit, so the user knows what to type instead
    with pytest.raises(services.ValidationError, match=limit_text):
        services.create_order(
            seeded, part_id, services.MAX_ORDER_QUANTITY + 1, ORDERED_AT
        )

    assert _count(seeded, "production_orders") == 0


def test_quantity_exactly_at_the_limit_is_accepted(seeded):
    part_id = _part_id(seeded, "P-001")

    services.create_order(seeded, part_id, services.MAX_ORDER_QUANTITY, ORDERED_AT)

    assert _count(seeded, "production_orders") == 1


def test_unknown_part_is_rejected(seeded):
    with pytest.raises(services.ValidationError, match="وجود ندارد"):
        services.create_order(seeded, 999, 1, ORDERED_AT)


def test_failure_midway_leaves_no_partial_order(seeded, monkeypatch):
    real_insert = db.insert_order_step
    calls = []

    # Replace the insert function with one that fails on the second call.
    def failing_insert(conn, order_id, step_id, status):
        calls.append(step_id)

        if len(calls) == 2:
            raise RuntimeError("simulated failure")

        # Use the original function for all other calls.
        return real_insert(conn, order_id, step_id, status)

    # Temporarily replace the database function during this test.
    monkeypatch.setattr(db, "insert_order_step", failing_insert)

    # The simulated error should propagate from create_order.
    with pytest.raises(RuntimeError):
        services.create_order(seeded, _part_id(seeded, "P-001"), 5, ORDERED_AT)

    # The transaction must roll back all inserted records.
    assert _count(seeded, "production_orders") == 0
    assert _count(seeded, "order_steps") == 0


@pytest.mark.parametrize("ordered_at", ["abc", "", "2026-11-07", 5])
def test_invalid_order_time_is_rejected(seeded, ordered_at):
    with pytest.raises(services.ValidationError, match="زمان ثبت سفارش"):
        services.create_order(seeded, _part_id(seeded, "P-001"), 1, ordered_at)

    assert _count(seeded, "production_orders") == 0


def test_order_time_is_stored_zero_padded(seeded):
    services.create_order(seeded, _part_id(seeded, "P-001"), 1, "2026-11-7 8:00:00")

    row = seeded.execute("SELECT ordered_at FROM production_orders").fetchone()
    assert row["ordered_at"] == ORDERED_AT
