"""Database constraints tested with raw SQL, without services.

Sections: foreign keys, UNIQUE, orders and steps, done steps, users.
"""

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
    conn.execute("INSERT INTO users (first_name, last_name) VALUES ('Ali', 'Test')")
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


# ---------------------------------------------------------------- foreign keys


def test_foreign_keys_are_enforced(conn):
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO production_orders (part_id, quantity, ordered_at) "
            "VALUES (999, 1, '2026-11-07 08:00:00')"
        )


@pytest.mark.parametrize(
    ("table", "column"),
    [
        ("workstations", "workstation_id"),
        ("users", "user_id"),
        ("opc_steps", "step_id"),
        ("parts", "part_id"),
    ],
)
def test_definition_row_used_by_an_order_cannot_be_deleted(conn, table, column):
    # ON DELETE RESTRICT: history must not lose the rows it points to
    _prepare_order(conn)
    _insert_order_step(conn)

    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(f"DELETE FROM {table} WHERE {column} = 1")


def test_deleting_an_order_deletes_its_steps(conn):
    # The only CASCADE in the schema: production_orders -> order_steps
    _prepare_order(conn)
    _insert_order_step(conn)

    conn.execute("DELETE FROM production_orders WHERE order_id = 1")

    assert conn.execute("SELECT COUNT(*) FROM order_steps").fetchone()[0] == 0


# ---------------------------------------------------------------- UNIQUE
# services check duplicates first, so these are the only tests that prove the
# database itself is the safety net behind those checks.


def test_duplicate_part_code_is_rejected(conn):
    _prepare_order(conn)
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO parts (code, name, drawing_pdf_path) "
            "VALUES ('P1', 'Other', 'other.pdf')"
        )


def test_duplicate_workstation_name_is_rejected(conn):
    _prepare_order(conn)
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO workstations (name) VALUES ('Cut')")


def test_duplicate_user_full_name_is_rejected(conn):
    _prepare_order(conn)
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO users (first_name, last_name) VALUES ('Ali', 'Test')")


def test_duplicate_step_number_in_one_part_is_rejected(conn):
    _prepare_order(conn)
    with pytest.raises(sqlite3.IntegrityError):
        # A child of step 1 (so the one-root index is not what fails) that reuses step_no 1
        conn.execute(
            "INSERT INTO opc_steps "
            "(part_id, workstation_id, parent_step_id, step_no, description) "
            "VALUES (1, 1, 1, 1, 'same number')"
        )


def test_same_plan_step_cannot_be_added_twice_to_one_order(conn):
    _prepare_order(conn)
    _insert_order_step(conn)
    with pytest.raises(sqlite3.IntegrityError):
        _insert_order_step(conn)


# ---------------------------------------------------------------- orders and steps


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


@pytest.mark.parametrize("quantity", [0, -1])
def test_order_quantity_must_be_positive(conn, quantity):
    _prepare_order(conn)  # its own order (quantity 10) is the positive control
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO production_orders (part_id, quantity, ordered_at) "
            "VALUES (1, ?, '2026-11-07 07:00:00')",
            (quantity,),
        )


def test_step_status_must_be_one_of_the_three_values(conn):
    _prepare_order(conn)
    with pytest.raises(sqlite3.IntegrityError):
        _insert_order_step(
            conn,
            status="paused",
            input_qty=None,
            output_qty=None,
            started_at=None,
            finished_at=None,
            operator_id=None,
        )


def test_input_qty_must_be_positive(conn):
    _prepare_order(conn)
    with pytest.raises(sqlite3.IntegrityError):
        _insert_order_step(
            conn,
            status="active",
            input_qty=0,
            output_qty=None,
            started_at=None,
            finished_at=None,
            operator_id=None,
        )


# ---------------------------------------------------------------- done steps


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


@pytest.mark.parametrize(
    "missing",
    ["input_qty", "output_qty", "started_at", "finished_at", "operator_id"],
)
def test_done_step_missing_one_value_is_rejected(conn, missing):
    _prepare_order(conn)
    with pytest.raises(sqlite3.IntegrityError):
        _insert_order_step(conn, **{missing: None})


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


