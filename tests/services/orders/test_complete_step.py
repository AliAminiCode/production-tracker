"""Tests of services.complete_step (F2).

Covers the recorded values, unlocking children, the validation rules (including the
expected input, the value types and the operator) and time boundaries, filling
completed_at and the rollbacks.
"""

import pytest

from production_tracker import db, services

ORDERED_AT = "2026-11-07 08:00:00"
# Step N runs from (8 + N):00 to (9 + N):00, so every step starts when its parent ends.
# OP_START and OP_END are the times of step 1.
OP_START = "2026-11-07 09:00:00"
OP_END = "2026-11-07 10:00:00"


def _part_id(conn, code):
    return next(p["part_id"] for p in db.list_parts(conn) if p["code"] == code)


def _new_order(conn, code):
    return services.create_order(conn, _part_id(conn, code), 5, ORDERED_AT)


def _order_step_id(conn, order_id, step_no):
    return conn.execute(
        """
        SELECT order_steps.order_step_id FROM order_steps
        JOIN opc_steps ON opc_steps.step_id = order_steps.step_id
        WHERE order_steps.order_id = ? AND opc_steps.step_no = ?
        """,
        (order_id, step_no),
    ).fetchone()[0]


def _status(conn, order_step_id):
    return conn.execute(
        "SELECT status FROM order_steps WHERE order_step_id = ?", (order_step_id,)
    ).fetchone()[0]


def _default_times(conn, order_step_id):
    """Valid times for a step: step N runs from (8 + N):00 to (9 + N):00."""
    row = conn.execute(
        """
        SELECT opc_steps.step_no FROM order_steps
        JOIN opc_steps ON opc_steps.step_id = order_steps.step_id
        WHERE order_steps.order_step_id = ?
        """,
        (order_step_id,),
    ).fetchone()
    step_no = row[0] if row else 1  # an unknown id has no step; any valid times will do
    return (
        f"2026-11-07 {8 + step_no:02d}:00:00",
        f"2026-11-07 {9 + step_no:02d}:00:00",
    )


def _complete(conn, order_step_id, **overrides):
    """Complete a step with valid values; override one value to break it."""
    started_at, finished_at = _default_times(conn, order_step_id)
    values = {
        "input_qty": 5,
        "output_qty": 5,
        "started_at": started_at,
        "finished_at": finished_at,
        "operator_id": 1,
    }
    values.update(overrides)
    services.complete_step(conn, order_step_id, **values)


def test_complete_step_records_values_and_marks_done(seeded):
    step_id = _order_step_id(seeded, _new_order(seeded, "P-001"), 1)

    _complete(seeded, step_id, output_qty=4)

    row = seeded.execute(
        "SELECT * FROM order_steps WHERE order_step_id = ?", (step_id,)
    ).fetchone()
    assert row["status"] == db.STATUS_DONE
    assert (row["input_qty"], row["output_qty"]) == (5, 4)
    assert (row["started_at"], row["finished_at"]) == (OP_START, OP_END)
    assert row["operator_id"] == 1


def test_completing_a_step_activates_only_its_child(seeded):
    order_id = _new_order(seeded, "P-001")

    _complete(seeded, _order_step_id(seeded, order_id, 1))

    step_ids = [_order_step_id(seeded, order_id, n) for n in (1, 2, 3, 4)]
    assert [_status(seeded, i) for i in step_ids] == [
        db.STATUS_DONE,
        db.STATUS_ACTIVE,
        db.STATUS_LOCKED,
        db.STATUS_LOCKED,
    ]


def test_step_with_two_children_activates_both(seeded):
    order_id = _new_order(seeded, "P-002")

    _complete(seeded, _order_step_id(seeded, order_id, 1))
    _complete(seeded, _order_step_id(seeded, order_id, 2))

    assert _status(seeded, _order_step_id(seeded, order_id, 3)) == db.STATUS_ACTIVE
    assert _status(seeded, _order_step_id(seeded, order_id, 4)) == db.STATUS_ACTIVE


def test_locked_step_cannot_be_completed(seeded):
    step_id = _order_step_id(seeded, _new_order(seeded, "P-001"), 2)

    with pytest.raises(services.ValidationError, match="فعال نیست"):
        _complete(seeded, step_id)

    assert _status(seeded, step_id) == db.STATUS_LOCKED


def test_locked_step_is_rejected_before_its_input_is_checked(seeded):
    # A locked step has no parent output yet, so the "active" rule must speak first.
    step_id = _order_step_id(seeded, _new_order(seeded, "P-001"), 2)

    with pytest.raises(services.ValidationError, match="فعال نیست"):
        _complete(seeded, step_id, input_qty=99)


