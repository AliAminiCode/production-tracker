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


def get_order_step(conn: sqlite3.Connection, order_step_id: int) -> sqlite3.Row | None:
    """Return one order step with the ordered_at of its order, or None."""
    return conn.execute(
        """
        SELECT order_steps.*, production_orders.ordered_at
        FROM order_steps
        JOIN production_orders ON production_orders.order_id = order_steps.order_id
        WHERE order_steps.order_step_id = ?
        """,
        (order_step_id,),
    ).fetchone()


def update_order_step_done(
    conn: sqlite3.Connection,
    order_step_id: int,
    input_qty: int,
    output_qty: int,
    started_at: str,
    finished_at: str,
    operator_id: int,
) -> int:
    """Mark an active step as done; return rows changed (0 if it was not active)."""
    cursor = conn.execute(
        "UPDATE order_steps SET status = ?, input_qty = ?, output_qty = ?, "
        "started_at = ?, finished_at = ?, operator_id = ? "
        "WHERE order_step_id = ? AND status = ?",
        (
            STATUS_DONE,
            input_qty,
            output_qty,
            started_at,
            finished_at,
            operator_id,
            order_step_id,
            STATUS_ACTIVE,
        ),
    )
    return cursor.rowcount


def activate_child_steps(
    conn: sqlite3.Connection, order_id: int, parent_step_id: int
) -> int:
    """Unlock the steps of this order whose OPC parent is parent_step_id."""
    # Activate all locked child steps of this OPC step (supports multiple branches).
    cursor = conn.execute(
        "UPDATE order_steps SET status = ? "
        "WHERE order_id = ? AND status = ? AND step_id IN (SELECT step_id FROM opc_steps WHERE parent_step_id = ?)",
        (STATUS_ACTIVE, order_id, STATUS_LOCKED, parent_step_id),
    )
    return cursor.rowcount


def update_order_completed_at(conn: sqlite3.Connection, order_id: int) -> int:
    """Set completed_at to the latest finished_at if every step of the order is done.

    Returns rows changed: 1 when the order is now complete, 0 while steps remain.
    """
    cursor = conn.execute(
        "UPDATE production_orders "
        "SET completed_at = (SELECT MAX(finished_at) FROM order_steps WHERE order_id = ?) "
        "WHERE order_id = ? "
        "AND NOT EXISTS (SELECT 1 FROM order_steps WHERE order_id = ? AND status <> ?)",
        (order_id, order_id, order_id, STATUS_DONE),
    )
    return cursor.rowcount


def list_active_steps(
    conn: sqlite3.Connection, workstation_id: int
) -> list[sqlite3.Row]:
    """Return the active steps of one workstation with order and part details."""
    return conn.execute(
        """
        SELECT order_steps.order_step_id, order_steps.order_id,
               parts.code, parts.name AS part_name,
               production_orders.quantity,
               opc_steps.step_no, opc_steps.description
        FROM order_steps
        JOIN opc_steps ON opc_steps.step_id = order_steps.step_id
        JOIN production_orders ON production_orders.order_id = order_steps.order_id
        JOIN parts ON parts.part_id = opc_steps.part_id
        WHERE order_steps.status = ? AND opc_steps.workstation_id = ?
        ORDER BY order_steps.order_id, opc_steps.step_no
        """,
        (STATUS_ACTIVE, workstation_id),
    ).fetchall()


def get_drawing_pdf_path(conn: sqlite3.Connection, order_step_id: int) -> str | None:
    """Return the drawing path (relative to drawings/) of an order step's part, or None."""
    row = conn.execute(
        """
        SELECT parts.drawing_pdf_path FROM order_steps
        JOIN opc_steps ON opc_steps.step_id = order_steps.step_id
        JOIN parts ON parts.part_id = opc_steps.part_id
        WHERE order_steps.order_step_id = ?
        """,
        (order_step_id,),
    ).fetchone()
    return row["drawing_pdf_path"] if row else None


def list_multi_ordered_parts(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """Return parts ordered more than once with their order count and total quantity."""
    return conn.execute(
        """
        SELECT parts.code, parts.name,
               COUNT(*) AS order_count,
               SUM(production_orders.quantity) AS total_quantity
        FROM production_orders
        JOIN parts ON parts.part_id = production_orders.part_id
        GROUP BY parts.part_id, parts.code, parts.name
        HAVING COUNT(*) > 1
        ORDER BY order_count DESC, parts.code
        """
    ).fetchall()


def list_completed_orders(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """Return completed orders with their delivered quantity, newest completion first.

    delivered_qty is the minimum output_qty across leaf steps.
    It represents an upper bound on complete units and is never stored.

    How it works:
        Think of two nested loops:
        1. The outer loop selects each step of the current order.
        2. The inner loop checks all steps to find whether any step has the current step as its parent.
        3. If no child is found, the current step is a leaf step.
        4. MIN(output_qty) then finds the minimum output across all leaf steps.
    """
    return conn.execute(
        """
        SELECT production_orders.order_id, parts.code, parts.name AS part_name,
               production_orders.quantity, production_orders.completed_at,
               (
                   -- Calculate the minimum output among leaf steps of this order.
                   SELECT MIN(order_steps.output_qty)
                   FROM order_steps
                   JOIN opc_steps AS current_step
                   ON current_step.step_id = order_steps.step_id
                   WHERE order_steps.order_id = production_orders.order_id
                     -- A leaf step is a step that has no children.
                     -- Check whether another step references the current step as its parent.
                     -- NOT EXISTS keeps only steps for which no child is found.
                     AND NOT EXISTS (
                         SELECT 1
                         FROM opc_steps AS child
                         WHERE child.parent_step_id = current_step.step_id
                     )
               ) AS delivered_qty
        FROM production_orders
        JOIN parts ON parts.part_id = production_orders.part_id
        WHERE production_orders.completed_at IS NOT NULL

        -- Show the most recently completed orders first.
        ORDER BY production_orders.completed_at DESC, production_orders.order_id DESC
        """
    ).fetchall()


def list_order_trace(conn: sqlite3.Connection, order_id: int) -> list[sqlite3.Row]:
    """Return every step of one order in step order, with scrap and the previous step."""
    return conn.execute(
        """
        SELECT opc_steps.step_no, workstations.name AS workstation_name,
               opc_steps.description,
               -- Self JOIN: parent_step_id stores the parent's ID, not its step_no.
               -- Join opc_steps again to retrieve the parent's step_no as previous_step_no.
               
               -- What if we used parent_step_id as previous_step_no instead of using a self JOIN?
               -- In tests/test_order_trace.py, test_tree_trace_shows_the_shared_previous_step would fail:
               -- it would return [None, 5, 6, 6] instead of [None, 1, 2, 2],
               -- because parent_step_id contains internal IDs, not step numbers.   
               parent.step_no AS previous_step_no,
               order_steps.status,
               operators.first_name, operators.last_name,
               order_steps.input_qty, order_steps.output_qty,
               order_steps.input_qty - order_steps.output_qty AS scrap_qty,
               order_steps.started_at, order_steps.finished_at
        FROM order_steps
        JOIN opc_steps ON opc_steps.step_id = order_steps.step_id
        JOIN workstations ON workstations.workstation_id = opc_steps.workstation_id
        LEFT JOIN opc_steps AS parent ON parent.step_id = opc_steps.parent_step_id
        LEFT JOIN operators ON operators.operator_id = order_steps.operator_id
        WHERE order_steps.order_id = ?
        ORDER BY opc_steps.step_no
        """,
        (order_id,),
    ).fetchall()
