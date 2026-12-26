"""Create the database from schema.sql and fill it with sample data.

    uv run python -m production_tracker.seed

The script shows the useful choices in the terminal and asks for one number. Each
choice already holds its prerequisites, so the database is always consistent:

    parts  needs workstations (every plan step runs at a station)
    orders needs workstations, operators and parts

Groups are not single tables: a part is never added without its process plan, and an
order never without its steps.

When operators are added, the script also asks which of them get a login. An operator
with a login is allowed at some workstations (so a login adds the workstations too).
The sample passwords are simple and public: they are for local sample data only. The
logins are shown in a table and must be confirmed before anything is created.
"""

import logging

from production_tracker import config, db, services, setup_logging

logger = logging.getLogger(__name__)


# In the order they must be inserted
GROUPS = ("workstations", "operators", "parts", "orders")
DEFINITION_GROUPS = ("workstations", "operators", "parts")
# The answers of the menu; each one includes what its groups need
CHOICES = {
    "0": (),
    "1": ("workstations",),
    "2": ("operators",),
    "3": ("workstations", "operators"),
    "4": ("workstations", "parts"),
    "5": DEFINITION_GROUPS,
    "6": GROUPS,
}
DEFAULT_CHOICE = "6"
# One text for input(); it must match CHOICES
GROUP_MENU = (
    "Which sample data do you want?\n"
    "  1) workstations\n"
    "  2) operators\n"
    "  3) workstations + operators\n"
    "  4) workstations + parts\n"
    "  5) workstations + operators + parts\n"
    "  6) orders (also adds workstations, operators and parts)\n"
    "  0) empty tables\n"
    "One number (Enter = 6): "
)

# (first name, last name, username, sample password, allowed workstations)
SAMPLE_OPERATORS = (
    ("رضا", "احمدی", "reza", "reza123", ("برش", "فرزکاری CNC")),
    ("مریم", "کریمی", "maryam", "maryam123", ("رنگ‌کاری", "پولیش")),
    ("حسین", "رضایی", "hossein", "hossein123", ("مونتاژ",)),
)
# English station names for the terminal table only
STATION_LABELS = {
    "برش": "cutting",
    "فرزکاری CNC": "CNC milling",
    "رنگ‌کاری": "painting",
    "پولیش": "polishing",
    "مونتاژ": "assembly",
}
# "Some of them" means these first operators; the others stay without a login
SOME_OPERATORS = SAMPLE_OPERATORS[:2]
# Counts, not names: on the first run the user does not know the sample operators
ACCOUNT_MENU = (
    "Should the operators have a login?\n"
    f"  1) all of them ({len(SAMPLE_OPERATORS)} operators)\n"
    f"  2) some of them ({len(SOME_OPERATORS)} of the {len(SAMPLE_OPERATORS)} operators)\n"
    "  3) none of them\n"
    "One number (Enter = 2): "
)


def _populate_workstations(conn) -> None:
    for name in ["برش", "فرزکاری CNC", "رنگ‌کاری", "پولیش", "مونتاژ"]:
        db.insert_workstation(conn, name)


def _populate_operators(conn) -> None:
    for first_name, last_name, *_login in SAMPLE_OPERATORS:
        db.insert_operator(conn, first_name, last_name)


def _populate_parts(conn) -> None:
    """Two parts with their OPC steps (needs the sample workstations)."""
    stations = {w["name"]: w["workstation_id"] for w in db.list_workstations(conn)}
    cut = stations["برش"]
    cnc = stations["فرزکاری CNC"]
    paint = stations["رنگ‌کاری"]
    polish = stations["پولیش"]
    assembly = stations["مونتاژ"]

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


def populate_definitions(conn, groups=DEFINITION_GROUPS) -> None:
    """Insert the sample definitions of the given groups (no orders, no commit).

    `groups` must already hold what each group needs (parts need workstations).
    """
    if "workstations" in groups:
        _populate_workstations(conn)
    if "operators" in groups:
        _populate_operators(conn)
    if "parts" in groups:
        _populate_parts(conn)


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
    operator_id = db.list_operators(conn)[0]["user_id"]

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


def ask_groups() -> tuple[str, ...]:
    """Ask until the answer is one of the menu numbers; return its groups."""
    while True:
        answer = input(GROUP_MENU).strip() or DEFAULT_CHOICE
        if answer in CHOICES:
            return CHOICES[answer]
        logger.warning("Type one number from 0 to 6, or just press Enter")


def ask_accounts() -> tuple:
    """Ask which sample operators get a login; return their SAMPLE_OPERATORS rows."""
    choices = {"1": SAMPLE_OPERATORS, "2": SOME_OPERATORS, "3": ()}
    while True:
        answer = input(ACCOUNT_MENU).strip() or "2"
        if answer in choices:
            return choices[answer]
        logger.warning("Type 1, 2 or 3, or just press Enter")


def accounts_table(accounts) -> str:
    """The logins that will be created, as a plain text table."""
    lines = [f"{'username':<10}{'password':<13}workstations"]
    lines.append("-" * 45)
    for _first, _last, username, password, station_names in accounts:
        stations = ", ".join(STATION_LABELS[name] for name in station_names)
        lines.append(f"{username:<10}{password:<13}{stations}")
    return "\n".join(lines)


def confirm_accounts(accounts) -> bool:
    """Show the table and ask whether to create the database with it."""
    answer = input(
        f"These will be the operator logins:\n{accounts_table(accounts)}\n"
        "Create the database with them? [y/N] "
    )
    return answer.strip().lower() == "y"


def populate_accounts(conn, accounts) -> None:
    """Give logins and allowed workstations to sample operators, through services."""
    stations = {w["name"]: w["workstation_id"] for w in db.list_workstations(conn)}
    operators = {
        (op["first_name"], op["last_name"]): op["user_id"]
        for op in db.list_operators(conn)
    }
    for first_name, last_name, username, password, station_names in accounts:
        operator_id = operators[(first_name, last_name)]
        services.set_operator_login(conn, operator_id, username, password)
        services.set_operator_workstations(
            conn, operator_id, [stations[name] for name in station_names]
        )


def main() -> None:
    """Rebuild the database file from scratch (asks before deleting an existing one)."""
    setup_logging()
    exists = config.DB_PATH.exists()
    if exists:
        answer = input(
            f"{config.DB_PATH.name} already exists and will be deleted. Continue? [y/N] "
        )
        if answer.strip().lower() != "y":
            logger.info("Seed cancelled by user; the existing database was not changed")
            return
    # Asked before deleting, so stopping here (Ctrl+C) loses nothing
    groups = ask_groups()
    accounts = ask_accounts() if "operators" in groups else ()
    if accounts and not confirm_accounts(accounts):
        logger.info("Seed cancelled by user; nothing was created or deleted")
        return
    if accounts and "workstations" not in groups:
        groups = ("workstations", *groups)
        logger.info("Also adding workstations: a login needs allowed stations")
    if exists:
        config.DB_PATH.unlink()
        logger.info("Deleted the old %s", config.DB_PATH.name)

    conn = db.connect(config.DB_PATH)
    try:
        db.create_schema(conn)
        with conn:
            populate_definitions(conn, groups)
        # services manage their own transactions, so this runs outside the block above
        if "orders" in groups:
            populate_sample_orders(conn)
        populate_accounts(conn, accounts)
    finally:
        conn.close()
    logger.info(
        "Database created: %s (sample data: %s)",
        config.DB_PATH,
        ", ".join(groups) or "none",
    )


if __name__ == "__main__":
    main()
