import pytest

from production_tracker import db, services


def _full_names(conn):
    return [(op["first_name"], op["last_name"]) for op in db.list_operators(conn)]


def test_create_operator_saves_stripped_names_and_returns_its_id(conn):
    operator_id = services.create_operator(conn, "  یاسر ", " کاظمی  ")

    row = conn.execute(
        "SELECT first_name, last_name FROM operators WHERE operator_id = ?",
        (operator_id,),
    ).fetchone()
    assert (row["first_name"], row["last_name"]) == ("یاسر", "کاظمی")


@pytest.mark.parametrize(
    ("first_name", "last_name"),
    [
        ("", "کاظمی"),
        ("   ", "کاظمی"),
        (None, "کاظمی"),
        ("یاسر", ""),
        ("یاسر", "   "),
        ("یاسر", None),
    ],
)
def test_empty_name_part_is_rejected(conn, first_name, last_name):
    with pytest.raises(services.ValidationError):
        services.create_operator(conn, first_name, last_name)

    assert _full_names(conn) == []


def test_duplicate_full_name_is_rejected(seeded):
    with pytest.raises(services.ValidationError):
        services.create_operator(seeded, "رضا", "احمدی")

    assert _full_names(seeded).count(("رضا", "احمدی")) == 1


def test_duplicate_with_extra_spaces_is_rejected(seeded):
    with pytest.raises(services.ValidationError):
        services.create_operator(seeded, "  رضا ", " احمدی  ")


def test_duplicate_with_arabic_letters_is_rejected(conn):
    services.create_operator(conn, "یاسر", "کاظمی")

    with pytest.raises(services.ValidationError):
        services.create_operator(conn, "ياسر", "كاظمی")  # Arabic ي and ك

    assert len(_full_names(conn)) == 1


def test_same_first_name_with_a_different_last_name_is_accepted(seeded):
    services.create_operator(seeded, "رضا", "کاظمی")

    assert ("رضا", "کاظمی") in _full_names(seeded)


def test_same_last_name_with_a_different_first_name_is_accepted(seeded):
    services.create_operator(seeded, "یاسر", "احمدی")

    assert ("یاسر", "احمدی") in _full_names(seeded)
