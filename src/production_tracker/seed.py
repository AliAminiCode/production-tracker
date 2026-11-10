"""Create the database from schema.sql and fill it with sample data."""

import logging

from production_tracker import config, db, services, setup_logging

logger = logging.getLogger(__name__)


def populate_definitions(conn) -> None:
    """Insert sample workstations, operators, parts and OPC steps (no orders)."""
    cut = db.insert_workstation(conn, "برش")
    cnc = db.insert_workstation(conn, "فرزکاری CNC")
    paint = db.insert_workstation(conn, "رنگ‌کاری")
    polish = db.insert_workstation(conn, "پولیش")
    assembly = db.insert_workstation(conn, "مونتاژ")

    for first_name, last_name in [
        ("رضا", "احمدی"),
        ("مریم", "کریمی"),
        ("حسین", "رضایی"),
    ]:
        db.insert_operator(conn, first_name, last_name)

    # Part 1: a linear chain (cut -> CNC -> paint -> assembly)
    body = db.insert_part(conn, "P-001", "بدنه‌ی ماشین پولیش", "body_polisher.pdf")
    step = db.insert_opc_step(conn, body, cut, None, 1, "برش ورق مطابق نقشه")
    step = db.insert_opc_step(conn, body, cnc, step, 2, "فرزکاری بدنه")
    step = db.insert_opc_step(conn, body, paint, step, 3, "رنگ‌کاری بدنه")
    db.insert_opc_step(conn, body, assembly, step, 4, "مونتاژ نهایی")

    # Part 2: a tree (after CNC, two parallel branches build different components)
    frame = db.insert_part(conn, "P-002", "قاب چرخ نورد", "wheel_frame.pdf")
    step = db.insert_opc_step(conn, frame, cut, None, 1, "برش ورق (بدنه و درپوش قاب)")
    step = db.insert_opc_step(conn, frame, cnc, step, 2, "فرزکاری قاب")
    db.insert_opc_step(conn, frame, paint, step, 3, "رنگ‌کاری بدنه‌ی قاب")
    db.insert_opc_step(conn, frame, polish, step, 4, "پولیش درپوش قاب")


def _finish_step(
    conn,
    order_id: int,
    workstation_id: int,
    operator_id: int,
    input_qty: int,
    output_qty: int,
    started_at: str,
    finished_at: str,
) -> None:
    """Complete the active step of this order at the given workstation."""
    # SQL is not allowed here, so find the job through the same list the operator page uses.
    active_rows = services.list_active_steps(conn, workstation_id)
    order_step_id = next(
        row["order_step_id"] for row in active_rows if row["order_id"] == order_id
    )
    services.complete_step(
        conn,
        order_step_id,
        input_qty,
        output_qty,
        started_at,
        finished_at,
        operator_id,
    )


def populate_sample_orders(conn) -> None:
    """Create three sample orders through services (needs populate_definitions first)."""
    stations = {w["name"]: w["workstation_id"] for w in db.list_workstations(conn)}
    parts = {p["code"]: p["part_id"] for p in db.list_parts(conn)}
    operator_id = db.list_operators(conn)[0]["operator_id"]

    # Order 1: fully completed chain with a little scrap in two steps (20 -> 18 delivered)
    finished = services.create_order(conn, parts["P-001"], 20, "2026-11-03 08:00:00")
    chain = [
        ("برش", 20, 20, "2026-11-03 09:00:00", "2026-11-03 10:00:00"),
        ("فرزکاری CNC", 20, 19, "2026-11-03 11:00:00", "2026-11-03 13:00:00"),
        ("رنگ‌کاری", 19, 19, "2026-11-04 08:30:00", "2026-11-04 10:00:00"),
        ("مونتاژ", 19, 18, "2026-11-04 11:00:00", "2026-11-04 14:00:00"),
    ]
    for name, input_qty, output_qty, started_at, finished_at in chain:
        _finish_step(
            conn,
            finished,
            stations[name],
            operator_id,
            input_qty,
            output_qty,
            started_at,
            finished_at,
        )

    # Order 2: same part ordered again, only the first step is done
    second = services.create_order(conn, parts["P-001"], 10, "2026-11-05 08:00:00")
    _finish_step(
        conn,
        second,
        stations["برش"],
        operator_id,
        10,
        10,
        "2026-11-05 09:00:00",
        "2026-11-05 10:00:00",
    )

    # Order 3: a tree part, untouched (its root step is waiting at the cutting station)
    services.create_order(conn, parts["P-002"], 15, "2026-11-06 08:00:00")


def main() -> None:
    """Rebuild the database file from scratch (asks before deleting an existing one)."""
    setup_logging()
    if config.DB_PATH.exists():
        answer = input(
            f"{config.DB_PATH.name} already exists and will be deleted. Continue? [y/N] "
        )
        if answer.strip().lower() != "y":
            logger.info("Seed cancelled by user; the existing database was not changed")
            return
        config.DB_PATH.unlink()
        logger.info("Deleted the old %s", config.DB_PATH.name)

    conn = db.connect(config.DB_PATH)
    try:
        db.create_schema(conn)
        with conn:
            populate_definitions(conn)
        # services manage their own transactions, so this runs outside the block above
        populate_sample_orders(conn)
    finally:
        conn.close()
    logger.info("Database created: %s", config.DB_PATH)


if __name__ == "__main__":
    main()
