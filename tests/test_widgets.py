"""Tests of the helpers in ui.widgets; they need no Flet page.

Sections:
1. Digits: Persian and Latin digits, in both directions.
2. Typed input: reading what the user types (parse_count, parse_time).
3. List search: matching a typed query against a name (matches_search).
4. Time display: a stored Gregorian time shown as Jalali text (fmt_datetime).
5. Time round trip: the shown Jalali time converts back to the stored time.
6. Plan draft: converting saved plan steps and draft steps for the tree view.
"""

from datetime import datetime

import jdatetime
import pytest

from production_tracker import db, services
from production_tracker.services.catalog import _validate_opc_tree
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


# ---------------------------------------------------------------- plan draft


def _plan_of(conn, code):
    part_id = next(p["part_id"] for p in db.list_parts(conn) if p["code"] == code)
    return services.list_opc_steps(conn, part_id)


def test_plan_to_draft_names_parents_by_step_number(seeded):
    draft = w.plan_to_draft(_plan_of(seeded, "P-002"))

    parents = {step["step_no"]: step["parent_step_no"] for step in draft}
    assert parents == {1: None, 2: 1, 3: 2, 4: 2}


def test_plan_to_draft_keeps_station_and_description(seeded):
    saved = _plan_of(seeded, "P-001")

    draft = w.plan_to_draft(saved)

    assert [(s["workstation_id"], s["description"]) for s in draft] == [
        (s["workstation_id"], s["description"]) for s in saved
    ]


def test_plan_to_draft_is_a_valid_plan_for_services(seeded):
    _validate_opc_tree(w.plan_to_draft(_plan_of(seeded, "P-002")))


def test_draft_rows_carry_the_keys_the_tree_reads():
    draft = [
        {
            "step_no": 1,
            "workstation_id": 7,
            "parent_step_no": None,
            "description": "برش",
        },
        {
            "step_no": 2,
            "workstation_id": 8,
            "parent_step_no": 1,
            "description": "فرز",
        },
    ]

    rows = w.draft_rows_for_tree(draft, {7: "برش", 8: "فرزکاری CNC"})

    assert rows[1] == {
        "step_no": 2,
        "previous_step_no": 1,
        "workstation_name": "فرزکاری CNC",
        "description": "فرز",
    }


def test_remove_with_descendants_removes_the_whole_branch(seeded):
    draft = w.plan_to_draft(_plan_of(seeded, "P-002"))  # 1 -> 2 -> (3, 4)

    left = w.remove_with_descendants(draft, 2)

    assert [step["step_no"] for step in left] == [1]


def test_remove_with_descendants_keeps_the_other_branch(seeded):
    draft = w.plan_to_draft(_plan_of(seeded, "P-002"))

    left = w.remove_with_descendants(draft, 3)

    assert [step["step_no"] for step in left] == [1, 2, 4]


def test_remove_with_descendants_of_the_root_empties_the_draft(seeded):
    draft = w.plan_to_draft(_plan_of(seeded, "P-001"))

    assert w.remove_with_descendants(draft, 1) == []


def test_remove_with_descendants_does_not_change_its_input(seeded):
    draft = w.plan_to_draft(_plan_of(seeded, "P-002"))

    w.remove_with_descendants(draft, 2)

    assert len(draft) == 4
