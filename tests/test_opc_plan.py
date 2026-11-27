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


def _snapshot(conn):
    """What a rejected call must leave untouched: the part codes and all plan steps."""
    codes = [part["code"] for part in db.list_parts(conn)]
    step_count = conn.execute("SELECT COUNT(*) FROM opc_steps").fetchone()[0]
    return codes, step_count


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


def test_part_and_plan_are_saved_with_stripped_values(seeded):
    part_id = services.create_part_with_plan(
        seeded, "  P-003 ", " دسته ", " handle.pdf ", _tree()
    )

    row = seeded.execute("SELECT * FROM parts WHERE part_id = ?", (part_id,)).fetchone()
    assert (row["code"], row["name"], row["drawing_pdf_path"]) == (
        "P-003",
        "دسته",
        "handle.pdf",
    )


def test_part_with_plan_links_steps_to_their_parents(seeded):
    part_id = services.create_part_with_plan(
        seeded, "P-003", "دسته", "handle.pdf", _tree()
    )

    saved = _saved_steps(seeded, part_id)
    assert len(saved) == 4
    assert saved[1]["parent_step_id"] is None
    assert saved[2]["parent_step_id"] == saved[1]["step_id"]
    assert saved[3]["parent_step_id"] == saved[2]["step_id"]
    assert saved[4]["parent_step_id"] == saved[2]["step_id"]


def test_part_with_a_root_only_plan_is_accepted(seeded):
    part_id = services.create_part_with_plan(
        seeded, "P-003", "دسته", "handle.pdf", [_step(1, None)]
    )

    assert len(db.get_opc_steps(seeded, part_id)) == 1


def test_part_created_with_a_plan_can_be_ordered(seeded):
    part_id = services.create_part_with_plan(
        seeded, "P-003", "دسته", "handle.pdf", _tree()
    )

    order_id = services.create_order(seeded, part_id, 5)

    statuses = [row["status"] for row in services.get_order_trace(seeded, order_id)]
    assert statuses[0] == db.STATUS_ACTIVE
    assert statuses[1:] == [db.STATUS_LOCKED] * 3


@pytest.mark.parametrize(
    ("code", "name", "path"),
    [
        ("", "دسته", "handle.pdf"),
        ("P-003", "   ", "handle.pdf"),
        ("P-003", "دسته", None),
        ("P-003", "دسته", "../handle.pdf"),
    ],
)
def test_bad_part_field_is_rejected_and_nothing_is_saved(seeded, code, name, path):
    before = _snapshot(seeded)

    with pytest.raises(services.ValidationError):
        services.create_part_with_plan(seeded, code, name, path, _tree())

    assert _snapshot(seeded) == before


def test_duplicate_part_code_is_rejected_and_nothing_is_saved(seeded):
    before = _snapshot(seeded)

    with pytest.raises(services.ValidationError):
        services.create_part_with_plan(seeded, "P-001", "دسته", "handle.pdf", _tree())

    assert _snapshot(seeded) == before


@pytest.mark.parametrize("path", ["body_polisher.pdf", "BODY_Polisher.PDF"])
def test_drawing_used_by_another_part_is_rejected_and_nothing_is_saved(seeded, path):
    before = _snapshot(seeded)

    with pytest.raises(services.ValidationError):
        services.create_part_with_plan(seeded, "P-003", "دسته", path, _tree())

    assert _snapshot(seeded) == before


def test_empty_plan_is_rejected_and_the_part_is_not_saved(seeded):
    before = _snapshot(seeded)

    with pytest.raises(services.ValidationError):
        services.create_part_with_plan(seeded, "P-003", "دسته", "handle.pdf", [])

    assert _snapshot(seeded) == before


def test_broken_tree_is_rejected_and_the_part_is_not_saved(seeded):
    before = _snapshot(seeded)
    two_roots = [_step(1, None), _step(2, None)]

    with pytest.raises(services.ValidationError):
        services.create_part_with_plan(seeded, "P-003", "دسته", "handle.pdf", two_roots)

    assert _snapshot(seeded) == before


def test_unknown_workstation_is_rejected_and_the_part_is_not_saved(seeded):
    before = _snapshot(seeded)
    steps = _chain()
    steps[2]["workstation_id"] = 999

    with pytest.raises(services.ValidationError):
        services.create_part_with_plan(seeded, "P-003", "دسته", "handle.pdf", steps)

    assert _snapshot(seeded) == before


def test_failure_midway_leaves_no_part_and_no_steps(seeded, monkeypatch):
    original = db.insert_opc_step
    calls = {"count": 0}

    def failing_insert(*args, **kwargs):
        calls["count"] += 1
        if calls["count"] == 3:
            raise RuntimeError("simulated failure")
        return original(*args, **kwargs)

    monkeypatch.setattr(db, "insert_opc_step", failing_insert)
    before = _snapshot(seeded)

    with pytest.raises(RuntimeError):
        services.create_part_with_plan(seeded, "P-003", "دسته", "handle.pdf", _chain())

    assert _snapshot(seeded) == before
