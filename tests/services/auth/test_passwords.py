"""Tests of hash_password and verify_password (scrypt from the standard library)."""

import pytest

from production_tracker import services


def test_correct_password_is_verified():
    stored = services.hash_password("s3cret-پسورد")

    assert services.verify_password("s3cret-پسورد", stored)


def test_wrong_password_is_rejected():
    stored = services.hash_password("s3cret")

    assert not services.verify_password("s3cret ", stored)
    assert not services.verify_password("S3cret", stored)


def test_stored_text_has_the_documented_shape_and_hides_the_password():
    stored = services.hash_password("s3cret")

    prefix, n, r, p, salt, key = stored.split("$")
    assert (prefix, int(n), int(r), int(p)) == ("scrypt", 2**14, 8, 1)
    assert (len(salt), len(key)) == (32, 64)
    assert "s3cret" not in stored


def test_same_password_gives_different_hashes():
    assert services.hash_password("s3cret") != services.hash_password("s3cret")


@pytest.mark.parametrize("password", ["", None, 123, b"bytes"])
def test_empty_or_non_text_password_is_rejected(password):
    with pytest.raises(services.ValidationError, match="رمز عبور"):
        services.hash_password(password)


@pytest.mark.parametrize(
    "stored",
    ["", "plain", "scrypt$1$2", "md5$16384$8$1$aa$bb", "scrypt$x$8$1$aa$bb", None],
)
def test_damaged_stored_text_gives_false_not_an_error(stored):
    assert not services.verify_password("s3cret", stored)


def test_non_text_password_is_not_verified():
    stored = services.hash_password("s3cret")

    assert not services.verify_password(None, stored)
