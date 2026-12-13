"""Tests of the db insert helpers: stored values and the parent link of plan steps."""

from production_tracker import db


def test_insert_definitions_and_opc_tree(conn):
    workstation_id = db.insert_workstation(conn, "Cut")
    operator_id = db.insert_operator(conn, "Ali", "Test")
    part_id = db.insert_part(conn, "P1", "Part", "p1.pdf")
    root_id = db.insert_opc_step(conn, part_id, workstation_id, None, 1, "root")
    child_id = db.insert_opc_step(conn, part_id, workstation_id, root_id, 2, "child")

    root = conn.execute(
        "SELECT * FROM opc_steps WHERE step_id = ?", (root_id,)
    ).fetchone()
    child = conn.execute(
        "SELECT * FROM opc_steps WHERE step_id = ?", (child_id,)
    ).fetchone()
    operator = conn.execute(
        "SELECT first_name FROM operators WHERE operator_id = ?", (operator_id,)
    ).fetchone()

    assert root["parent_step_id"] is None
    assert child["parent_step_id"] == root_id
    assert operator["first_name"] == "Ali"
