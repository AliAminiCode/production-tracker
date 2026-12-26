"""Tests of the login accounts: authenticate, create_admin, login and
set_operator_login and set_operator_workstations.
"""

import pytest

from production_tracker import db, services

PASSWORD = "pw-123-رمز"


def _add_login(conn, user_id=1, username="reza", password=PASSWORD, **columns):
    """Give an existing user a username and password; extra columns can break it."""
    conn.execute(
        "UPDATE users SET username = ?, password_hash = ? WHERE user_id = ?",
        (
            username,
            None if password is None else services.hash_password(password),
            user_id,
        ),
    )
    for name, value in columns.items():
        conn.execute(f"UPDATE users SET {name} = ? WHERE user_id = ?", (value, user_id))


def test_correct_login_returns_the_user_without_the_hash(seeded):
    _add_login(seeded)

    user = services.authenticate(seeded, "reza", PASSWORD)

    assert set(user) == {"user_id", "first_name", "last_name", "role"}
    assert (user["user_id"], user["role"]) == (1, "operator")
    assert "scrypt" not in str(user)


def test_role_of_the_user_is_returned(seeded):
    _add_login(seeded, role="admin")

    assert services.authenticate(seeded, "reza", PASSWORD)["role"] == "admin"


def test_username_is_stripped(seeded):
    _add_login(seeded)

    assert services.authenticate(seeded, "  reza ", PASSWORD)["user_id"] == 1


def test_wrong_password_is_rejected(seeded):
    _add_login(seeded)

    with pytest.raises(services.ValidationError, match="رمز عبور"):
        services.authenticate(seeded, "reza", PASSWORD + "x")


def test_unknown_username_is_rejected_with_the_same_message(seeded):
    _add_login(seeded)

    with pytest.raises(services.ValidationError) as unknown:
        services.authenticate(seeded, "nobody", PASSWORD)
    with pytest.raises(services.ValidationError) as wrong:
        services.authenticate(seeded, "reza", "wrong")

    assert str(unknown.value) == str(wrong.value)


def test_user_without_a_password_cannot_log_in(seeded):
    _add_login(seeded, password=None)

    with pytest.raises(services.ValidationError):
        services.authenticate(seeded, "reza", PASSWORD)


def test_inactive_user_is_rejected_even_with_the_right_password(seeded):
    _add_login(seeded, is_active=0)

    with pytest.raises(services.ValidationError):
        services.authenticate(seeded, "reza", PASSWORD)


def test_username_match_is_exact(seeded):
    _add_login(seeded)

    with pytest.raises(services.ValidationError):
        services.authenticate(seeded, "Reza", PASSWORD)


@pytest.mark.parametrize("username", ["", "   ", None, 5])
def test_empty_or_non_text_username_is_rejected(seeded, username):
    _add_login(seeded)

    with pytest.raises(services.ValidationError):
        services.authenticate(seeded, username, PASSWORD)


@pytest.mark.parametrize("password", ["", None, 5])
def test_empty_or_non_text_password_is_rejected(seeded, password):
    _add_login(seeded)

    with pytest.raises(services.ValidationError):
        services.authenticate(seeded, "reza", password)


# ---------------------------------------------------------------- create_admin


def _create_admin(conn, **changes):
    values = {
        "first_name": "علی",
        "last_name": "مدیر",
        "username": "admin",
        "password": PASSWORD,
    }
    return services.create_admin(conn, **{**values, **changes})


def test_created_admin_can_log_in(seeded):
    admin_id = _create_admin(seeded)

    user = services.authenticate(seeded, "admin", PASSWORD)

    assert (user["user_id"], user["role"]) == (admin_id, "admin")


def test_admin_is_not_listed_as_an_operator(seeded):
    admin_id = _create_admin(seeded)

    assert admin_id not in [op["user_id"] for op in services.list_operators(seeded)]


def test_second_admin_is_rejected(seeded):
    _create_admin(seeded)

    with pytest.raises(services.ValidationError, match="قبلاً ساخته شده"):
        _create_admin(seeded, username="other", last_name="دیگر")


@pytest.mark.parametrize("field", ["first_name", "last_name", "username", "password"])
def test_admin_with_an_empty_field_is_rejected(seeded, field):
    with pytest.raises(services.ValidationError):
        _create_admin(seeded, **{field: ""})


def test_admin_with_an_operators_name_is_rejected(seeded):
    with pytest.raises(services.ValidationError, match="نام خانوادگی"):
        _create_admin(seeded, first_name="رضا", last_name="احمدی")


def test_admin_with_a_taken_username_is_rejected(seeded):
    _add_login(seeded, username="admin")

    with pytest.raises(services.ValidationError, match="نام کاربری"):
        _create_admin(seeded)


