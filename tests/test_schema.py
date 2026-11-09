import sqlite3

import pytest

START = "2026-11-07 08:00:00"
END = "2026-11-07 09:00:00"


def _prepare_order(conn: sqlite3.Connection) -> None:
    """One part with a root step, one operator and one order (all ids are 1)."""
    conn.execute(
        "INSERT INTO parts (code, name, drawing_pdf_path) VALUES ('P1', 'Part', 'p1.pdf')"
    )
    conn.execute("INSERT INTO workstations (name) VALUES ('Cut')")
    conn.execute(
        "INSERT INTO opc_steps (part_id, workstation_id, parent_step_id, step_no, description) "
        "VALUES (1, 1, NULL, 1, 'root')"
    )
    conn.execute("INSERT INTO operators (first_name, last_name) VALUES ('Ali', 'Test')")
    conn.execute(
        "INSERT INTO production_orders (part_id, quantity, ordered_at) "
        "VALUES (1, 10, '2026-11-07 07:00:00')"
    )


def _insert_order_step(
    conn,
    status="done",
    input_qty=10,
    output_qty=9,
    started_at=START,
    finished_at=END,
    operator_id=1,
):
    """Insert the only step of order 1. Pass None to leave a value empty."""
    conn.execute(
        "INSERT INTO order_steps "
        "(order_id, step_id, status, input_qty, output_qty, started_at, finished_at, operator_id) "
        "VALUES (1, 1, ?, ?, ?, ?, ?, ?)",
        (status, input_qty, output_qty, started_at, finished_at, operator_id),
    )


def test_foreign_keys_are_enforced(conn):
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO production_orders (part_id, quantity, ordered_at) "
            "VALUES (999, 1, '2026-11-07 08:00:00')"
        )


def test_second_root_step_for_same_part_is_rejected(conn):
    _prepare_order(conn)
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO opc_steps (part_id, workstation_id, parent_step_id, step_no, description) "
            "VALUES (1, 1, NULL, 2, 'second root')"
        )


def test_new_order_has_no_completion_time(conn):
    _prepare_order(conn)
    row = conn.execute("SELECT completed_at FROM production_orders").fetchone()
    assert row["completed_at"] is None


def test_done_step_with_all_values_is_accepted(conn):
    _prepare_order(conn)
    _insert_order_step(conn)  # must not raise


def test_done_step_must_have_all_recorded_values(conn):
    _prepare_order(conn)
    with pytest.raises(sqlite3.IntegrityError):
        _insert_order_step(
            conn,
            input_qty=None,
            output_qty=None,
            started_at=None,
            finished_at=None,
            operator_id=None,
        )


def test_done_step_without_output_qty_is_rejected(conn):
    _prepare_order(conn)
    with pytest.raises(sqlite3.IntegrityError):
        _insert_order_step(conn, output_qty=None)


def test_output_qty_cannot_exceed_input_qty(conn):
    _prepare_order(conn)
    with pytest.raises(sqlite3.IntegrityError):
        _insert_order_step(conn, input_qty=10, output_qty=11)


def test_output_qty_cannot_be_negative(conn):
    _prepare_order(conn)
    with pytest.raises(sqlite3.IntegrityError):
        _insert_order_step(conn, output_qty=-1)


def test_finish_time_before_start_time_is_rejected(conn):
    _prepare_order(conn)
    with pytest.raises(sqlite3.IntegrityError):
        _insert_order_step(conn, status="active", started_at=END, finished_at=START)
