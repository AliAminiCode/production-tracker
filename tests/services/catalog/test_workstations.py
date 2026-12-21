"""Tests of create_workstation and update_workstation: empty, duplicate and normalized names."""

import pytest

from production_tracker import db, services


def _names(conn):
    return [w["name"] for w in db.list_workstations(conn)]


def _station_id(conn, name):
    return next(
        w["workstation_id"] for w in db.list_workstations(conn) if w["name"] == name
    )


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


# ---------------------------------------------------------------- update_workstation


def test_update_workstation_saves_the_stripped_name(seeded):
    station_id = _station_id(seeded, "برش")

    services.update_workstation(seeded, station_id, "  برش لیزری ")

    row = seeded.execute(
        "SELECT name FROM workstations WHERE workstation_id = ?", (station_id,)
    ).fetchone()
    assert row["name"] == "برش لیزری"


def test_update_does_not_touch_other_workstations(seeded):
    before = set(_names(seeded)) - {"برش"}

    services.update_workstation(seeded, _station_id(seeded, "برش"), "برش لیزری")

    assert set(_names(seeded)) - {"برش لیزری"} == before


def test_update_unknown_workstation_is_rejected(seeded):
    with pytest.raises(services.ValidationError):
        services.update_workstation(seeded, 999, "لیزر")


@pytest.mark.parametrize("name", ["", "   ", None])
def test_update_with_empty_name_is_rejected(seeded, name):
    station_id = _station_id(seeded, "برش")

    with pytest.raises(services.ValidationError):
        services.update_workstation(seeded, station_id, name)

    assert "برش" in _names(seeded)


def test_update_to_another_stations_name_is_rejected(seeded):
    station_id = _station_id(seeded, "برش")

    with pytest.raises(services.ValidationError):
        services.update_workstation(seeded, station_id, "پولیش")

    assert "برش" in _names(seeded)
    assert _names(seeded).count("پولیش") == 1


def test_update_to_another_stations_name_with_arabic_letters_is_rejected(conn):
    services.create_workstation(conn, "پولیش کاری")
    station_id = services.create_workstation(conn, "برش")

    with pytest.raises(services.ValidationError):
        services.update_workstation(conn, station_id, "پولیش كاري")  # Arabic ك and ي

    assert "برش" in _names(conn)


def test_update_with_the_same_name_is_accepted(seeded):
    station_id = _station_id(seeded, "برش")

    services.update_workstation(seeded, station_id, "برش")

    assert _names(seeded).count("برش") == 1


def test_update_can_fix_arabic_letters_in_its_own_name(conn):
    station_id = services.create_workstation(conn, "پولیش كاري")  # Arabic ك and ي

    services.update_workstation(conn, station_id, "پولیش کاری")

    assert _names(conn) == ["پولیش کاری"]
