import pytest

from production_tracker import db, services


def _codes(conn):
    return [part["code"] for part in db.list_parts(conn)]


def _part_id(conn, code):
    return next(p["part_id"] for p in db.list_parts(conn) if p["code"] == code)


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


# ---------------------------------------------------------------- update_part


def test_update_part_saves_stripped_values(seeded):
    part_id = _part_id(seeded, "P-001")

    services.update_part(seeded, part_id, "  P-009 ", " نام تازه ", " new.pdf ")

    row = seeded.execute("SELECT * FROM parts WHERE part_id = ?", (part_id,)).fetchone()
    assert row["code"] == "P-009"
    assert row["name"] == "نام تازه"
    assert row["drawing_pdf_path"] == "new.pdf"


def test_update_does_not_touch_other_parts(seeded):
    services.update_part(seeded, _part_id(seeded, "P-001"), "P-009", "نام", "new.pdf")

    row = seeded.execute("SELECT * FROM parts WHERE code = 'P-002'").fetchone()
    assert (row["name"], row["drawing_pdf_path"]) == ("قاب چرخ نورد", "wheel_frame.pdf")


def test_update_unknown_part_is_rejected(seeded):
    with pytest.raises(services.ValidationError):
        services.update_part(seeded, 999, "P-009", "نام", "new.pdf")


@pytest.mark.parametrize(
    ("code", "name", "path"),
    [
        ("", "دسته", "a.pdf"),
        ("   ", "دسته", "a.pdf"),
        (None, "دسته", "a.pdf"),
        ("P-009", "", "a.pdf"),
        ("P-009", None, "a.pdf"),
        ("P-009", "دسته", ""),
        ("P-009", "دسته", None),
    ],
)
def test_update_with_an_empty_field_is_rejected(seeded, code, name, path):
    part_id = _part_id(seeded, "P-001")

    with pytest.raises(services.ValidationError):
        services.update_part(seeded, part_id, code, name, path)

    assert "P-001" in _codes(seeded)


@pytest.mark.parametrize("path", ["C:\\a.pdf", "/etc/a.pdf", "../a.pdf"])
def test_update_with_an_unsafe_path_is_rejected(seeded, path):
    part_id = _part_id(seeded, "P-001")

    with pytest.raises(services.ValidationError):
        services.update_part(seeded, part_id, "P-009", "نام", path)

    assert "P-001" in _codes(seeded)


def test_update_to_another_parts_code_is_rejected(seeded):
    part_id = _part_id(seeded, "P-001")

    with pytest.raises(services.ValidationError):
        services.update_part(seeded, part_id, "P-002", "نام", "new.pdf")

    assert "P-001" in _codes(seeded)
    assert _codes(seeded).count("P-002") == 1


@pytest.mark.parametrize("path", ["wheel_frame.pdf", "WHEEL_Frame.PDF"])
def test_update_to_another_parts_drawing_is_rejected(seeded, path):
    part_id = _part_id(seeded, "P-001")

    with pytest.raises(services.ValidationError):
        services.update_part(seeded, part_id, "P-001", "نام", path)

    row = seeded.execute(
        "SELECT drawing_pdf_path FROM parts WHERE part_id = ?", (part_id,)
    ).fetchone()
    assert row["drawing_pdf_path"] == "body_polisher.pdf"


def test_update_with_its_own_code_and_drawing_is_accepted(seeded):
    part_id = _part_id(seeded, "P-001")

    services.update_part(seeded, part_id, "P-001", "نام تازه", "body_polisher.pdf")

    assert _codes(seeded).count("P-001") == 1


def test_update_can_change_only_the_drawing_case(seeded):
    part_id = _part_id(seeded, "P-001")

    services.update_part(
        seeded, part_id, "P-001", "بدنه‌ی ماشین پولیش", "BODY_polisher.pdf"
    )

    row = seeded.execute(
        "SELECT drawing_pdf_path FROM parts WHERE part_id = ?", (part_id,)
    ).fetchone()
    assert row["drawing_pdf_path"] == "BODY_polisher.pdf"


def test_update_name_to_another_parts_name_is_accepted(seeded):
    # Part names are not UNIQUE, only codes are.
    part_id = _part_id(seeded, "P-001")

    services.update_part(seeded, part_id, "P-001", "قاب چرخ نورد", "body_polisher.pdf")

    assert _codes(seeded).count("P-001") == 1
