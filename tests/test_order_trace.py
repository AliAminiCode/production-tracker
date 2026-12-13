"""Tests of services.get_order_trace (report F3 detail)."""

import pytest

from production_tracker import db, services

ORDERED_AT = "2026-11-07 08:00:00"


def _times(step_no):
    """Step N runs from (8 + N):00 to (9 + N):00, so it starts when its parent ends."""
    return f"2026-11-07 {8 + step_no:02d}:00:00", f"2026-11-07 {9 + step_no:02d}:00:00"


def _part_id(conn, code):
    return next(p["part_id"] for p in db.list_parts(conn) if p["code"] == code)


def _new_order(conn, code, quantity=50):
    return services.create_order(conn, _part_id(conn, code), quantity, ORDERED_AT)


def _order_step_id(conn, order_id, step_no):
    return conn.execute(
        """
        SELECT order_steps.order_step_id FROM order_steps
        JOIN opc_steps ON opc_steps.step_id = order_steps.step_id
        WHERE order_steps.order_id = ? AND opc_steps.step_no = ?
        """,
        (order_id, step_no),
    ).fetchone()[0]


def _complete(conn, order_id, step_no, input_qty, output_qty):
    step_id = _order_step_id(conn, order_id, step_no)
    started_at, finished_at = _times(step_no)
    services.complete_step(
        conn, step_id, input_qty, output_qty, started_at, finished_at, 1
    )


def test_chain_trace_lists_steps_in_order_with_scrap(seeded):
    order_id = _new_order(seeded, "P-001")
    # (step_no, input_qty, output_qty): each step receives what the previous one delivered
    for step_no, input_qty, output_qty in [
        (1, 50, 50),
        (2, 50, 48),
        (3, 48, 47),
        (4, 47, 45),
    ]:
        _complete(seeded, order_id, step_no, input_qty, output_qty)

    rows = services.get_order_trace(seeded, order_id)

    assert [r["step_no"] for r in rows] == [1, 2, 3, 4]
    assert [r["previous_step_no"] for r in rows] == [None, 1, 2, 3]
    assert [r["scrap_qty"] for r in rows] == [0, 2, 1, 2]
    first = rows[0]
    assert first["workstation_name"] == "برش"
    assert first["description"] == "برش ورق مطابق نقشه"
    assert (first["first_name"], first["last_name"]) == ("رضا", "احمدی")
    assert (first["started_at"], first["finished_at"]) == _times(1)


def test_tree_trace_shows_the_shared_previous_step(seeded):
    order_id = _new_order(seeded, "P-002")

    rows = services.get_order_trace(seeded, order_id)

    # steps 3 and 4 are parallel branches: both come after step 2
    assert [r["previous_step_no"] for r in rows] == [None, 1, 2, 2]


def test_unfinished_steps_have_no_operator_or_scrap(seeded):
    order_id = _new_order(seeded, "P-001")

    rows = services.get_order_trace(seeded, order_id)

    assert [r["status"] for r in rows] == [
        db.STATUS_ACTIVE,
        db.STATUS_LOCKED,
        db.STATUS_LOCKED,
        db.STATUS_LOCKED,
    ]
    for row in rows:
        assert row["last_name"] is None
        assert row["scrap_qty"] is None


def test_unknown_order_is_rejected(seeded):
    with pytest.raises(services.ValidationError):
        services.get_order_trace(seeded, 999)
