"""Tests of the sample data from seed.py: definitions and sample orders."""

from pathlib import Path

from production_tracker import db, seed, services

# The sample drawings that git ships. Found from this file, not from config.toml,
# so the test does not depend on PRODUCTION_TRACKER_CONFIG or on the config paths.
SAMPLE_DRAWINGS_DIR = Path(__file__).resolve().parents[1] / "drawings"


def test_populate_definitions_creates_expected_rows(conn):
    seed.populate_definitions(conn)

    assert len(db.list_workstations(conn)) == 5
    assert len(db.list_operators(conn)) == 3
    assert len(db.list_parts(conn)) == 2


def test_second_part_has_two_parallel_branches(conn):
    seed.populate_definitions(conn)
    parts = {p["code"]: p["part_id"] for p in db.list_parts(conn)}

    chain = db.get_opc_steps(conn, parts["P-001"])
    tree = db.get_opc_steps(conn, parts["P-002"])

    assert len(chain) == 4
    assert len(tree) == 4
    cnc_step_id = tree[1]["step_id"]
    assert [s["parent_step_id"] for s in tree].count(cnc_step_id) == 2


def test_sample_drawing_files_exist(conn):
    seed.populate_definitions(conn)

    for part in db.list_parts(conn):
        assert (SAMPLE_DRAWINGS_DIR / part["drawing_pdf_path"]).is_file()


def _station_id(conn, name):
    return next(
        w["workstation_id"] for w in db.list_workstations(conn) if w["name"] == name
    )


def test_sample_orders_include_one_completed_order_with_scrap(seeded):
    seed.populate_sample_orders(seeded)

    completed = services.get_completed_orders(seeded)

    assert len(completed) == 1
    assert completed[0]["code"] == "P-001"
    assert completed[0]["delivered_qty"] == 18
    trace = services.get_order_trace(seeded, completed[0]["order_id"])
    assert [r["scrap_qty"] for r in trace] == [0, 1, 0, 1]


def test_sample_orders_leave_the_other_two_waiting_at_the_right_stations(seeded):
    seed.populate_sample_orders(seeded)

    at_cnc = services.list_active_steps(seeded, _station_id(seeded, "فرزکاری CNC"))
    at_cut = services.list_active_steps(seeded, _station_id(seeded, "برش"))

    assert [r["code"] for r in at_cnc] == ["P-001"]
    assert [r["code"] for r in at_cut] == ["P-002"]


def test_sample_orders_make_the_multi_ordered_report_non_empty(seeded):
    seed.populate_sample_orders(seeded)

    rows = services.get_multi_ordered_parts(seeded)

    assert [(r["code"], r["order_count"], r["total_quantity"]) for r in rows] == [
        ("P-001", 2, 30)
    ]
