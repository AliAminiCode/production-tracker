"""Tests of the process plan (OPC) rules.

Sections:
1. Tree shape: the pure check _validate_opc_tree, no database needed.
2. create_opc_plan: saving a whole plan in one transaction.
3. create_part_with_plan: saving a new part and its plan in one transaction.
"""

import pytest

from production_tracker import db, services


def _step(step_no, parent_step_no, description="کار"):
    return {
        "step_no": step_no,
        "workstation_id": 1,
        "parent_step_no": parent_step_no,
        "description": description,
    }


def _chain():
    return [_step(1, None), _step(2, 1), _step(3, 2)]


def _tree():
    return [_step(1, None), _step(2, 1), _step(3, 2), _step(4, 2)]


def _part_id(conn, code):
    return next(p["part_id"] for p in db.list_parts(conn) if p["code"] == code)


def _new_part(conn):
    return services.create_part(conn, "P-100", "دسته‌ی نورد", "roller.pdf")


def _saved_steps(conn, part_id):
    return {row["step_no"]: row for row in db.get_opc_steps(conn, part_id)}


def _source_pdf(tmp_path, name="handle.pdf", content=b"%PDF-1.4 source"):
    """A real PDF outside the drawings folder, like a file the user picked."""
    path = tmp_path / "source" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return str(path)


def _snapshot(conn, drawings_dir):
    """What a rejected call must leave untouched: part codes, plan steps, drawings."""
    codes = [part["code"] for part in db.list_parts(conn)]
    step_count = conn.execute("SELECT COUNT(*) FROM opc_steps").fetchone()[0]
    files = []
    if drawings_dir.exists():
        files = sorted(path.name for path in drawings_dir.rglob("*"))
    return codes, step_count, files


# ---------------------------------------------------------------- tree shape


def test_valid_chain_is_accepted():
    services._validate_opc_tree(_chain())


def test_valid_tree_with_two_branches_is_accepted():
    services._validate_opc_tree(_tree())


def test_steps_may_be_listed_in_any_order():
    services._validate_opc_tree(list(reversed(_tree())))


def test_empty_plan_is_rejected():
    with pytest.raises(services.ValidationError):
        services._validate_opc_tree([])


@pytest.mark.parametrize("step_no", [0, -1, "2", 1.5, None, True])
def test_invalid_step_number_is_rejected(step_no):
    steps = _chain()
    steps[1]["step_no"] = step_no

    with pytest.raises(services.ValidationError):
        services._validate_opc_tree(steps)


def test_duplicate_step_number_is_rejected():
    steps = _chain()
    steps[2]["step_no"] = 2

    with pytest.raises(services.ValidationError):
        services._validate_opc_tree(steps)


@pytest.mark.parametrize("description", ["", "   ", None])
def test_empty_description_is_rejected(description):
    steps = _chain()
    steps[1]["description"] = description

    with pytest.raises(services.ValidationError):
        services._validate_opc_tree(steps)


def test_plan_without_a_root_is_rejected():
    steps = [_step(1, 2), _step(2, 1)]

    with pytest.raises(services.ValidationError):
        services._validate_opc_tree(steps)


def test_plan_with_two_roots_is_rejected():
    steps = [_step(1, None), _step(2, None), _step(3, 1)]

    with pytest.raises(services.ValidationError):
        services._validate_opc_tree(steps)


def test_missing_parent_is_rejected():
    steps = _chain()
    steps[2]["parent_step_no"] = 99

    with pytest.raises(services.ValidationError):
        services._validate_opc_tree(steps)


def test_step_that_is_its_own_parent_is_rejected():
    steps = _chain()
    steps[2]["parent_step_no"] = 3

    with pytest.raises(services.ValidationError):
        services._validate_opc_tree(steps)


def test_cycle_detached_from_the_root_is_rejected():
    steps = [_step(1, None), _step(2, 3), _step(3, 2)]

    with pytest.raises(services.ValidationError):
        services._validate_opc_tree(steps)


# ---------------------------------------------------------------- create_opc_plan


def test_chain_is_saved_with_parents_linked(seeded):
    part_id = _new_part(seeded)

    services.create_opc_plan(seeded, part_id, _chain())

    saved = _saved_steps(seeded, part_id)
    assert saved[1]["parent_step_id"] is None
    assert saved[2]["parent_step_id"] == saved[1]["step_id"]
    assert saved[3]["parent_step_id"] == saved[2]["step_id"]


