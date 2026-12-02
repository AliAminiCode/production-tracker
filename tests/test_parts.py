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


# ---------------------------------------------------------------- drawing extension


@pytest.mark.parametrize(
    "path",
    ["drawing", "drawing.", ".pdf", "a.txt", "a.pdf.exe", "sub.pdf/drawing"],
)
def test_drawing_path_without_a_pdf_extension_is_rejected(conn, path):
    with pytest.raises(services.ValidationError):
        services.create_part(conn, "P-100", "دسته", path)

    assert _codes(conn) == []


@pytest.mark.parametrize("path", ["a.pdf", "A.PDF", "sub/my.drawing.pdf"])
def test_pdf_extension_in_any_case_is_accepted(conn, path):
    services.create_part(conn, "P-100", "دسته", path)

    assert _codes(conn) == ["P-100"]


def test_missing_and_wrong_extension_give_different_messages(conn):
    with pytest.raises(services.ValidationError) as no_extension:
        services.create_part(conn, "P-100", "دسته", "drawing")
    with pytest.raises(services.ValidationError) as wrong_extension:
        services.create_part(conn, "P-100", "دسته", "drawing.txt")

    assert "پسوند داشته باشد" in str(no_extension.value)
    assert ".txt" in str(wrong_extension.value)


# ---------------------------------------------------------------- error messages


def test_duplicate_code_error_names_the_part_that_uses_it(seeded):
    with pytest.raises(services.ValidationError) as error:
        services.create_part(seeded, "P-001", "نام دیگر", "other.pdf")

    assert "بدنه‌ی ماشین پولیش" in str(error.value)


def test_duplicate_drawing_error_names_the_part_and_its_code(seeded):
    with pytest.raises(services.ValidationError) as error:
        services.create_part(seeded, "P-003", "دسته", "BODY_Polisher.PDF")

    message = str(error.value)
    assert "body_polisher.pdf" in message
    assert "P-001" in message


# ---------------------------------------------------------------- update_part
# The edit never types a drawing path: without a chosen PDF the part keeps its file,
# with one the PDF is copied into drawings/ and nothing is renamed or overwritten.


def _drawings(tmp_path):
    """A drawings folder path under tmp_path; it may not exist yet."""
    return tmp_path / "drawings"


def _source_pdf(tmp_path, name="new.pdf", content=b"%PDF-1.4 new"):
    """A real PDF outside the drawings folder, like a file the user picked."""
    path = tmp_path / "source" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return str(path)


def _stored_path(conn, part_id):
    row = conn.execute(
        "SELECT drawing_pdf_path FROM parts WHERE part_id = ?", (part_id,)
    ).fetchone()
    return row["drawing_pdf_path"]


def _files(drawings_dir):
    """Names of everything in the drawings folder (empty if it does not exist)."""
    if not drawings_dir.exists():
        return []
    return sorted(path.name for path in drawings_dir.rglob("*"))


def test_update_part_saves_stripped_code_and_name(seeded, tmp_path):
    part_id = _part_id(seeded, "P-001")

    services.update_part(seeded, _drawings(tmp_path), part_id, "  P-009 ", " نام تازه ")

    row = seeded.execute("SELECT * FROM parts WHERE part_id = ?", (part_id,)).fetchone()
    assert (row["code"], row["name"]) == ("P-009", "نام تازه")


def test_update_without_a_new_file_keeps_the_drawing_and_touches_no_file(
    seeded, tmp_path
):
    part_id = _part_id(seeded, "P-001")
    drawings = _drawings(tmp_path)

    services.update_part(seeded, drawings, part_id, "P-009", "نام")

    assert _stored_path(seeded, part_id) == "body_polisher.pdf"
    assert _files(drawings) == []


