import pytest

from production_tracker import db, services


def _names(conn):
    return [w["name"] for w in db.list_workstations(conn)]


def test_create_workstation_saves_the_name_and_returns_its_id(conn):
    workstation_id = services.create_workstation(conn, "  لیزر  ")

    row = conn.execute(
        "SELECT name FROM workstations WHERE workstation_id = ?", (workstation_id,)
    ).fetchone()
    assert row["name"] == "لیزر"


@pytest.mark.parametrize("name", ["", "   ", None])
def test_empty_name_is_rejected(conn, name):
    with pytest.raises(services.ValidationError):
        services.create_workstation(conn, name)

    assert _names(conn) == []


def test_duplicate_name_is_rejected(seeded):
    with pytest.raises(services.ValidationError):
        services.create_workstation(seeded, "برش")

    assert _names(seeded).count("برش") == 1


def test_duplicate_with_extra_spaces_is_rejected(seeded):
    with pytest.raises(services.ValidationError):
        services.create_workstation(seeded, "  برش ")


def test_duplicate_with_arabic_letters_is_rejected(conn):
    services.create_workstation(conn, "پولیش کاری")

    with pytest.raises(services.ValidationError):
        services.create_workstation(conn, "پولیش كاري")  # Arabic ك and ي

    assert len(_names(conn)) == 1


def test_different_name_is_accepted(seeded):
    services.create_workstation(seeded, "بسته‌بندی")

    assert "بسته‌بندی" in _names(seeded)
