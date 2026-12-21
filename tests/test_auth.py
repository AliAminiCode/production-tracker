"""Tests of services.authenticate: a correct login and every way it is refused."""

import pytest

from production_tracker import services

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