@pytest.mark.parametrize("source", [None, "", "   "])
def test_update_with_a_blank_file_keeps_the_drawing(seeded, tmp_path, source):
    part_id = _part_id(seeded, "P-001")

    services.update_part(seeded, _drawings(tmp_path), part_id, "P-009", "نام", source)

    assert _stored_path(seeded, part_id) == "body_polisher.pdf"


def test_update_does_not_touch_other_parts(seeded, tmp_path):
    services.update_part(
        seeded, _drawings(tmp_path), _part_id(seeded, "P-001"), "P-009", "نام"
    )

    row = seeded.execute("SELECT * FROM parts WHERE code = 'P-002'").fetchone()
    assert (row["name"], row["drawing_pdf_path"]) == ("قاب چرخ نورد", "wheel_frame.pdf")


def test_update_unknown_part_is_rejected(seeded, tmp_path):
    with pytest.raises(services.ValidationError):
        services.update_part(seeded, _drawings(tmp_path), 999, "P-009", "نام")


@pytest.mark.parametrize(
    ("code", "name"),
    [
        ("", "دسته"),
        ("   ", "دسته"),
        (None, "دسته"),
        ("P-009", ""),
        ("P-009", "   "),
        ("P-009", None),
    ],
)
def test_update_with_an_empty_field_is_rejected(seeded, tmp_path, code, name):
    part_id = _part_id(seeded, "P-001")

    with pytest.raises(services.ValidationError):
        services.update_part(seeded, _drawings(tmp_path), part_id, code, name)

    assert "P-001" in _codes(seeded)


def test_update_to_another_parts_code_is_rejected(seeded, tmp_path):
    part_id = _part_id(seeded, "P-001")

    with pytest.raises(services.ValidationError) as error:
        services.update_part(seeded, _drawings(tmp_path), part_id, "P-002", "نام")

    assert "قاب چرخ نورد" in str(error.value)
    assert "P-001" in _codes(seeded)
    assert _codes(seeded).count("P-002") == 1


def test_update_with_its_own_code_is_accepted(seeded, tmp_path):
    part_id = _part_id(seeded, "P-001")

    services.update_part(seeded, _drawings(tmp_path), part_id, "P-001", "نام تازه")

    assert _codes(seeded).count("P-001") == 1


def test_update_name_to_another_parts_name_is_accepted(seeded, tmp_path):
    # Part names are not UNIQUE, only codes are.
    part_id = _part_id(seeded, "P-001")

    services.update_part(seeded, _drawings(tmp_path), part_id, "P-001", "قاب چرخ نورد")

    assert _codes(seeded).count("P-001") == 1


def test_new_file_is_copied_and_the_part_points_to_it(seeded, tmp_path):
    part_id = _part_id(seeded, "P-001")
    drawings = _drawings(tmp_path)
    source = _source_pdf(tmp_path, content=b"%PDF new content")

    services.update_part(seeded, drawings, part_id, "P-001", "نام", f"  {source}  ")

    assert _stored_path(seeded, part_id) == "new.pdf"
    assert (drawings / "new.pdf").read_bytes() == b"%PDF new content"
    assert (tmp_path / "source" / "new.pdf").exists()


def test_old_drawing_file_stays_in_the_folder(seeded, tmp_path):
    part_id = _part_id(seeded, "P-001")
    drawings = _drawings(tmp_path)
    drawings.mkdir()
    (drawings / "body_polisher.pdf").write_bytes(b"%PDF old")

    services.update_part(
        seeded, drawings, part_id, "P-001", "نام", _source_pdf(tmp_path)
    )

    assert (drawings / "body_polisher.pdf").read_bytes() == b"%PDF old"
    assert _files(drawings) == ["body_polisher.pdf", "new.pdf"]


def test_file_already_inside_drawings_is_used_without_a_copy(seeded, tmp_path):
    part_id = _part_id(seeded, "P-001")
    drawings = _drawings(tmp_path)
    drawings.mkdir()
    (drawings / "other.pdf").write_bytes(b"%PDF other")

    services.update_part(
        seeded, drawings, part_id, "P-001", "نام", str(drawings / "other.pdf")
    )

    assert _stored_path(seeded, part_id) == "other.pdf"
    assert _files(drawings) == ["other.pdf"]


