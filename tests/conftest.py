"""Shared fixtures: an empty in-memory database (conn) and one with sample definitions (seeded)."""

import pytest

from production_tracker import db, seed


@pytest.fixture
def conn():
    """Fresh in-memory database with the schema applied, closed after each test."""
    connection = db.connect(":memory:")
    db.create_schema(connection)
    yield connection
    connection.close()


@pytest.fixture
def seeded(conn):
    """Connection with the sample definitions committed (two parts, five workstations)."""
    with conn:
        seed.populate_definitions(conn)
    return conn
