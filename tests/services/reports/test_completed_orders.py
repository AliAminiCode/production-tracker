"""Tests of services.get_completed_orders (report F3 list), including delivered quantity."""

from production_tracker import db, services

ORDERED_AT = "2026-11-07 08:00:00"
# Step N runs from (8 + N):00 to (9 + N):00, so no step starts before its parent ends.
LAST_STEP_FINISH = "2026-11-07 13:00:00"  # finish of step 4


def _part_id(conn, code):
    return next(p["part_id"] for p in db.list_parts(conn) if p["code"] == code)


def _new_order(conn, code, quantity=5):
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


def _complete(conn, order_id, step_no, output_qty=5, input_qty=5, day="2026-11-07"):
    started_at = f"{day} {8 + step_no:02d}:00:00"
    finished_at = f"{day} {9 + step_no:02d}:00:00"
    step_id = _order_step_id(conn, order_id, step_no)
    services.complete_step(
        conn, step_id, input_qty, output_qty, started_at, finished_at, 1
    )


def test_only_completed_orders_are_listed(seeded):
    done = _new_order(seeded, "P-001")
    for step_no in (1, 2, 3, 4):
        _complete(seeded, done, step_no)
    unfinished = _new_order(seeded, "P-001")
    _complete(seeded, unfinished, 1)

    rows = services.get_completed_orders(seeded)

    assert len(rows) == 1
    row = rows[0]
    assert row["order_id"] == done
    assert (row["code"], row["part_name"]) == ("P-001", "بدنه‌ی ماشین پولیش")
    assert row["quantity"] == 5
    assert row["completed_at"] == LAST_STEP_FINISH


def test_no_completed_orders_returns_empty_list(seeded):
    _new_order(seeded, "P-001")

    assert services.get_completed_orders(seeded) == []


def test_chain_delivered_qty_is_the_last_step_output(seeded):
    order_id = _new_order(seeded, "P-001", quantity=50)
    # (step_no, input_qty, output_qty): each step receives what the previous one delivered
    steps = [(1, 50, 50), (2, 50, 48), (3, 48, 47), (4, 47, 45)]
    for step_no, input_qty, output_qty in steps:
        _complete(seeded, order_id, step_no, output_qty, input_qty=input_qty)

    rows = services.get_completed_orders(seeded)

    assert rows[0]["delivered_qty"] == 45


def test_tree_delivered_qty_is_the_minimum_of_the_leaves(seeded):
    order_id = _new_order(seeded, "P-002", quantity=50)
    # steps 3 and 4 are the two parallel branches (leaves) after step 2
    steps = [(1, 50, 50), (2, 50, 48), (3, 48, 40), (4, 48, 45)]
    for step_no, input_qty, output_qty in steps:
        _complete(seeded, order_id, step_no, output_qty, input_qty=input_qty)

    rows = services.get_completed_orders(seeded)

    assert rows[0]["delivered_qty"] == 40


def test_latest_completion_comes_first(seeded):
    first = _new_order(seeded, "P-001")
    second = _new_order(seeded, "P-001")
    for step_no in (1, 2, 3, 4):
        _complete(seeded, first, step_no)
        _complete(seeded, second, step_no, day="2026-11-08")

    rows = services.get_completed_orders(seeded)

    assert [r["order_id"] for r in rows] == [second, first]
