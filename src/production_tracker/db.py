"""Database access layer: the only module that talks to SQLite."""

import sqlite3
from pathlib import Path

SCHEMA_PATH = Path(__file__).with_name("schema.sql")
STATUS_LOCKED = "locked"
STATUS_ACTIVE = "active"
STATUS_DONE = "done"


def connect(db_path: Path | str) -> sqlite3.Connection:
    """Open a connection with rows as dict-like objects and foreign keys enforced."""
    # Flet runs event handlers in worker threads, so the connection must be shareable.
    # Safe here: one local user, and handlers never run at the same time.
    conn = sqlite3.connect(db_path, check_same_thread=False)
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


def update_workstation(conn: sqlite3.Connection, workstation_id: int, name: str) -> int:
    """Change a workstation's name; return rows changed (0 if the id is unknown)."""
    cursor = conn.execute(
        "UPDATE workstations SET name = ? WHERE workstation_id = ?",
        (name, workstation_id),
    )
    return cursor.rowcount


def insert_operator(
    conn: sqlite3.Connection,
    first_name: str,
    last_name: str,
    username: str | None = None,
    password_hash: str | None = None,
) -> int:
    """Insert an operator, with or without a login, and return its new id."""
    cursor = conn.execute(
        "INSERT INTO users (first_name, last_name, username, password_hash) "
        "VALUES (?, ?, ?, ?)",
        (first_name, last_name, username, password_hash),
    )
    return cursor.lastrowid


def update_operator(
    conn: sqlite3.Connection, operator_id: int, first_name: str, last_name: str
) -> int:
    """Change an operator's names; return rows changed (0 if the id is unknown)."""
    cursor = conn.execute(
        "UPDATE users SET first_name = ?, last_name = ? WHERE user_id = ?",
        (first_name, last_name, operator_id),
    )
    return cursor.rowcount


def insert_part(
    conn: sqlite3.Connection, code: str, name: str, drawing_pdf_path: str
) -> int:
    """Insert a part and return its new id. The PDF path is relative to drawings/."""
    cursor = conn.execute(
        "INSERT INTO parts (code, name, drawing_pdf_path) VALUES (?, ?, ?)",
        (code, name, drawing_pdf_path),
    )
    return cursor.lastrowid


def update_part(
    conn: sqlite3.Connection, part_id: int, code: str, name: str, drawing_pdf_path: str
) -> int:
    """Change a part's fields; return rows changed (0 if the id is unknown)."""
    cursor = conn.execute(
        "UPDATE parts SET code = ?, name = ?, drawing_pdf_path = ? WHERE part_id = ?",
        (code, name, drawing_pdf_path, part_id),
    )
    return cursor.rowcount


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
    # Explicit columns: the password hash must never leave the db layer
    return conn.execute(
        "SELECT user_id, first_name, last_name FROM users "
        "WHERE role = 'operator' ORDER BY last_name, first_name"
    ).fetchall()