def test_choosing_its_own_current_file_is_accepted(seeded, tmp_path):
    part_id = _part_id(seeded, "P-001")
    drawings = _drawings(tmp_path)
    drawings.mkdir()
    (drawings / "body_polisher.pdf").write_bytes(b"%PDF old")

    services.update_part(
        seeded,
        drawings,
        part_id,
        "P-001",
        "نام",
        str(drawings / "body_polisher.pdf"),
    )

    assert _stored_path(seeded, part_id) == "body_polisher.pdf"
    assert _files(drawings) == ["body_polisher.pdf"]


def test_file_with_a_name_already_in_drawings_is_rejected(seeded, tmp_path):
    part_id = _part_id(seeded, "P-001")
    drawings = _drawings(tmp_path)
    drawings.mkdir()
    (drawings / "new.pdf").write_bytes(b"%PDF other part")
    source = _source_pdf(tmp_path, content=b"%PDF new")

    with pytest.raises(services.ValidationError) as error:
        services.update_part(seeded, drawings, part_id, "P-009", "نام", source)

    assert "new.pdf" in str(error.value)
    assert (drawings / "new.pdf").read_bytes() == b"%PDF other part"
    assert _stored_path(seeded, part_id) == "body_polisher.pdf"
    assert "P-001" in _codes(seeded)


@pytest.mark.parametrize("name", ["wheel_frame.pdf", "WHEEL_Frame.PDF"])
def test_file_used_by_another_part_is_rejected(seeded, tmp_path, name):
    # seed part P-002 already uses wheel_frame.pdf (the drawings folder here is empty)
    part_id = _part_id(seeded, "P-001")
    drawings = _drawings(tmp_path)
    source = _source_pdf(tmp_path, name=name)

    with pytest.raises(services.ValidationError) as error:
        services.update_part(seeded, drawings, part_id, "P-001", "نام", source)

    message = str(error.value)
    assert "wheel_frame.pdf" in message
    assert "P-002" in message
    assert _stored_path(seeded, part_id) == "body_polisher.pdf"
    assert _files(drawings) == []


@pytest.mark.parametrize("which", ["missing", "not_pdf", "no_extension"])
def test_bad_new_file_is_rejected_and_nothing_changes(seeded, tmp_path, which):
    part_id = _part_id(seeded, "P-001")
    drawings = _drawings(tmp_path)
    (tmp_path / "notes.txt").write_text("not a pdf")
    sources = {
        "missing": str(tmp_path / "no_such_file.pdf"),
        "not_pdf": str(tmp_path / "notes.txt"),
        "no_extension": str(tmp_path / "drawing"),
    }

    with pytest.raises(services.ValidationError):
        services.update_part(seeded, drawings, part_id, "P-009", "نام", sources[which])

    assert _stored_path(seeded, part_id) == "body_polisher.pdf"
    assert "P-001" in _codes(seeded)
    assert _files(drawings) == []


def test_failed_copy_rolls_the_update_back_and_leaves_no_partial_file(
    seeded, tmp_path, monkeypatch
):
    part_id = _part_id(seeded, "P-001")
    drawings = _drawings(tmp_path)
    source = _source_pdf(tmp_path)

    def failing_copy(src, dst):
        dst.write_bytes(b"%PD")  # a half-written file, then the failure
        raise OSError("disk full")

    monkeypatch.setattr(services.shutil, "copy2", failing_copy)

    with pytest.raises(services.ValidationError):
        services.update_part(seeded, drawings, part_id, "P-009", "نام", source)

    assert _stored_path(seeded, part_id) == "body_polisher.pdf"
    assert "P-001" in _codes(seeded)
    assert _files(drawings) == []
