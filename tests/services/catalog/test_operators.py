"""Tests of create_operator and update_operator: the (first name, last name) pair is unique."""

import pytest

from production_tracker import db, services


def _full_names(conn):
    return [(op["first_name"], op["last_name"]) for op in db.list_operators(conn)]


def _operator_id(conn, first_name, last_name):
    return next(
        op["user_id"]
        for op in db.list_operators(conn)
        if (op["first_name"], op["last_name"]) == (first_name, last_name)
    )


def test_create_operator_saves_stripped_names_and_returns_its_id(conn):
    operator_id = services.create_operator(conn, "  یاسر ", " کاظمی  ")

    row = conn.execute(
        "SELECT first_name, last_name FROM users WHERE user_id = ?",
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


# ---------------------------------------------------------------- update_operator


def test_update_operator_saves_the_stripped_names(seeded):
    operator_id = _operator_id(seeded, "رضا", "احمدی")

    services.update_operator(seeded, operator_id, "  یاسر ", " کاظمی  ")

    row = seeded.execute(
        "SELECT first_name, last_name FROM users WHERE user_id = ?",
        (operator_id,),
    ).fetchone()
    assert (row["first_name"], row["last_name"]) == ("یاسر", "کاظمی")


def test_update_does_not_touch_other_operators(seeded):
    before = set(_full_names(seeded)) - {("رضا", "احمدی")}

    services.update_operator(
        seeded, _operator_id(seeded, "رضا", "احمدی"), "یاسر", "کاظمی"
    )

    assert set(_full_names(seeded)) - {("یاسر", "کاظمی")} == before


def test_update_unknown_operator_is_rejected(seeded):
    with pytest.raises(services.ValidationError):
        services.update_operator(seeded, 999, "یاسر", "کاظمی")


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
def test_update_with_an_empty_name_part_is_rejected(seeded, first_name, last_name):
    operator_id = _operator_id(seeded, "رضا", "احمدی")

    with pytest.raises(services.ValidationError):
        services.update_operator(seeded, operator_id, first_name, last_name)

    assert ("رضا", "احمدی") in _full_names(seeded)


def test_update_to_another_operators_full_name_is_rejected(seeded):
    operator_id = _operator_id(seeded, "رضا", "احمدی")

    with pytest.raises(services.ValidationError):
        services.update_operator(seeded, operator_id, "مریم", "کریمی")

    assert ("رضا", "احمدی") in _full_names(seeded)
    assert _full_names(seeded).count(("مریم", "کریمی")) == 1


def test_update_to_another_operators_name_with_arabic_letters_is_rejected(conn):
    services.create_operator(conn, "یاسر", "کاظمی")
    operator_id = services.create_operator(conn, "رضا", "احمدی")

    with pytest.raises(services.ValidationError):
        services.update_operator(conn, operator_id, "ياسر", "كاظمی")  # Arabic ي and ك

    assert ("رضا", "احمدی") in _full_names(conn)


def test_update_with_the_same_full_name_is_accepted(seeded):
    operator_id = _operator_id(seeded, "رضا", "احمدی")

    services.update_operator(seeded, operator_id, "رضا", "احمدی")

    assert _full_names(seeded).count(("رضا", "احمدی")) == 1


def test_update_can_change_only_the_last_name(seeded):
    operator_id = _operator_id(seeded, "رضا", "احمدی")

    services.update_operator(seeded, operator_id, "رضا", "کاظمی")

    assert ("رضا", "کاظمی") in _full_names(seeded)
    assert ("رضا", "احمدی") not in _full_names(seeded)


def test_update_can_fix_arabic_letters_in_its_own_name(conn):
    operator_id = services.create_operator(conn, "ياسر", "كاظمی")  # Arabic ي and ك

    services.update_operator(conn, operator_id, "یاسر", "کاظمی")

    assert _full_names(conn) == [("یاسر", "کاظمی")]


# ---------------------------------------------------------------- password hash


def test_the_password_hash_never_leaves_the_core(seeded):
    seeded.execute(
        "UPDATE users SET username = 'reza', password_hash = 'secret' WHERE user_id = 1"
    )

    rows = services.list_operators(seeded)

    assert all(set(row) == {"user_id", "first_name", "last_name"} for row in rows)
    assert "secret" not in str(rows)


# ---------------------------------------------------------------- create with a login


def test_operator_created_with_a_login_can_log_in(seeded):
    operator_id = services.create_operator(seeded, "یاسر", "کاظمی", " yaser ", "pw")

    assert services.authenticate(seeded, "yaser", "pw")["user_id"] == operator_id


@pytest.mark.parametrize(
    ("username", "password"), [("yaser", None), (None, "pw"), ("  ", "pw")]
)
def test_half_a_login_saves_nothing(seeded, username, password):
    before = _full_names(seeded)

    with pytest.raises(services.ValidationError):
        services.create_operator(seeded, "یاسر", "کاظمی", username, password)

    assert _full_names(seeded) == before


def test_taken_username_saves_nothing(seeded):
    services.set_operator_login(seeded, 1, "reza", "pw")
    before = _full_names(seeded)

    with pytest.raises(services.ValidationError, match="نام کاربری"):
        services.create_operator(seeded, "یاسر", "کاظمی", "reza", "pw")

    assert _full_names(seeded) == before


# ---------------------------------------------------------------- create with workstations


def _station_ids(conn, operator_id):
    rows = services.list_operator_workstations(conn, operator_id)
    return {row["workstation_id"] for row in rows}


def test_operator_is_created_with_the_chosen_workstations(seeded):
    operator_id = services.create_operator(
        seeded, "یاسر", "کاظمی", "yaser", "pw", [1, 3]
    )

    assert _station_ids(seeded, operator_id) == {1, 3}


@pytest.mark.parametrize("workstation_ids", [[999], [True], ["1"], [2, 2], (1,)])
def test_bad_workstation_list_saves_nothing(seeded, workstation_ids):
    before = _full_names(seeded)

    with pytest.raises(services.ValidationError, match="ایستگاه"):
        services.create_operator(
            seeded, "یاسر", "کاظمی", workstation_ids=workstation_ids
        )

    assert _full_names(seeded) == before


def test_failed_station_insert_saves_no_operator(seeded, monkeypatch):
    before = _full_names(seeded)

    def failing(*args):
        raise RuntimeError("simulated failure")

    monkeypatch.setattr(db, "insert_user_workstation", failing)

    with pytest.raises(RuntimeError):
        services.create_operator(seeded, "یاسر", "کاظمی", workstation_ids=[1])

    assert _full_names(seeded) == before