def test_tree_branches_both_point_to_their_parent(seeded):
    part_id = _new_part(seeded)

    services.create_opc_plan(seeded, part_id, _tree())

    saved = _saved_steps(seeded, part_id)
    assert saved[3]["parent_step_id"] == saved[2]["step_id"]
    assert saved[4]["parent_step_id"] == saved[2]["step_id"]


def test_steps_listed_in_any_order_are_saved_correctly(seeded):
    part_id = _new_part(seeded)

    services.create_opc_plan(seeded, part_id, list(reversed(_tree())))

    saved = _saved_steps(seeded, part_id)
    assert saved[1]["parent_step_id"] is None
    assert saved[4]["parent_step_id"] == saved[2]["step_id"]


def test_description_and_station_are_saved(seeded):
    part_id = _new_part(seeded)
    steps = [_step(1, None, "  برش ورق ")]
    steps[0]["workstation_id"] = 3

    services.create_opc_plan(seeded, part_id, steps)

    row = _saved_steps(seeded, part_id)[1]
    assert (row["description"], row["workstation_id"]) == ("برش ورق", 3)


def test_part_with_a_saved_plan_can_be_ordered(seeded):
    part_id = _new_part(seeded)
    services.create_opc_plan(seeded, part_id, _tree())

    order_id = services.create_order(seeded, part_id, 5)

    statuses = [row["status"] for row in services.get_order_trace(seeded, order_id)]
    assert statuses == [
        db.STATUS_ACTIVE,
        db.STATUS_LOCKED,
        db.STATUS_LOCKED,
        db.STATUS_LOCKED,
    ]


def test_unknown_part_is_rejected_for_a_plan(seeded):
    with pytest.raises(services.ValidationError):
        services.create_opc_plan(seeded, 999, _chain())


def test_part_that_already_has_a_plan_is_rejected(seeded):
    part_id = _part_id(seeded, "P-001")

    with pytest.raises(services.ValidationError):
        services.create_opc_plan(seeded, part_id, _chain())

    assert len(db.get_opc_steps(seeded, part_id)) == 4


def test_second_plan_for_the_same_part_is_rejected(seeded):
    part_id = _new_part(seeded)
    services.create_opc_plan(seeded, part_id, _chain())

    with pytest.raises(services.ValidationError):
        services.create_opc_plan(seeded, part_id, _tree())

    assert len(db.get_opc_steps(seeded, part_id)) == 3


def test_unknown_workstation_is_rejected_and_nothing_is_saved(seeded):
    part_id = _new_part(seeded)
    steps = _chain()
    steps[2]["workstation_id"] = 999

    with pytest.raises(services.ValidationError):
        services.create_opc_plan(seeded, part_id, steps)

    assert db.get_opc_steps(seeded, part_id) == []


def test_broken_tree_is_rejected_and_nothing_is_saved(seeded):
    part_id = _new_part(seeded)

    with pytest.raises(services.ValidationError):
        services.create_opc_plan(seeded, part_id, [_step(1, None), _step(2, None)])

    assert db.get_opc_steps(seeded, part_id) == []


def test_failure_midway_leaves_no_partial_plan(seeded, monkeypatch):
    part_id = _new_part(seeded)
    original = db.insert_opc_step
    calls = {"count": 0}

    def failing_insert(*args, **kwargs):
        calls["count"] += 1
        if calls["count"] == 3:
            raise RuntimeError("simulated failure")
        return original(*args, **kwargs)

    monkeypatch.setattr(db, "insert_opc_step", failing_insert)

    with pytest.raises(RuntimeError):
        services.create_opc_plan(seeded, part_id, _chain())

    assert db.get_opc_steps(seeded, part_id) == []


# ---------------------------------------------------------------- create_part_with_plan


def test_part_is_saved_with_stripped_values_and_the_file_name_only(seeded, tmp_path):
    drawings = tmp_path / "drawings"
    source = _source_pdf(tmp_path)

    part_id = services.create_part_with_plan(
        seeded, drawings, "  P-003 ", " دسته ", f"  {source}  ", _tree()
    )

    row = seeded.execute("SELECT * FROM parts WHERE part_id = ?", (part_id,)).fetchone()
    assert (row["code"], row["name"], row["drawing_pdf_path"]) == (
        "P-003",
        "دسته",
        "handle.pdf",
    )


