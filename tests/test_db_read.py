"""Tests of the db read helpers: sort order, get_part and get_opc_steps."""

from production_tracker import db


def test_list_functions_return_sorted_rows(conn):
    db.insert_workstation(conn, "Paint")
    db.insert_workstation(conn, "Cut")
    db.insert_operator(conn, "Sara", "Zarei")
    db.insert_operator(conn, "Ali", "Amini")
    db.insert_part(conn, "P2", "Second", "p2.pdf")
    db.insert_part(conn, "P1", "First", "p1.pdf")

    assert [w["name"] for w in db.list_workstations(conn)] == ["Cut", "Paint"]
    assert [o["last_name"] for o in db.list_operators(conn)] == ["Amini", "Zarei"]
    assert [p["code"] for p in db.list_parts(conn)] == ["P1", "P2"]


def test_get_part_returns_row_or_none(conn):
    part_id = db.insert_part(conn, "P1", "Part", "p1.pdf")

    assert db.get_part(conn, part_id)["code"] == "P1"
    assert db.get_part(conn, 999999) is None


def test_get_opc_steps_returns_only_that_part_in_step_order(conn):
    workstation_id = db.insert_workstation(conn, "Cut")
    part_1 = db.insert_part(conn, "P1", "First", "p1.pdf")
    part_2 = db.insert_part(conn, "P2", "Second", "p2.pdf")
    root = db.insert_opc_step(conn, part_1, workstation_id, None, 1, "root")
    db.insert_opc_step(conn, part_1, workstation_id, root, 2, "child")
    db.insert_opc_step(conn, part_2, workstation_id, None, 1, "other part")

    steps = db.get_opc_steps(conn, part_1)

    assert [s["step_no"] for s in steps] == [1, 2]
    assert all(s["part_id"] == part_1 for s in steps)
