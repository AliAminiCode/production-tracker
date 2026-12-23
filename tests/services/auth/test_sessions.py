"""Tests of create_session and get_session_user: the token, its expiry and refusals."""

import hashlib
from datetime import datetime, timedelta

import pytest

from production_tracker import services

NOW = datetime(2026, 12, 21, 9, 0, 0)
LIFETIME = timedelta(hours=services.sessions.SESSION_HOURS)


def _login(conn, user_id=1):
    return services.create_session(conn, user_id, NOW)


def test_token_gives_back_its_user_without_a_hash(seeded):
    token = _login(seeded)

    user = services.get_session_user(seeded, token, NOW)

    assert set(user) == {"user_id", "first_name", "last_name", "role"}
    assert (user["user_id"], user["role"]) == (1, "operator")


def test_only_the_hash_of_the_token_is_stored(seeded):
    token = _login(seeded)

    rows = seeded.execute("SELECT * FROM sessions").fetchall()

    assert len(rows) == 1
    assert rows[0]["token_hash"] == hashlib.sha256(token.encode()).hexdigest()
    assert token not in str([tuple(row) for row in rows])


def test_two_logins_get_different_tokens(seeded):
    assert _login(seeded) != _login(seeded)


def test_expiry_time_is_stored(seeded):
    _login(seeded)

    row = seeded.execute("SELECT * FROM sessions").fetchone()

    assert row["created_at"] == "2026-12-21 09:00:00"
    assert row["expires_at"] == "2026-12-21 21:00:00"
    assert row["revoked_at"] is None


def test_unknown_token_is_rejected(seeded):
    _login(seeded)

    with pytest.raises(services.ValidationError, match="نشست"):
        services.get_session_user(seeded, "not-a-real-token", NOW)


def test_token_just_before_expiry_is_accepted(seeded):
    token = _login(seeded)

    services.get_session_user(seeded, token, NOW + LIFETIME - timedelta(seconds=1))


def test_token_exactly_at_expiry_is_rejected(seeded):
    token = _login(seeded)

    with pytest.raises(services.ValidationError, match="منقضی"):
        services.get_session_user(seeded, token, NOW + LIFETIME)


def test_revoked_session_is_rejected(seeded):
    token = _login(seeded)
    seeded.execute("UPDATE sessions SET revoked_at = '2026-12-21 10:00:00'")

    with pytest.raises(services.ValidationError):
        services.get_session_user(seeded, token, NOW)


def test_session_of_an_inactive_user_is_rejected(seeded):
    token = _login(seeded)
    seeded.execute("UPDATE users SET is_active = 0 WHERE user_id = 1")

    with pytest.raises(services.ValidationError):
        services.get_session_user(seeded, token, NOW)


def test_role_is_read_from_the_user_at_every_request(seeded):
    token = _login(seeded)
    seeded.execute("UPDATE users SET role = 'admin' WHERE user_id = 1")

    assert services.get_session_user(seeded, token, NOW)["role"] == "admin"


@pytest.mark.parametrize("token", ["", None, 5, b"bytes"])
def test_empty_or_non_text_token_is_rejected(seeded, token):
    with pytest.raises(services.ValidationError):
        services.get_session_user(seeded, token, NOW)


@pytest.mark.parametrize("user_id", [True, "1", None, 1.0])
def test_user_id_of_the_wrong_type_is_rejected(seeded, user_id):
    with pytest.raises(services.ValidationError):
        services.create_session(seeded, user_id, NOW)

    assert seeded.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 0


# ---------------------------------------------------------------- logout


def test_logged_out_token_stops_working(seeded):
    token = _login(seeded)

    services.logout(seeded, token, NOW)

    with pytest.raises(services.ValidationError, match="نشست"):
        services.get_session_user(seeded, token, NOW)


def test_logout_stores_the_time_it_happened(seeded):
    token = _login(seeded)

    services.logout(seeded, token, NOW + timedelta(hours=1))

    row = seeded.execute("SELECT revoked_at FROM sessions").fetchone()
    assert row["revoked_at"] == "2026-12-21 10:00:00"


def test_logging_out_twice_is_accepted_and_keeps_the_first_time(seeded):
    token = _login(seeded)
    services.logout(seeded, token, NOW + timedelta(hours=1))

    services.logout(seeded, token, NOW + timedelta(hours=2))

    row = seeded.execute("SELECT revoked_at FROM sessions").fetchone()
    assert row["revoked_at"] == "2026-12-21 10:00:00"


def test_logout_of_an_unknown_token_changes_nothing(seeded):
    token = _login(seeded)

    services.logout(seeded, "not-a-real-token", NOW)

    assert services.get_session_user(seeded, token, NOW)["user_id"] == 1


def test_logout_ends_only_its_own_session(seeded):
    first = _login(seeded)
    second = _login(seeded)

    services.logout(seeded, first, NOW)

    assert services.get_session_user(seeded, second, NOW)["user_id"] == 1
    with pytest.raises(services.ValidationError):
        services.get_session_user(seeded, first, NOW)


@pytest.mark.parametrize("token", ["", None, 5, b"bytes"])
def test_logout_with_an_empty_or_non_text_token_is_rejected(seeded, token):
    _login(seeded)

    with pytest.raises(services.ValidationError, match="نشست"):
        services.logout(seeded, token, NOW)

    row = seeded.execute("SELECT revoked_at FROM sessions").fetchone()
    assert row["revoked_at"] is None