def test_operator_cannot_take_the_admins_name(seeded):
    _create_admin(seeded)

    with pytest.raises(services.ValidationError):
        services.create_operator(seeded, "علی", "مدیر")


# ---------------------------------------------------------------- login


def test_login_returns_a_token_of_that_user(seeded):
    _add_login(seeded)

    result = services.login(seeded, "reza", PASSWORD)

    assert services.get_session_user(seeded, result["token"]) == result["user"]


def test_failed_login_creates_no_session(seeded):
    _add_login(seeded)

    with pytest.raises(services.ValidationError, match="رمز عبور"):
        services.login(seeded, "reza", "wrong")

    assert seeded.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 0


# ---------------------------------------------------------------- set_operator_login


def _stored_login(conn, user_id=1):
    row = conn.execute(
        "SELECT username, password_hash FROM users WHERE user_id = ?", (user_id,)
    ).fetchone()
    return tuple(row)


def test_operator_can_log_in_after_getting_a_login(seeded):
    services.set_operator_login(seeded, 1, "  reza ", PASSWORD)

    user = services.authenticate(seeded, "reza", PASSWORD)

    assert (user["user_id"], user["role"]) == (1, "operator")


def test_new_password_replaces_the_old_one_and_keeps_the_username(seeded):
    services.set_operator_login(seeded, 1, "reza", PASSWORD)

    services.set_operator_login(seeded, 1, "reza", "new-pw")

    assert services.authenticate(seeded, "reza", "new-pw")["user_id"] == 1
    with pytest.raises(services.ValidationError):
        services.authenticate(seeded, "reza", PASSWORD)


def test_new_password_ends_only_that_operators_sessions(seeded):
    services.set_operator_login(seeded, 1, "reza", PASSWORD)
    services.set_operator_login(seeded, 2, "maryam", PASSWORD)
    old = services.login(seeded, "reza", PASSWORD)["token"]
    other = services.login(seeded, "maryam", PASSWORD)["token"]

    services.set_operator_login(seeded, 1, "reza", "new-pw")

    with pytest.raises(services.ValidationError):
        services.get_session_user(seeded, old)
    assert services.get_session_user(seeded, other)["user_id"] == 2


def test_username_of_another_user_is_rejected(seeded):
    services.set_operator_login(seeded, 2, "maryam", PASSWORD)

    with pytest.raises(services.ValidationError, match="قبلاً ثبت شده"):
        services.set_operator_login(seeded, 1, "maryam", PASSWORD)

    assert _stored_login(seeded) == (None, None)


@pytest.mark.parametrize(
    ("username", "password", "message"),
    [("  ", PASSWORD, "نام کاربری"), ("reza", "", "رمز عبور")],
)
def test_empty_login_field_is_rejected(seeded, username, password, message):
    with pytest.raises(services.ValidationError, match=message):
        services.set_operator_login(seeded, 1, username, password)

    assert _stored_login(seeded) == (None, None)


@pytest.mark.parametrize("operator_id", [999, True, "1", None])
def test_unknown_operator_cannot_get_a_login(seeded, operator_id):
    with pytest.raises(services.ValidationError, match="وجود ندارد"):
        services.set_operator_login(seeded, operator_id, "reza", PASSWORD)


def test_the_admins_login_cannot_be_changed_here(seeded):
    admin_id = _create_admin(seeded)

    with pytest.raises(services.ValidationError, match="وجود ندارد"):
        services.set_operator_login(seeded, admin_id, "other", "new-pw")

    assert services.authenticate(seeded, "admin", PASSWORD)["user_id"] == admin_id


def test_failed_session_revoke_keeps_the_old_login(seeded, monkeypatch):
    services.set_operator_login(seeded, 1, "reza", PASSWORD)
    before = _stored_login(seeded)

    def failing(*args):
        raise RuntimeError("simulated failure")

    monkeypatch.setattr(db, "revoke_user_sessions", failing)

    with pytest.raises(RuntimeError):
        services.set_operator_login(seeded, 1, "reza2", "new-pw")

    assert _stored_login(seeded) == before


# ---------------------------------------------------------------- set_operator_workstations


def _allowed(conn, user_id=1):
    rows = conn.execute(
        "SELECT workstation_id FROM user_workstations WHERE user_id = ? "
        "ORDER BY workstation_id",
        (user_id,),
    ).fetchall()
    return [row["workstation_id"] for row in rows]


def test_new_list_replaces_the_old_one(seeded):
    services.set_operator_workstations(seeded, 1, [1, 3])

    services.set_operator_workstations(seeded, 1, [1, 4])

    assert _allowed(seeded) == [1, 4]


def test_empty_list_removes_every_workstation(seeded):
    services.set_operator_workstations(seeded, 1, [1, 3])

    services.set_operator_workstations(seeded, 1, [])

    assert _allowed(seeded) == []