def test_drawing_is_copied_and_the_original_stays(seeded, tmp_path):
    drawings = tmp_path / "drawings"  # does not exist yet; it is created
    source = _source_pdf(tmp_path, content=b"%PDF-1.4 hello")

    services.create_part_with_plan(seeded, drawings, "P-003", "دسته", source, _tree())

    assert (drawings / "handle.pdf").read_bytes() == b"%PDF-1.4 hello"
    assert (tmp_path / "source" / "handle.pdf").exists()


def test_part_with_plan_links_steps_to_their_parents(seeded, tmp_path):
    part_id = services.create_part_with_plan(
        seeded, tmp_path / "drawings", "P-003", "دسته", _source_pdf(tmp_path), _tree()
    )

    saved = _saved_steps(seeded, part_id)
    assert len(saved) == 4
    assert saved[1]["parent_step_id"] is None
    assert saved[2]["parent_step_id"] == saved[1]["step_id"]
    assert saved[3]["parent_step_id"] == saved[2]["step_id"]
    assert saved[4]["parent_step_id"] == saved[2]["step_id"]


def test_part_with_a_root_only_plan_is_accepted(seeded, tmp_path):
    part_id = services.create_part_with_plan(
        seeded,
        tmp_path / "drawings",
        "P-003",
        "دسته",
        _source_pdf(tmp_path),
        [_step(1, None)],
    )

    assert len(db.get_opc_steps(seeded, part_id)) == 1


def test_part_created_with_a_plan_can_be_ordered(seeded, tmp_path):
    part_id = services.create_part_with_plan(
        seeded, tmp_path / "drawings", "P-003", "دسته", _source_pdf(tmp_path), _tree()
    )

    order_id = services.create_order(seeded, part_id, 5)

    statuses = [row["status"] for row in services.get_order_trace(seeded, order_id)]
    assert statuses[0] == db.STATUS_ACTIVE
    assert statuses[1:] == [db.STATUS_LOCKED] * 3


def test_file_already_inside_drawings_is_used_without_a_copy(seeded, tmp_path):
    drawings = tmp_path / "drawings"
    drawings.mkdir()
    (drawings / "handle.pdf").write_bytes(b"%PDF original")

    part_id = services.create_part_with_plan(
        seeded, drawings, "P-003", "دسته", str(drawings / "handle.pdf"), _tree()
    )

    row = db.get_part(seeded, part_id)
    assert row["drawing_pdf_path"] == "handle.pdf"
    assert (drawings / "handle.pdf").read_bytes() == b"%PDF original"


def test_file_inside_a_drawings_subfolder_keeps_its_relative_path(seeded, tmp_path):
    drawings = tmp_path / "drawings"
    (drawings / "sub").mkdir(parents=True)
    (drawings / "sub" / "h.pdf").write_bytes(b"%PDF")

    part_id = services.create_part_with_plan(
        seeded, drawings, "P-003", "دسته", str(drawings / "sub" / "h.pdf"), _tree()
    )

    assert db.get_part(seeded, part_id)["drawing_pdf_path"] == "sub/h.pdf"


def test_existing_file_with_the_same_name_in_drawings_is_rejected(seeded, tmp_path):
    drawings = tmp_path / "drawings"
    drawings.mkdir()
    (drawings / "handle.pdf").write_bytes(b"%PDF other part")
    source = _source_pdf(tmp_path, content=b"%PDF new")
    before = _snapshot(seeded, drawings)

    with pytest.raises(services.ValidationError) as error:
        services.create_part_with_plan(
            seeded, drawings, "P-003", "دسته", source, _tree()
        )

    assert "handle.pdf" in str(error.value)
    assert (drawings / "handle.pdf").read_bytes() == b"%PDF other part"
    assert _snapshot(seeded, drawings) == before


@pytest.mark.parametrize("which", ["empty", "spaces", "none", "missing", "not_pdf"])
def test_bad_source_file_is_rejected_and_nothing_is_saved(seeded, tmp_path, which):
    drawings = tmp_path / "drawings"
    (tmp_path / "notes.txt").write_text("not a pdf")
    sources = {
        "empty": "",
        "spaces": "   ",
        "none": None,
        "missing": str(tmp_path / "no_such_file.pdf"),
        "not_pdf": str(tmp_path / "notes.txt"),
    }
    before = _snapshot(seeded, drawings)

    with pytest.raises(services.ValidationError):
        services.create_part_with_plan(
            seeded, drawings, "P-003", "دسته", sources[which], _tree()
        )

    assert _snapshot(seeded, drawings) == before


