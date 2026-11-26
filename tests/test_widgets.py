"""Tests of the helpers in ui.widgets; they need no Flet page.

Sections:
1. Digits: Persian and Latin digits, in both directions.
2. Typed input: reading what the user types (parse_count, parse_time).
3. List search: matching a typed query against a name (matches_search).
4. Time display: a stored Gregorian time shown as Jalali text (fmt_datetime).
5. Time round trip: the shown Jalali time converts back to the stored time.
"""

from datetime import datetime

import jdatetime
import pytest

from production_tracker.ui import widgets as w

# ---------------------------------------------------------------- digits


@pytest.mark.parametrize(
    "text", ["0123456789", "2026-11-07 10:00:00", "order 12 of 40"]
)
def test_latin_digits_survive_a_persian_round_trip(text):
    assert w.to_latin_digits(w.to_persian_digits(text)) == text


def test_persian_digits_survive_a_latin_round_trip():
    text = "۱۴۰۵/۰۸/۱۶ ۱۰:۰۰"

    assert w.to_persian_digits(w.to_latin_digits(text)) == text


def test_arabic_indic_digits_are_read_as_latin():
    assert w.to_latin_digits("٠١٢٣٤٥٦٧٨٩") == "0123456789"


# ---------------------------------------------------------------- typed input


def test_parse_count_reads_persian_and_latin_digits():
    assert w.parse_count("۱۲") == 12
    assert w.parse_count("12") == 12
    assert w.parse_count("1x") is None


def test_parse_time_reads_persian_digits_and_adds_seconds():
    assert w.parse_time("۲۰۲۶-۱۱-۰۷ ۱۰:۰۰") == "2026-11-07 10:00:00"
    assert w.parse_time("2026-11-07 10:00:30") == "2026-11-07 10:00:30"
    assert w.parse_time("not a time") is None


# ---------------------------------------------------------------- list search


def test_normalize_search_text_unifies_letters_case_and_spaces():
    # Arabic ك and ي become Persian ک and ی; extra spaces collapse
    assert w.normalize_search_text("  CNC   كاري ") == "cnc کاری"


def test_search_finds_a_persian_name_from_arabic_typing():
    assert w.matches_search("كار", "رنگ‌کاری")


def test_empty_query_matches_everything():
    assert w.matches_search("", "برش")
    assert w.matches_search("   ", "برش")
    assert w.matches_search(None, "برش")


def test_search_without_a_match_is_false():
    assert not w.matches_search("xyz", "برش")


# ---------------------------------------------------------------- time display


def test_fmt_datetime_shows_jalali_date_with_persian_digits():
    # 2026-11-07 is 16 Aban 1405
    assert w.fmt_datetime("2026-11-07 10:00:00") == "۱۴۰۵/۰۸/۱۶ ۱۰:۰۰"


def test_fmt_datetime_drops_the_seconds():
    assert w.fmt_datetime("2026-11-07 10:00:59") == "۱۴۰۵/۰۸/۱۶ ۱۰:۰۰"


def test_fmt_datetime_shows_a_dash_for_a_missing_time():
    assert w.fmt_datetime(None) == "—"


# ---------------------------------------------------------------- time round trip


@pytest.mark.parametrize(
    "stored",
    [
        "2026-11-07 10:00:00",
        "2026-03-20 23:59:00",  # last minutes before Nowruz
        "2026-03-21 00:00:00",  # first minute of the Jalali year
        "2024-02-29 12:30:00",  # Gregorian leap day
        "2027-03-21 08:15:00",
    ],
)
def test_displayed_jalali_time_converts_back_to_the_stored_time(stored):
    """Only the seconds are lost, because the display shows HH:MM."""
    shown = w.to_latin_digits(w.fmt_datetime(stored))
    date_part, time_part = shown.split(" ")
    year, month, day = map(int, date_part.split("/"))
    hour, minute = map(int, time_part.split(":"))

    back = jdatetime.datetime(year, month, day, hour, minute).togregorian()

    assert back == datetime.strptime(stored, "%Y-%m-%d %H:%M:%S")