def test_other_operators_keep_their_workstations(seeded):
    services.set_operator_workstations(seeded, 2, [2])

    services.set_operator_workstations(seeded, 1, [1])

    assert _allowed(seeded, 2) == [2]


@pytest.mark.parametrize("operator_id", [999, True, "1", None])
def test_workstations_of_an_unknown_operator_are_rejected(seeded, operator_id):
    with pytest.raises(services.ValidationError, match="اپراتور"):
        services.set_operator_workstations(seeded, operator_id, [1])


def test_the_admin_gets_no_workstations(seeded):
    admin_id = _create_admin(seeded)

    with pytest.raises(services.ValidationError, match="اپراتور"):
        services.set_operator_workstations(seeded, admin_id, [1])


@pytest.mark.parametrize(
    ("workstation_ids", "message"),
    [
        ([999], "وجود ندارد"),
        ([True], "وجود ندارد"),
        (["1"], "وجود ندارد"),
        ([2, 2], "فقط یک بار"),
        (None, "معتبر نیست"),
    ],
)
def test_bad_workstation_list_keeps_the_old_one(seeded, workstation_ids, message):
    services.set_operator_workstations(seeded, 1, [1])

    with pytest.raises(services.ValidationError, match=message):
        services.set_operator_workstations(seeded, 1, workstation_ids)

    assert _allowed(seeded) == [1]


def test_failed_insert_keeps_the_old_workstations(seeded, monkeypatch):
    services.set_operator_workstations(seeded, 1, [1, 3])

    def failing(*args):
        raise RuntimeError("simulated failure")

    monkeypatch.setattr(db, "insert_user_workstation", failing)

    with pytest.raises(RuntimeError):
        services.set_operator_workstations(seeded, 1, [2])

    assert _allowed(seeded) == [1, 3]


# ---------------------------------------------------------------- list_allowed_workstations


def _user(role):
    return services.AuthUser(user_id=1, first_name="a", last_name="b", role=role)


def test_operator_lists_only_the_allowed_workstations_by_name(seeded):
    services.set_operator_workstations(seeded, 1, [3, 1])
    services.set_operator_workstations(seeded, 2, [2])

    rows = services.list_allowed_workstations(seeded, _user("operator"))

    everything = services.list_workstations(seeded)
    assert rows == [w for w in everything if w["workstation_id"] in (1, 3)]


def test_operator_without_workstations_gets_an_empty_list(seeded):
    assert services.list_allowed_workstations(seeded, _user("operator")) == []


@pytest.mark.parametrize("role", ["admin", "customer"])
def test_other_roles_list_every_workstation(seeded, role):
    rows = services.list_allowed_workstations(seeded, _user(role))

    assert rows == services.list_workstations(seeded)


# ---------------------------------------------------------------- remove_operator_login


def test_removed_login_ends_sessions_and_keeps_the_operator(seeded):
    services.set_operator_login(seeded, 1, "reza", PASSWORD)
    token = services.login(seeded, "reza", PASSWORD)["token"]

    services.remove_operator_login(seeded, 1)

    assert services.list_operator_logins(seeded) == []
    assert 1 in [op["user_id"] for op in services.list_operators(seeded)]
    with pytest.raises(services.ValidationError):
        services.get_session_user(seeded, token)


def test_the_admins_login_cannot_be_removed(seeded):
    admin_id = _create_admin(seeded)

    with pytest.raises(services.ValidationError, match="وجود ندارد"):
        services.remove_operator_login(seeded, admin_id)


def test_failed_revoke_keeps_the_login(seeded, monkeypatch):
    services.set_operator_login(seeded, 1, "reza", PASSWORD)
    before = _stored_login(seeded)

    def failing(*args):
        raise RuntimeError("simulated failure")

    monkeypatch.setattr(db, "revoke_user_sessions", failing)

    with pytest.raises(RuntimeError):
        services.remove_operator_login(seeded, 1)

    assert _stored_login(seeded) == before


# ---------------------------------------------------------------- list_operator_workstations


def test_only_that_operators_workstations_are_listed_by_name(seeded):
    services.set_operator_workstations(seeded, 1, [3, 1])
    services.set_operator_workstations(seeded, 2, [2])

    rows = services.list_operator_workstations(seeded, 1)

    everything = services.list_workstations(seeded)
    assert rows == [w for w in everything if w["workstation_id"] in (1, 3)]


def test_operator_without_workstations_has_an_empty_list(seeded):
    assert services.list_operator_workstations(seeded, 1) == []


@pytest.mark.parametrize("operator_id", [999, True, "1", None])
def test_listing_workstations_of_an_unknown_operator_is_rejected(seeded, operator_id):
    with pytest.raises(services.ValidationError, match="اپراتور"):
        services.list_operator_workstations(seeded, operator_id)
