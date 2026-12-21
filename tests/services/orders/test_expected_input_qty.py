"""Tests that a step's expected input is its parent's output (the order quantity for the root)."""

from production_tracker import db, services

ORDERED_AT = "2026-11-07 08:00:00"


def _part_id(conn, code):
    return next(p["part_id"] for p in db.list_parts(conn) if p["code"] == code)


def _station_id(conn, name):
    return next(
        w["workstation_id"] for w in db.list_workstations(conn) if w["name"] == name
    )


def _active_job(conn, station_name, order_id):
    rows = services.list_active_steps(conn, _station_id(conn, station_name))
    return next(row for row in rows if row["order_id"] == order_id)


def _finish(conn, job, output_qty):
    # Step N runs from (8 + N):00 to (9 + N):00, so it starts when its parent ends.
    step_no = job["step_no"]
    services.complete_step(
        conn,
        job["order_step_id"],
        job["expected_input_qty"],
        output_qty,
        f"2026-11-07 {8 + step_no:02d}:00:00",
        f"2026-11-07 {9 + step_no:02d}:00:00",
        1,
    )


def test_root_step_input_is_the_order_quantity(seeded):
    order_id = services.create_order(seeded, _part_id(seeded, "P-001"), 10, ORDERED_AT)

    job = _active_job(seeded, "برش", order_id)

    assert (job["quantity"], job["expected_input_qty"]) == (10, 10)


def test_next_step_input_is_the_output_of_the_previous_step(seeded):
    order_id = services.create_order(seeded, _part_id(seeded, "P-001"), 10, ORDERED_AT)
    _finish(seeded, _active_job(seeded, "برش", order_id), 8)

    job = _active_job(seeded, "فرزکاری CNC", order_id)

    assert (job["quantity"], job["expected_input_qty"]) == (10, 8)


def test_input_follows_the_chain_through_several_steps(seeded):
    order_id = services.create_order(seeded, _part_id(seeded, "P-001"), 10, ORDERED_AT)
    _finish(seeded, _active_job(seeded, "برش", order_id), 8)
    _finish(seeded, _active_job(seeded, "فرزکاری CNC", order_id), 7)

    assert _active_job(seeded, "رنگ‌کاری", order_id)["expected_input_qty"] == 7


def test_both_parallel_branches_get_the_parent_output(seeded):
    order_id = services.create_order(seeded, _part_id(seeded, "P-002"), 10, ORDERED_AT)
    _finish(seeded, _active_job(seeded, "برش", order_id), 10)
    _finish(seeded, _active_job(seeded, "فرزکاری CNC", order_id), 9)

    assert _active_job(seeded, "رنگ‌کاری", order_id)["expected_input_qty"] == 9
    assert _active_job(seeded, "پولیش", order_id)["expected_input_qty"] == 9
