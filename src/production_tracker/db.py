"""Database access layer: the only module that talks to SQLite."""

import sqlite3
from pathlib import Path

SCHEMA_PATH = Path(__file__).with_name("schema.sql")
STATUS_LOCKED = "locked"
STATUS_ACTIVE = "active"
STATUS_DONE = "done"


def connect(db_path: Path | str) -> sqlite3.Connection:
    """Open a connection with rows as dict-like objects and foreign keys enforced."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    # SQLite ignores foreign keys unless this is enabled on every connection
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def create_schema(conn: sqlite3.Connection) -> None:
    """Create all tables, constraints and indexes from schema.sql."""
    conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))


def insert_workstation(conn: sqlite3.Connection, name: str) -> int:
    """Insert a workstation and return its new id."""
    cursor = conn.execute("INSERT INTO workstations (name) VALUES (?)", (name,))
    return cursor.lastrowid


def insert_operator(conn: sqlite3.Connection, first_name: str, last_name: str) -> int:
    """Insert an operator and return its new id."""
    cursor = conn.execute(
        "INSERT INTO operators (first_name, last_name) VALUES (?, ?)",
        (first_name, last_name),
    )
    return cursor.lastrowid


def insert_part(
    conn: sqlite3.Connection, code: str, name: str, drawing_pdf_path: str
) -> int:
    """Insert a part and return its new id. The PDF path is relative to drawings/."""
    cursor = conn.execute(
        "INSERT INTO parts (code, name, drawing_pdf_path) VALUES (?, ?, ?)",
        (code, name, drawing_pdf_path),
    )
    return cursor.lastrowid


def insert_opc_step(
    conn: sqlite3.Connection,
    part_id: int,
    workstation_id: int,
    parent_step_id: int | None,
    step_no: int,
    description: str,
) -> int:
    """Insert one OPC step and return its new id. parent_step_id=None means root step."""
    cursor = conn.execute(
        "INSERT INTO opc_steps "
        "(part_id, workstation_id, parent_step_id, step_no, description) "
        "VALUES (?, ?, ?, ?, ?)",
        (part_id, workstation_id, parent_step_id, step_no, description),
    )
    return cursor.lastrowid


def list_workstations(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """Return all workstations ordered by name."""
    return conn.execute("SELECT * FROM workstations ORDER BY name").fetchall()


def list_operators(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """Return all operators ordered by last name, then first name."""
    return conn.execute(
        "SELECT * FROM operators ORDER BY last_name, first_name"
    ).fetchall()


def list_parts(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """Return all parts ordered by code."""
    return conn.execute("SELECT * FROM parts ORDER BY code").fetchall()


def get_part(conn: sqlite3.Connection, part_id: int) -> sqlite3.Row | None:
    """Return one part, or None if it does not exist."""
    return conn.execute("SELECT * FROM parts WHERE part_id = ?", (part_id,)).fetchone()


def get_opc_steps(conn: sqlite3.Connection, part_id: int) -> list[sqlite3.Row]:
    """Return all OPC steps of a part ordered by step_no."""
    return conn.execute(
        "SELECT * FROM opc_steps WHERE part_id = ? ORDER BY step_no", (part_id,)
    ).fetchall()


def insert_order(
    conn: sqlite3.Connection, part_id: int, quantity: int, ordered_at: str
) -> int:
    """Insert a production order (completed_at stays NULL) and return its new id."""
    cursor = conn.execute(
        "INSERT INTO production_orders (part_id, quantity, ordered_at) VALUES (?, ?, ?)",
        (part_id, quantity, ordered_at),
    )
    return cursor.lastrowid


def insert_order_step(
    conn: sqlite3.Connection, order_id: int, step_id: int, status: str
) -> int:
    """Insert one execution row for an OPC step and return its new id."""
    cursor = conn.execute(
        "INSERT INTO order_steps (order_id, step_id, status) VALUES (?, ?, ?)",
        (order_id, step_id, status),
    )
    return cursor.lastrowid