@pytest.mark.parametrize(("code", "name"), [("", "دسته"), ("P-003", "   ")])
def test_bad_part_field_is_rejected_and_nothing_is_saved(seeded, tmp_path, code, name):
    drawings = tmp_path / "drawings"
    source = _source_pdf(tmp_path)
    before = _snapshot(seeded, drawings)

    with pytest.raises(services.ValidationError):
        services.create_part_with_plan(seeded, drawings, code, name, source, _tree())

    assert _snapshot(seeded, drawings) == before


def test_duplicate_part_code_is_rejected_and_nothing_is_saved(seeded, tmp_path):
    drawings = tmp_path / "drawings"
    source = _source_pdf(tmp_path)
    before = _snapshot(seeded, drawings)

    with pytest.raises(services.ValidationError):
        services.create_part_with_plan(
            seeded, drawings, "P-001", "دسته", source, _tree()
        )

    assert _snapshot(seeded, drawings) == before


@pytest.mark.parametrize("name", ["body_polisher.pdf", "BODY_Polisher.PDF"])
def test_drawing_name_used_by_another_part_is_rejected_and_nothing_is_saved(
    seeded, tmp_path, name
):
    # seed part P-001 already uses body_polisher.pdf (the drawings folder here is empty)
    drawings = tmp_path / "drawings"
    source = _source_pdf(tmp_path, name=name)
    before = _snapshot(seeded, drawings)

    with pytest.raises(services.ValidationError):
        services.create_part_with_plan(
            seeded, drawings, "P-003", "دسته", source, _tree()
        )

    assert _snapshot(seeded, drawings) == before


def test_empty_plan_is_rejected_and_the_part_is_not_saved(seeded, tmp_path):
    drawings = tmp_path / "drawings"
    source = _source_pdf(tmp_path)
    before = _snapshot(seeded, drawings)

    with pytest.raises(services.ValidationError):
        services.create_part_with_plan(seeded, drawings, "P-003", "دسته", source, [])

    assert _snapshot(seeded, drawings) == before


def test_broken_tree_is_rejected_and_the_part_is_not_saved(seeded, tmp_path):
    drawings = tmp_path / "drawings"
    source = _source_pdf(tmp_path)
    before = _snapshot(seeded, drawings)
    two_roots = [_step(1, None), _step(2, None)]

    with pytest.raises(services.ValidationError):
        services.create_part_with_plan(
            seeded, drawings, "P-003", "دسته", source, two_roots
        )

    assert _snapshot(seeded, drawings) == before


def test_unknown_workstation_is_rejected_and_the_part_is_not_saved(seeded, tmp_path):
    drawings = tmp_path / "drawings"
    source = _source_pdf(tmp_path)
    before = _snapshot(seeded, drawings)
    steps = _chain()
    steps[2]["workstation_id"] = 999

    with pytest.raises(services.ValidationError):
        services.create_part_with_plan(seeded, drawings, "P-003", "دسته", source, steps)

    assert _snapshot(seeded, drawings) == before


def test_failure_midway_leaves_no_part_no_steps_and_no_file(
    seeded, tmp_path, monkeypatch
):
    drawings = tmp_path / "drawings"
    source = _source_pdf(tmp_path)
    original = db.insert_opc_step
    calls = {"count": 0}

    def failing_insert(*args, **kwargs):
        calls["count"] += 1
        if calls["count"] == 3:
            raise RuntimeError("simulated failure")
        return original(*args, **kwargs)

    monkeypatch.setattr(db, "insert_opc_step", failing_insert)
    before = _snapshot(seeded, drawings)

    with pytest.raises(RuntimeError):
        services.create_part_with_plan(
            seeded, drawings, "P-003", "دسته", source, _chain()
        )

    assert _snapshot(seeded, drawings) == before


def test_failed_copy_rolls_back_the_part_and_leaves_no_partial_file(
    seeded, tmp_path, monkeypatch
):
    drawings = tmp_path / "drawings"
    source = _source_pdf(tmp_path)

    def failing_copy(src, dst):
        dst.write_bytes(b"%PD")  # a half-written file, then the failure
        raise OSError("disk full")

    monkeypatch.setattr(services.shutil, "copy2", failing_copy)
    before = _snapshot(seeded, drawings)

    with pytest.raises(services.ValidationError):
        services.create_part_with_plan(
            seeded, drawings, "P-003", "دسته", source, _tree()
        )

    assert _snapshot(seeded, drawings) == before
