"""Layout tests for ui.tree_layout.compute_layout; they need no Flet."""

from __future__ import annotations

import pytest

from production_tracker import db, services
from production_tracker.ui.tree_layout import Step, compute_layout


def test_chain_positions() -> None:
    """Every step of a chain sits in the same column, one row below the previous."""
    steps: list[Step] = [
        {"step_no": 1, "previous_step_no": None},
        {"step_no": 2, "previous_step_no": 1},
        {"step_no": 3, "previous_step_no": 2},
    ]
    positions, width, height = compute_layout(
        steps, node_width=100, node_height=50, h_gap=20, v_gap=10
    )
    assert positions[1] == (0.0, 0.0)
    assert positions[1][0] == positions[2][0] == positions[3][0] == 0.0
    assert [positions[step_no][1] for step_no in (1, 2, 3)] == [0.0, 60.0, 120.0]
    assert (width, height) == (100.0, 170.0)


def test_binary_tree_positions() -> None:
    """Leaves fill columns with the highest step_no leftmost; each parent is centered."""
    steps: list[Step] = [
        {"step_no": 1, "previous_step_no": None},
        {"step_no": 2, "previous_step_no": 1},
        {"step_no": 3, "previous_step_no": 1},
        {"step_no": 4, "previous_step_no": 2},
        {"step_no": 5, "previous_step_no": 2},
        {"step_no": 6, "previous_step_no": 3},
        {"step_no": 7, "previous_step_no": 3},
    ]
    positions, width, height = compute_layout(
        steps, node_width=100, node_height=50, h_gap=20, v_gap=10
    )
    assert [positions[step_no][0] for step_no in (7, 6, 5, 4)] == [
        0.0,
        120.0,
        240.0,
        360.0,
    ]
    for parent_no, left_no, right_no in ((2, 5, 4), (3, 7, 6), (1, 3, 2)):
        left_center = positions[left_no][0] + 50
        right_center = positions[right_no][0] + 50
        assert positions[parent_no][0] + 50 == (left_center + right_center) / 2
    assert [positions[step_no][1] for step_no in (1, 2, 4)] == [0.0, 60.0, 120.0]
    assert (width, height) == (460.0, 170.0)


def test_two_roots_raise_value_error() -> None:
    """A list with two parentless steps is rejected."""
    steps: list[Step] = [
        {"step_no": 1, "previous_step_no": None},
        {"step_no": 2, "previous_step_no": None},
    ]
    with pytest.raises(ValueError):
        compute_layout(steps, node_width=100, node_height=50, h_gap=20, v_gap=10)


def test_missing_parent_raises_value_error() -> None:
    """A step whose previous_step_no is unknown is rejected."""
    steps: list[Step] = [
        {"step_no": 1, "previous_step_no": None},
        {"step_no": 2, "previous_step_no": 1},
        {"step_no": 3, "previous_step_no": 99},
    ]
    with pytest.raises(ValueError):
        compute_layout(steps, node_width=100, node_height=50, h_gap=20, v_gap=10)


def test_unbalanced_tree_positions() -> None:
    """A root with a one-leaf branch and a three-leaf branch packs leaves right to left."""
    steps: list[Step] = [
        {"step_no": 1, "previous_step_no": None},
        {"step_no": 2, "previous_step_no": 1},
        {"step_no": 3, "previous_step_no": 1},
        {"step_no": 4, "previous_step_no": 2},
        {"step_no": 5, "previous_step_no": 3},
        {"step_no": 6, "previous_step_no": 3},
        {"step_no": 7, "previous_step_no": 3},
    ]
    positions, width, height = compute_layout(
        steps, node_width=100, node_height=50, h_gap=20, v_gap=10
    )
    assert [positions[step_no][0] for step_no in (7, 6, 5, 4)] == [
        0.0,
        120.0,
        240.0,
        360.0,
    ]
    # (parent, leftmost child, rightmost child): a parent spans its two outer children.
    for parent_no, left_no, right_no in ((2, 4, 4), (3, 7, 5), (1, 3, 2)):
        left_center = positions[left_no][0] + 50
        right_center = positions[right_no][0] + 50
        assert positions[parent_no][0] + 50 == (left_center + right_center) / 2
    assert positions[3][0] == 120.0
    assert positions[2][0] == 360.0
    assert positions[1][0] == 240.0
    assert (width, height) == (460.0, 170.0)


def test_fork_after_a_chain_positions() -> None:
    """In RTL order step 3 sits right of step 4; the parents stack above the leaves' midpoint."""
    steps: list[Step] = [
        {"step_no": 1, "previous_step_no": None},
        {"step_no": 2, "previous_step_no": 1},
        {"step_no": 3, "previous_step_no": 2},
        {"step_no": 4, "previous_step_no": 2},
    ]
    positions, width, height = compute_layout(
        steps, node_width=100, node_height=50, h_gap=20, v_gap=10
    )
    assert [positions[step_no][0] for step_no in (4, 3)] == [0.0, 120.0]
    assert positions[2][0] == 60.0
    assert positions[1][0] == 60.0
    assert [positions[step_no][1] for step_no in (1, 2, 3)] == [0.0, 60.0, 120.0]
    assert (width, height) == (220.0, 170.0)


def test_layout_accepts_real_trace_rows(seeded):
    """The rows of services.get_order_trace (sqlite3.Row) work as layout input."""
    part_id = next(p["part_id"] for p in db.list_parts(seeded) if p["code"] == "P-002")
    order_id = services.create_order(seeded, part_id, 5)
    rows = services.get_order_trace(seeded, order_id)

    positions, width, height = compute_layout(
        rows, node_width=100, node_height=50, h_gap=20, v_gap=10
    )

    assert [positions[step_no][0] for step_no in (4, 3)] == [0.0, 120.0]
    assert positions[2][0] == positions[1][0] == 60.0
    assert (width, height) == (220.0, 170.0)
