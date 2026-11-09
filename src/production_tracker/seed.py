"""Create the database from schema.sql and fill it with sample definition data."""

import logging

from production_tracker import config, db, setup_logging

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


def main() -> None:
    """Rebuild the database file from scratch (asks before deleting an existing one)."""
    setup_logging()
    if config.DB_PATH.exists():
        answer = input(
            f"{config.DB_PATH.name} already exists and will be deleted. Continue? [y/N] "
        )
        if answer.strip().lower() != "y":
            logger.info("Seed cancelled by user")
            return
        config.DB_PATH.unlink()

    conn = db.connect(config.DB_PATH)
    try:
        db.create_schema(conn)
        with conn:
            populate_definitions(conn)
    finally:
        conn.close()
    logger.info("Database created: %s", config.DB_PATH)


if __name__ == "__main__":
    main()
