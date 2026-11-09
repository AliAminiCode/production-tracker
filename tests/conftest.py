import pytest

from production_tracker import db


@pytest.fixture
def conn():
    """Fresh in-memory database with the schema applied, closed after each test."""
    connection = db.connect(":memory:")
    db.create_schema(connection)
    yield connection
    connection.close()
