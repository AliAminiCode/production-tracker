"""Database access layer: the only module that talks to SQLite."""

import sqlite3
from pathlib import Path


def connect(db_path: Path | str) -> sqlite3.Connection:
    """Open a connection with rows as dict-like objects and foreign keys enforced."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    # SQLite ignores foreign keys unless this is enabled on every connection
    conn.execute("PRAGMA foreign_keys = ON")
    return conn
