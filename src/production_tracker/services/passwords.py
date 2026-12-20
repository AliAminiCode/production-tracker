"""Password hashing with hashlib.scrypt (standard library, no extra dependency)."""

import hashlib
import hmac
import secrets

from production_tracker.services.common import ValidationError

# scrypt cost: memory is about 128 * N * R bytes (16 MiB here)
_N = 2**14
_R = 8
_P = 1
_SALT_BYTES = 16
_KEY_BYTES = 32
_PREFIX = "scrypt"


def _derive(password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    """Run scrypt; maxmem is set above the default 32 MiB limit with room to spare."""
    return hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=n,
        r=r,
        p=p,
        maxmem=128 * n * r * 2,
        dklen=_KEY_BYTES,
    )


def hash_password(password: str) -> str:
    """Return 'scrypt$n$r$p$salt$hash' (hex) for a new password."""
    if type(password) is not str or not password:
        raise ValidationError("رمز عبور نمی‌تواند خالی باشد.")
    salt = secrets.token_bytes(_SALT_BYTES)
    key = _derive(password, salt, _N, _R, _P)
    return f"{_PREFIX}${_N}${_R}${_P}${salt.hex()}${key.hex()}"


def verify_password(password: str, stored: str) -> bool:
    """True if the password matches the stored text; damaged input gives False."""
    try:
        prefix, n, r, p, salt_hex, key_hex = stored.split("$")
        if prefix != _PREFIX or type(password) is not str:
            return False
        expected = bytes.fromhex(key_hex)
        actual = _derive(password, bytes.fromhex(salt_hex), int(n), int(r), int(p))
    except (AttributeError, ValueError):
        return False
    # Constant-time comparison, so timing does not leak how many bytes matched
    return hmac.compare_digest(actual, expected)
