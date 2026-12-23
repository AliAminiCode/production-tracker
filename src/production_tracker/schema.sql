-- Definition tables: the fixed manufacturing template

CREATE TABLE workstations (
    workstation_id INTEGER PRIMARY KEY AUTOINCREMENT,
    name           TEXT NOT NULL UNIQUE
);

CREATE TABLE parts (
    part_id          INTEGER PRIMARY KEY AUTOINCREMENT,
    code             TEXT NOT NULL UNIQUE,
    name             TEXT NOT NULL,
    drawing_pdf_path TEXT NOT NULL  -- relative to the drawings/ folder
);

-- Everyone who works in the system. A user with no username and password is an
-- operator who cannot log in (an admin records steps for them).
CREATE TABLE users (
    user_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    first_name    TEXT NOT NULL,
    last_name     TEXT NOT NULL,
    username      TEXT UNIQUE,  -- NULL = cannot log in
    password_hash TEXT,         -- NULL = cannot log in
    role          TEXT NOT NULL DEFAULT 'operator'
                  CHECK (role IN ('admin', 'operator', 'customer')),
    is_active     INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    UNIQUE (first_name, last_name)
);

-- At most one admin
CREATE UNIQUE INDEX uq_users_one_admin ON users (role) WHERE role = 'admin';

-- Logins. The database keeps only a hash of the token, never the token itself.
-- A session is over when it expires or when revoked_at is set (rows are never deleted).
CREATE TABLE sessions (
    session_id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL REFERENCES users (user_id) ON DELETE RESTRICT,
    token_hash TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL,  -- 'YYYY-MM-DD HH:MM:SS', local time
    expires_at TEXT NOT NULL,
    revoked_at TEXT            -- NULL = still valid until expires_at
);

-- The workstations each operator is allowed to work at (set by the admin). It holds
-- only the current permission, not history: a new list replaces the old rows.
CREATE TABLE user_workstations (
    user_id        INTEGER NOT NULL REFERENCES users (user_id) ON DELETE RESTRICT,
    workstation_id INTEGER NOT NULL REFERENCES workstations (workstation_id) ON DELETE RESTRICT,
    UNIQUE (user_id, workstation_id)
);

CREATE TABLE opc_steps (
    step_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    part_id        INTEGER NOT NULL REFERENCES parts (part_id) ON DELETE RESTRICT,
    workstation_id INTEGER NOT NULL REFERENCES workstations (workstation_id) ON DELETE RESTRICT,
    parent_step_id INTEGER REFERENCES opc_steps (step_id) ON DELETE RESTRICT,  -- NULL = root step
    step_no        INTEGER NOT NULL,
    description    TEXT NOT NULL,
    UNIQUE (part_id, step_no)
);

-- Each part has exactly one root step
CREATE UNIQUE INDEX uq_opc_steps_one_root_per_part
    ON opc_steps (part_id) WHERE parent_step_id IS NULL;
CREATE INDEX idx_opc_steps_workstation ON opc_steps (workstation_id);

-- Execution tables: data of each production order

CREATE TABLE production_orders (
    order_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    part_id      INTEGER NOT NULL REFERENCES parts (part_id) ON DELETE RESTRICT,
    quantity     INTEGER NOT NULL CHECK (quantity > 0),
    ordered_at   TEXT NOT NULL,  -- 'YYYY-MM-DD HH:MM:SS', local time
    completed_at TEXT            -- NULL until the last step is done (copy of its finished_at)
);

CREATE INDEX idx_production_orders_part ON production_orders (part_id);

CREATE TABLE order_steps (
    order_step_id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id      INTEGER NOT NULL REFERENCES production_orders (order_id) ON DELETE CASCADE,
    step_id       INTEGER NOT NULL REFERENCES opc_steps (step_id) ON DELETE RESTRICT,
    status        TEXT NOT NULL CHECK (status IN ('locked', 'active', 'done')),
    input_qty     INTEGER CHECK (input_qty > 0),
    output_qty    INTEGER CHECK (output_qty >= 0),  -- input_qty - output_qty = scrap
    started_at    TEXT,
    finished_at   TEXT,
    operator_id   INTEGER REFERENCES users (user_id) ON DELETE RESTRICT,
    UNIQUE (order_id, step_id),
    CHECK (output_qty <= input_qty),
    CHECK (finished_at >= started_at),
    -- A finished step must carry all its recorded values
    CHECK (
        status <> 'done'
        OR (input_qty IS NOT NULL AND output_qty IS NOT NULL
            AND started_at IS NOT NULL AND finished_at IS NOT NULL
            AND operator_id IS NOT NULL)
    )
);

CREATE INDEX idx_order_steps_status ON order_steps (status);