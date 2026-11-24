import pytest

from production_tracker import db, services


def _codes(conn):
    return [part["code"] for part in db.list_parts(conn)]


def test_create_part_saves_stripped_values_and_returns_its_id(conn):
    part_id = services.create_part(conn, "  P-100 ", " دسته‌ی نورد ", " roller.pdf ")

    row = conn.execute("SELECT * FROM parts WHERE part_id = ?", (part_id,)).fetchone()
    assert row["code"] == "P-100"
    assert row["name"] == "دسته‌ی نورد"
    assert row["drawing_pdf_path"] == "roller.pdf"


@pytest.mark.parametrize(
    ("code", "name", "path"),
    [
        ("", "دسته", "a.pdf"),
        ("   ", "دسته", "a.pdf"),
        (None, "دسته", "a.pdf"),
        ("P-100", "", "a.pdf"),
        ("P-100", "   ", "a.pdf"),
        ("P-100", None, "a.pdf"),
        ("P-100", "دسته", ""),
        ("P-100", "دسته", "   "),
        ("P-100", "دسته", None),
    ],
)
def test_empty_field_is_rejected(conn, code, name, path):
    with pytest.raises(services.ValidationError):
        services.create_part(conn, code, name, path)

    assert _codes(conn) == []


def test_duplicate_code_is_rejected(seeded):
    with pytest.raises(services.ValidationError):
        services.create_part(seeded, "P-001", "نام دیگر", "other.pdf")

    assert _codes(seeded).count("P-001") == 1


def test_duplicate_code_with_extra_spaces_is_rejected(seeded):
    with pytest.raises(services.ValidationError):
        services.create_part(seeded, "  P-001 ", "نام دیگر", "other.pdf")


def test_different_code_is_accepted(seeded):
    services.create_part(seeded, "P-003", "دسته", "handle.pdf")

    assert "P-003" in _codes(seeded)


def test_same_name_with_a_different_code_is_accepted(seeded):
    # Part names are not UNIQUE in the schema, only codes are.
    services.create_part(seeded, "P-003", "بدنه‌ی ماشین پولیش", "handle.pdf")

    assert "P-003" in _codes(seeded)


@pytest.mark.parametrize(
    "path",
    [
        "C:\\drawings\\a.pdf",
        "/etc/a.pdf",
        "\\a.pdf",
        "../a.pdf",
        "sub/../../a.pdf",
        "..\\a.pdf",
    ],
)
def test_unsafe_drawing_path_is_rejected(conn, path):
    with pytest.raises(services.ValidationError):
        services.create_part(conn, "P-100", "دسته", path)

    assert _codes(conn) == []


@pytest.mark.parametrize(
    "path",
    ["a.pdf", "sub/a.pdf", "sub\\a.pdf", "my..file.pdf"],
)
def test_safe_relative_drawing_path_is_accepted(conn, path):
    # "my..file.pdf" has ".." inside a name, which is not a ".." path part.
    services.create_part(conn, "P-100", "دسته", path)

    assert _codes(conn) == ["P-100"]


@pytest.mark.parametrize(
    "path",
    ["body_polisher.pdf", "BODY_Polisher.PDF", "./body_polisher.pdf"],
)
def test_drawing_file_used_by_another_part_is_rejected(seeded, path):
    # seed part P-001 already uses body_polisher.pdf
    with pytest.raises(services.ValidationError):
        services.create_part(seeded, "P-003", "دسته", path)

    assert "P-003" not in _codes(seeded)


def test_same_file_with_another_separator_or_case_is_rejected(conn):
    services.create_part(conn, "P-100", "دسته", "sub/a.pdf")

    with pytest.raises(services.ValidationError):
        services.create_part(conn, "P-101", "دسته‌ی دوم", "SUB\\A.pdf")

    assert _codes(conn) == ["P-100"]