@pytest.mark.parametrize(
    "values",
    [
        pytest.param({"output_qty": 0}, id="output-zero"),
        pytest.param({"output_qty": 10}, id="output-equals-input"),
        pytest.param({"finished_at": START}, id="finish-equals-start"),
    ],
)
def test_boundary_values_are_accepted(conn, values):
    # The checks use <= and >=, so the exact limit is allowed
    _prepare_order(conn)
    _insert_order_step(conn, **values)


# ---------------------------------------------------------------- users


def _insert_user(conn, first_name="Sara", last_name="Test", **columns):
    """Insert a user; pass username, role, ... as keyword values."""
    names = ["first_name", "last_name", *columns]
    values = [first_name, last_name, *columns.values()]
    conn.execute(
        f"INSERT INTO users ({', '.join(names)}) "
        f"VALUES ({', '.join('?' * len(values))})",
        values,
    )


def test_new_user_is_an_active_operator_who_cannot_log_in(conn):
    _insert_user(conn)

    row = conn.execute("SELECT * FROM users").fetchone()

    assert (row["role"], row["is_active"]) == ("operator", 1)
    assert (row["username"], row["password_hash"]) == (None, None)


@pytest.mark.parametrize("role", ["admin", "operator", "customer"])
def test_each_role_is_accepted(conn, role):
    _insert_user(conn, role=role)


def test_unknown_role_is_rejected(conn):
    with pytest.raises(sqlite3.IntegrityError):
        _insert_user(conn, role="manager")


def test_second_admin_is_rejected(conn):
    _insert_user(conn, "Ali", "Admin", role="admin")

    with pytest.raises(sqlite3.IntegrityError):
        _insert_user(conn, "Sara", "Admin", role="admin")


def test_many_users_of_other_roles_can_live_beside_the_admin(conn):
    _insert_user(conn, "Ali", "Admin", role="admin")
    _insert_user(conn, "Sara", "One")
    _insert_user(conn, "Reza", "Two")
    _insert_user(conn, "Mina", "Three", role="customer")
    _insert_user(conn, "Omid", "Four", role="customer")


def test_duplicate_username_is_rejected(conn):
    _insert_user(conn, "Ali", "One", username="ali")

    with pytest.raises(sqlite3.IntegrityError):
        _insert_user(conn, "Sara", "Two", username="ali")


def test_users_without_a_username_do_not_clash(conn):
    # SQLite allows any number of NULLs in a UNIQUE column
    _insert_user(conn, "Ali", "One")
    _insert_user(conn, "Sara", "Two")


@pytest.mark.parametrize("value", [0, 1])
def test_is_active_flag_accepts_zero_and_one(conn, value):
    _insert_user(conn, is_active=value)


def test_is_active_flag_rejects_other_values(conn):
    with pytest.raises(sqlite3.IntegrityError):
        _insert_user(conn, is_active=2)


# ---------------------------------------------------------------- user workstations


def _allow(conn, user_id=1, workstation_id=1):
    conn.execute(
        "INSERT INTO user_workstations (user_id, workstation_id) VALUES (?, ?)",
        (user_id, workstation_id),
    )


def test_same_workstation_cannot_be_allowed_twice(conn):
    _prepare_order(conn)
    _allow(conn)

    with pytest.raises(sqlite3.IntegrityError):
        _allow(conn)


@pytest.mark.parametrize("values", [{"user_id": 999}, {"workstation_id": 999}])
def test_allowed_workstation_must_point_to_existing_rows(conn, values):
    _prepare_order(conn)

    with pytest.raises(sqlite3.IntegrityError):
        _allow(conn, **values)


# ---------------------------------------------------------------- sessions


def _insert_session(conn, token_hash="h1", user_id=1):
    conn.execute(
        "INSERT INTO sessions (user_id, token_hash, created_at, expires_at) "
        "VALUES (?, ?, ?, ?)",
        (user_id, token_hash, START, END),
    )


def test_session_token_hash_must_be_unique(conn):
    _insert_user(conn)
    _insert_session(conn)

    with pytest.raises(sqlite3.IntegrityError):
        _insert_session(conn)


def test_user_with_a_session_cannot_be_deleted(conn):
    _insert_user(conn)
    _insert_session(conn)

    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("DELETE FROM users WHERE user_id = 1")
