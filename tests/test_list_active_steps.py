"""Tests of services.list_active_steps (operator page data) and the list_* services."""

from production_tracker import db, services

ORDERED_AT = "2026-11-07 08:00:00"


def _part_id(conn, code):
    return next(p["part_id"] for p in db.list_parts(conn) if p["code"] == code)


def _workstation_id(conn, name):
    return next(
        w["workstation_id"] for w in db.list_workstations(conn) if w["name"] == name
    )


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


def _complete(conn, order_id, step_no):
    # Step N runs from (8 + N):00 to (9 + N):00, so it starts when its parent ends.
    services.complete_step(
        conn,
        _order_step_id(conn, order_id, step_no),
        5,
        5,
        f"2026-11-07 {8 + step_no:02d}:00:00",
        f"2026-11-07 {9 + step_no:02d}:00:00",
        1,
    )


def test_new_order_shows_only_its_root_step_at_its_workstation(seeded):
    order_id = _new_order(seeded, "P-001")

    rows = services.list_active_steps(seeded, _workstation_id(seeded, "برش"))

    assert len(rows) == 1
    row = rows[0]
    assert row["order_step_id"] == _order_step_id(seeded, order_id, 1)
    assert row["order_id"] == order_id
    assert (row["code"], row["part_name"]) == ("P-001", "بدنه‌ی ماشین پولیش")
    assert row["quantity"] == 5
    assert row["description"] == "برش ورق مطابق نقشه"
    cnc_id = _workstation_id(seeded, "فرزکاری CNC")
    assert services.list_active_steps(seeded, cnc_id) == []


def test_finished_step_moves_to_the_next_workstation(seeded):
    order_id = _new_order(seeded, "P-001")

    _complete(seeded, order_id, 1)

    cut_id = _workstation_id(seeded, "برش")
    cnc_id = _workstation_id(seeded, "فرزکاری CNC")
    assert services.list_active_steps(seeded, cut_id) == []
    assert len(services.list_active_steps(seeded, cnc_id)) == 1


def test_parallel_branches_appear_at_their_own_workstations(seeded):
    order_id = _new_order(seeded, "P-002")
    _complete(seeded, order_id, 1)
    _complete(seeded, order_id, 2)

    paint = services.list_active_steps(seeded, _workstation_id(seeded, "رنگ‌کاری"))
    polish = services.list_active_steps(seeded, _workstation_id(seeded, "پولیش"))

    assert [r["description"] for r in paint] == ["رنگ‌کاری بدنه‌ی قاب"]
    assert [r["description"] for r in polish] == ["پولیش درپوش قاب"]


def test_active_steps_are_ordered_by_order_id(seeded):
    first = _new_order(seeded, "P-001")
    second = _new_order(seeded, "P-002")

    rows = services.list_active_steps(seeded, _workstation_id(seeded, "برش"))

    assert [r["order_id"] for r in rows] == [first, second]


def test_list_functions_return_the_seed_data(seeded):
    assert len(services.list_parts(seeded)) == 2
    assert len(services.list_workstations(seeded)) == 5
    assert len(services.list_operators(seeded)) == 3