def test_step_cannot_be_completed_twice(seeded):
    step_id = _order_step_id(seeded, _new_order(seeded, "P-001"), 1)
    _complete(seeded, step_id, output_qty=5)

    with pytest.raises(services.ValidationError, match="فعال نیست"):
        _complete(seeded, step_id, output_qty=1)

    row = seeded.execute(
        "SELECT output_qty FROM order_steps WHERE order_step_id = ?", (step_id,)
    ).fetchone()
    assert row["output_qty"] == 5


# Each case breaks one value and names the part of the Persian message that must appear,
# so a case cannot pass because some other rule happened to reject first.
INVALID_VALUES = [
    pytest.param({"input_qty": 0}, "تعداد ورودی", id="zero-input"),
    pytest.param({"input_qty": 4}, "تعداد سفارش", id="input-below-order-quantity"),
    pytest.param({"input_qty": 6}, "تعداد سفارش", id="input-above-order-quantity"),
    pytest.param({"input_qty": True}, "تعداد ورودی", id="bool-input"),
    pytest.param({"input_qty": "5"}, "تعداد ورودی", id="text-input"),
    pytest.param({"output_qty": 6}, "تعداد خروجی", id="output-above-input"),
    pytest.param({"output_qty": -1}, "تعداد خروجی", id="negative-output"),
    pytest.param({"output_qty": "5"}, "تعداد خروجی", id="text-output"),
    pytest.param({"operator_id": None}, "اپراتور", id="no-operator"),
    pytest.param(
        {"operator_id": 999}, "اپراتور انتخاب‌شده وجود ندارد", id="unknown-operator"
    ),
    pytest.param(
        {"operator_id": "1"}, "اپراتور انتخاب‌شده وجود ندارد", id="text-operator"
    ),
    pytest.param(
        {"started_at": OP_END, "finished_at": OP_START},
        "قبل از زمان شروع",
        id="end-before-start",
    ),
    pytest.param(
        {"started_at": "2026-11-07 06:30:00", "finished_at": "2026-11-07 07:00:00"},
        "قبل از زمان ثبت سفارش",
        id="end-before-order",
    ),
    pytest.param(
        {"finished_at": "not a time"}, "زمان پایان معتبر نیست", id="invalid-time"
    ),
]


@pytest.mark.parametrize(("overrides", "message"), INVALID_VALUES)
def test_invalid_values_are_rejected(seeded, overrides, message):
    step_id = _order_step_id(seeded, _new_order(seeded, "P-001"), 1)

    with pytest.raises(services.ValidationError, match=message):
        _complete(seeded, step_id, **overrides)

    row = seeded.execute(
        "SELECT status, output_qty, operator_id FROM order_steps "
        "WHERE order_step_id = ?",
        (step_id,),
    ).fetchone()
    assert row["status"] == db.STATUS_ACTIVE
    assert (row["output_qty"], row["operator_id"]) == (None, None)


def test_input_of_the_next_step_must_equal_the_previous_output(seeded):
    order_id = _new_order(seeded, "P-001")
    _complete(seeded, _order_step_id(seeded, order_id, 1), output_qty=4)
    step_id = _order_step_id(seeded, order_id, 2)

    with pytest.raises(services.ValidationError, match="خروجی مرحله‌ی قبلی"):
        _complete(seeded, step_id, input_qty=5)  # the order quantity, not the output

    assert _status(seeded, step_id) == db.STATUS_ACTIVE


def test_input_equal_to_the_previous_output_is_accepted(seeded):
    order_id = _new_order(seeded, "P-001")
    _complete(seeded, _order_step_id(seeded, order_id, 1), output_qty=4)
    step_id = _order_step_id(seeded, order_id, 2)

    _complete(seeded, step_id, input_qty=4, output_qty=3)

    row = seeded.execute(
        "SELECT input_qty, output_qty FROM order_steps WHERE order_step_id = ?",
        (step_id,),
    ).fetchone()
    assert (row["input_qty"], row["output_qty"]) == (4, 3)


def test_finish_exactly_at_start_is_accepted(seeded):
    step_id = _order_step_id(seeded, _new_order(seeded, "P-001"), 1)

    _complete(seeded, step_id, started_at=OP_END, finished_at=OP_END)

    assert _status(seeded, step_id) == db.STATUS_DONE


def test_finish_exactly_at_order_time_is_accepted(seeded):
    step_id = _order_step_id(seeded, _new_order(seeded, "P-001"), 1)

    _complete(seeded, step_id, started_at=ORDERED_AT, finished_at=ORDERED_AT)

    assert _status(seeded, step_id) == db.STATUS_DONE