def list_user_names(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """Return the id and names of every user, whatever the role."""
    return conn.execute(
        "SELECT user_id, first_name, last_name FROM users ORDER BY user_id"
    ).fetchall()


def has_admin(conn: sqlite3.Connection) -> bool:
    """True if an admin already exists."""
    row = conn.execute("SELECT 1 FROM users WHERE role = 'admin'").fetchone()
    return row is not None


def username_exists(
    conn: sqlite3.Connection, username: str, except_user_id: int | None = None
) -> bool:
    """True if any user, active or not, has this username (one user can be skipped)."""
    # "IS NOT NULL" is true for every row, so None skips nobody
    row = conn.execute(
        "SELECT 1 FROM users WHERE username = ? AND user_id IS NOT ?",
        (username, except_user_id),
    ).fetchone()
    return row is not None


def update_operator_login(
    conn: sqlite3.Connection, operator_id: int, username: str, password_hash: str
) -> int:
    """Set an operator's username and password hash; return rows changed."""
    cursor = conn.execute(
        "UPDATE users SET username = ?, password_hash = ? "
        "WHERE user_id = ? AND role = 'operator'",
        (username, password_hash, operator_id),
    )
    return cursor.rowcount


def clear_operator_login(conn: sqlite3.Connection, operator_id: int) -> int:
    """Empty an operator's username and password hash; return rows changed."""
    cursor = conn.execute(
        "UPDATE users SET username = NULL, password_hash = NULL "
        "WHERE user_id = ? AND role = 'operator'",
        (operator_id,),
    )
    return cursor.rowcount


def list_operator_logins(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """Return the id and username of every operator who has a login."""
    return conn.execute(
        "SELECT user_id, username FROM users "
        "WHERE role = 'operator' AND username IS NOT NULL ORDER BY user_id"
    ).fetchall()


def delete_user_workstations(conn: sqlite3.Connection, user_id: int) -> int:
    """Remove every allowed workstation of one user; return rows removed.

    The only delete in this module: these rows are current permissions, not history.
    """
    cursor = conn.execute("DELETE FROM user_workstations WHERE user_id = ?", (user_id,))
    return cursor.rowcount


def insert_user_workstation(
    conn: sqlite3.Connection, user_id: int, workstation_id: int
) -> None:
    """Allow one user to work at one workstation."""
    conn.execute(
        "INSERT INTO user_workstations (user_id, workstation_id) VALUES (?, ?)",
        (user_id, workstation_id),
    )


def has_user_workstation(
    conn: sqlite3.Connection, user_id: int, workstation_id: int
) -> bool:
    """True if this user is allowed to work at this workstation."""
    row = conn.execute(
        "SELECT 1 FROM user_workstations WHERE user_id = ? AND workstation_id = ?",
        (user_id, workstation_id),
    ).fetchone()
    return row is not None


def list_user_workstations(conn: sqlite3.Connection, user_id: int) -> list[sqlite3.Row]:
    """Return the allowed workstations of one user ordered by name."""
    return conn.execute(
        "SELECT workstations.* FROM workstations "
        "JOIN user_workstations "
        "ON user_workstations.workstation_id = workstations.workstation_id "
        "WHERE user_workstations.user_id = ? ORDER BY workstations.name",
        (user_id,),
    ).fetchall()


def get_order_step_workstation_id(
    conn: sqlite3.Connection, order_step_id: int
) -> int | None:
    """Return the workstation of an order step, or None if the step does not exist."""
    row = conn.execute(
        "SELECT opc_steps.workstation_id FROM order_steps "
        "JOIN opc_steps ON opc_steps.step_id = order_steps.step_id "
        "WHERE order_steps.order_step_id = ?",
        (order_step_id,),
    ).fetchone()
    return row["workstation_id"] if row else None


def insert_admin(
    conn: sqlite3.Connection,
    first_name: str,
    last_name: str,
    username: str,
    password_hash: str,
) -> int:
    """Insert the admin user and return its new id."""
    cursor = conn.execute(
        "INSERT INTO users (first_name, last_name, username, password_hash, role) "
        "VALUES (?, ?, ?, ?, 'admin')",
        (first_name, last_name, username, password_hash),
    )
    return cursor.lastrowid


def get_user_for_login(conn: sqlite3.Connection, username: str) -> sqlite3.Row | None:
    """Return the active user with this username, with the password hash, or None.

    The only query that reads password_hash; it is used by services for login and
    its row must never reach the UI.
    """
    return conn.execute(
        "SELECT user_id, first_name, last_name, role, password_hash "
        "FROM users WHERE username = ? AND is_active = 1",
        (username,),
    ).fetchone()


def insert_session(
    conn: sqlite3.Connection,
    user_id: int,
    token_hash: str,
    created_at: str,
    expires_at: str,
) -> int:
    """Insert a login session and return its new id."""
    cursor = conn.execute(
        "INSERT INTO sessions (user_id, token_hash, created_at, expires_at) "
        "VALUES (?, ?, ?, ?)",
        (user_id, token_hash, created_at, expires_at),
    )
    return cursor.lastrowid


def get_session_user(conn: sqlite3.Connection, token_hash: str) -> sqlite3.Row | None:
    """Return the user of a session that is not revoked and whose user is active.

    The expiry time is returned too, so services can compare it with the clock.
    """
    return conn.execute(
        "SELECT users.user_id, users.first_name, users.last_name, users.role, "
        "sessions.expires_at "
        "FROM sessions JOIN users ON users.user_id = sessions.user_id "
        "WHERE sessions.token_hash = ? AND sessions.revoked_at IS NULL "
        "AND users.is_active = 1",
        (token_hash,),
    ).fetchone()


def revoke_session(conn: sqlite3.Connection, token_hash: str, revoked_at: str) -> int:
    """End a session; return rows changed (0 if unknown or already revoked).

    The row is kept (sessions are never deleted); revoked_at makes it invalid.
    """
    cursor = conn.execute(
        "UPDATE sessions SET revoked_at = ? "
        "WHERE token_hash = ? AND revoked_at IS NULL",
        (revoked_at, token_hash),
    )
    return cursor.rowcount


def revoke_user_sessions(
    conn: sqlite3.Connection, user_id: int, revoked_at: str
) -> int:
    """End every open session of one user; return rows changed."""
    cursor = conn.execute(
        "UPDATE sessions SET revoked_at = ? WHERE user_id = ? AND revoked_at IS NULL",
        (revoked_at, user_id),
    )
    return cursor.rowcount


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
    """Return one order step with its order and parent details.

    Adds the order's ordered_at and quantity, and the parent step's finished_at and
    output_qty. The parent values are NULL for the root step.
    """
    return conn.execute(
        """
        SELECT order_steps.*, production_orders.ordered_at,
               production_orders.quantity AS order_quantity,
               parent_order_step.finished_at AS parent_finished_at,
               parent_order_step.output_qty AS parent_output_qty
        FROM order_steps
        JOIN production_orders ON production_orders.order_id = order_steps.order_id
        JOIN opc_steps ON opc_steps.step_id = order_steps.step_id
        -- The parent's execution row in the same order (none for the root step).
        LEFT JOIN order_steps AS parent_order_step
               ON parent_order_step.order_id = order_steps.order_id
              AND parent_order_step.step_id = opc_steps.parent_step_id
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
    """Return the active steps of one workstation with order and part details.

    expected_input_qty is the parent step's output (the order quantity for the root).
    """
    return conn.execute(
        """
        SELECT order_steps.order_step_id, order_steps.order_id,
               parts.code, parts.name AS part_name,
               production_orders.quantity,
               -- Input of this step: the output of its parent step in the same order.
               -- The root step has no parent, so it takes the order quantity.
               COALESCE(parent_order_step.output_qty, production_orders.quantity)
                   AS expected_input_qty,
               opc_steps.step_no, opc_steps.description
        FROM order_steps
        JOIN opc_steps ON opc_steps.step_id = order_steps.step_id
        JOIN production_orders ON production_orders.order_id = order_steps.order_id
        JOIN parts ON parts.part_id = opc_steps.part_id
        LEFT JOIN order_steps AS parent_order_step
               ON parent_order_step.order_id = order_steps.order_id
              AND parent_order_step.step_id = opc_steps.parent_step_id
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

    delivered_qty is the minimum output_qty over the leaf steps (steps with no children).
    It is an upper bound on complete units and is never stored.
    """
    return conn.execute(
        """
        SELECT production_orders.order_id, parts.code, parts.name AS part_name,
               production_orders.quantity, production_orders.completed_at,
               (
                   SELECT MIN(order_steps.output_qty)
                   FROM order_steps
                   JOIN opc_steps AS current_step
                   ON current_step.step_id = order_steps.step_id
                   WHERE order_steps.order_id = production_orders.order_id
                     -- Leaf steps only: no other step has this step as its parent.
                     AND NOT EXISTS (
                         SELECT 1
                         FROM opc_steps AS child
                         WHERE child.parent_step_id = current_step.step_id
                     )
               ) AS delivered_qty
        FROM production_orders
        JOIN parts ON parts.part_id = production_orders.part_id
        WHERE production_orders.completed_at IS NOT NULL
        ORDER BY production_orders.completed_at DESC, production_orders.order_id DESC
        """
    ).fetchall()


def list_order_trace(conn: sqlite3.Connection, order_id: int) -> list[sqlite3.Row]:
    """Return every step of one order in step order, with scrap and the previous step."""
    return conn.execute(
        """
        SELECT opc_steps.step_no, workstations.name AS workstation_name,
               opc_steps.description,
               -- Self JOIN: parent_step_id is an internal id, so join again for the parent's step_no.
               parent.step_no AS previous_step_no,
               order_steps.status,
               users.first_name, users.last_name,
               order_steps.input_qty, order_steps.output_qty,
               order_steps.input_qty - order_steps.output_qty AS scrap_qty,
               order_steps.started_at, order_steps.finished_at
        FROM order_steps
        JOIN opc_steps ON opc_steps.step_id = order_steps.step_id
        JOIN workstations ON workstations.workstation_id = opc_steps.workstation_id
        LEFT JOIN opc_steps AS parent ON parent.step_id = opc_steps.parent_step_id
        LEFT JOIN users ON users.user_id = order_steps.operator_id
        WHERE order_steps.order_id = ?
        ORDER BY opc_steps.step_no
        """,
        (order_id,),
    ).fetchall()


def list_in_progress_steps(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """Return every active step with its order and how far the order has come.

    One row per active step: parallel branches are active at the same time, so one
    order can appear twice. An order with no active step (all done) never appears.
    """
    return conn.execute(
        """
        SELECT production_orders.order_id, parts.code, parts.name AS part_name,
               production_orders.quantity, production_orders.ordered_at,
               opc_steps.step_no, workstations.name AS workstation_name,
               opc_steps.description,
               -- Progress of the whole order, counted on its own execution rows.
               (SELECT COUNT(*) FROM order_steps AS sibling
                WHERE sibling.order_id = order_steps.order_id
                  AND sibling.status = ?) AS done_steps,
               (SELECT COUNT(*) FROM order_steps AS sibling
                WHERE sibling.order_id = order_steps.order_id) AS total_steps
        FROM order_steps
        JOIN opc_steps ON opc_steps.step_id = order_steps.step_id
        JOIN production_orders ON production_orders.order_id = order_steps.order_id
        JOIN parts ON parts.part_id = production_orders.part_id
        JOIN workstations ON workstations.workstation_id = opc_steps.workstation_id
        WHERE order_steps.status = ?
        ORDER BY production_orders.order_id, opc_steps.step_no
        """,
        (STATUS_DONE, STATUS_ACTIVE),
    ).fetchall()
