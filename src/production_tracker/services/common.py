"""Pieces shared by every services module: the error, the time format, text helpers."""

TIME_FORMAT = "%Y-%m-%d %H:%M:%S"
_PERSIAN_DIGITS = str.maketrans("0123456789,", "۰۱۲۳۴۵۶۷۸۹٬")
# Arabic letters that look like Persian ones; mapped so "كار" and "کار" match
_ARABIC_TO_PERSIAN = str.maketrans("يك", "یک")


class ValidationError(Exception):
    """A broken business rule; the message is Persian and safe to show to the user."""


class PermissionDeniedError(ValidationError):
    """The user is known, but the role does not allow this action."""


def _fa_number(value: int) -> str:
    """Format a number with thousands separators in Persian digits, for messages."""
    return f"{value:,}".translate(_PERSIAN_DIGITS)


def _normalize_name(value: str) -> str:
    """Key used to compare names: Persian letters, no extra spaces."""
    return " ".join(value.translate(_ARABIC_TO_PERSIAN).split())


def _clean_text(value: object) -> str:
    """Strip a typed text; anything that is not a string counts as empty."""
    return value.strip() if isinstance(value, str) else ""