def test_start_before_parent_finish_is_rejected(seeded):
    order_id = _new_order(seeded, "P-001")
    _complete(seeded, _order_step_id(seeded, order_id, 1))  # finishes at 10:00
    step_id = _order_step_id(seeded, order_id, 2)

    with pytest.raises(services.ValidationError, match="قبلی"):
        _complete(seeded, step_id, started_at="2026-11-07 09:30:00")

    assert _status(seeded, step_id) == db.STATUS_ACTIVE


def test_start_exactly_at_parent_finish_is_accepted(seeded):
    order_id = _new_order(seeded, "P-001")
    _complete(seeded, _order_step_id(seeded, order_id, 1))
    step_id = _order_step_id(seeded, order_id, 2)

    _complete(seeded, step_id, started_at=OP_END)

    assert _status(seeded, step_id) == db.STATUS_DONE


def test_unknown_order_step_is_rejected(seeded):
    with pytest.raises(services.ValidationError, match="وجود ندارد"):
        _complete(seeded, 999)


def test_failure_after_marking_done_rolls_back(seeded, monkeypatch):
    step_id = _order_step_id(seeded, _new_order(seeded, "P-001"), 1)

    def failing_activate(conn, order_id, parent_step_id):
        raise RuntimeError("simulated failure")

    monkeypatch.setattr(db, "activate_child_steps", failing_activate)

    with pytest.raises(RuntimeError):
        _complete(seeded, step_id)

    row = seeded.execute(
        "SELECT status, output_qty FROM order_steps WHERE order_step_id = ?", (step_id,)
    ).fetchone()
    assert row["status"] == db.STATUS_ACTIVE
    assert row["output_qty"] is None


def _completed_at(conn, order_id):
    return conn.execute(
        "SELECT completed_at FROM production_orders WHERE order_id = ?", (order_id,)
    ).fetchone()[0]


def test_completed_at_is_filled_only_by_the_last_step(seeded):
    order_id = _new_order(seeded, "P-001")

    for step_no in (1, 2, 3):
        _complete(seeded, _order_step_id(seeded, order_id, step_no))
        assert _completed_at(seeded, order_id) is None

    _complete(seeded, _order_step_id(seeded, order_id, 4))

    # Step 4 finishes at (9 + 4):00
    assert _completed_at(seeded, order_id) == "2026-11-07 13:00:00"


def test_tree_order_completes_after_both_branches_with_latest_finish(seeded):
    order_id = _new_order(seeded, "P-002")
    _complete(seeded, _order_step_id(seeded, order_id, 1))
    _complete(seeded, _order_step_id(seeded, order_id, 2))

    # Step 4 is recorded first but finishes later (13:00) than step 3 (12:00).
    _complete(seeded, _order_step_id(seeded, order_id, 4))
    assert _completed_at(seeded, order_id) is None

    _complete(seeded, _order_step_id(seeded, order_id, 3))
    assert _completed_at(seeded, order_id) == "2026-11-07 13:00:00"


def test_completing_one_order_does_not_touch_another(seeded):
    first = _new_order(seeded, "P-001")
    second = _new_order(seeded, "P-001")

    for step_no in (1, 2, 3, 4):
        _complete(seeded, _order_step_id(seeded, first, step_no))

    assert _completed_at(seeded, first) is not None
    assert _completed_at(seeded, second) is None


def test_failure_while_filling_completed_at_rolls_back_the_last_step(
    seeded, monkeypatch
):
    order_id = _new_order(seeded, "P-001")
    for step_no in (1, 2, 3):
        _complete(seeded, _order_step_id(seeded, order_id, step_no))
    last_step_id = _order_step_id(seeded, order_id, 4)

    def failing_update(conn, order_id):
        raise RuntimeError("simulated failure")

    monkeypatch.setattr(db, "update_order_completed_at", failing_update)

    with pytest.raises(RuntimeError):
        _complete(seeded, last_step_id)

    assert _status(seeded, last_step_id) == db.STATUS_ACTIVE
    assert _completed_at(seeded, order_id) is None


def test_step_times_are_stored_zero_padded(seeded):
    part_id = db.list_parts(seeded)[0]["part_id"]
    services.create_order(seeded, part_id, 5, "2026-11-07 08:00:00")
    step_id = seeded.execute(
        "SELECT order_step_id FROM order_steps WHERE status = 'active'"
    ).fetchone()[0]

    services.complete_step(
        seeded, step_id, 5, 5, "2026-11-7 9:00:00", "2026-11-7 10:00:00", 1
    )

    row = seeded.execute(
        "SELECT started_at, finished_at FROM order_steps WHERE order_step_id = ?",
        (step_id,),
    ).fetchone()
    assert tuple(row) == ("2026-11-07 09:00:00", "2026-11-07 10:00:00")
