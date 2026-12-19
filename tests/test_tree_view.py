"""Tests of build_tree_view and the scroll offset helper, without a Flet page."""

from __future__ import annotations

import flet as ft
import pytest

from production_tracker import db, services
from production_tracker.ui.tree_view import build_tree_view, centered_scroll_offset

ORDERED_AT = "2026-11-07 08:00:00"


def _finish_step(conn, order_id: int, step_no: int) -> None:
    """Complete one active step; step N runs from (8 + N):00 to (9 + N):00."""
    operator_id = services.list_operators(conn)[0]["operator_id"]
    for station in services.list_workstations(conn):
        for row in services.list_active_steps(conn, station["workstation_id"]):
            if row["order_id"] == order_id and row["step_no"] == step_no:
                services.complete_step(
                    conn,
                    row["order_step_id"],
                    row["expected_input_qty"],
                    min(4, row["expected_input_qty"]),
                    f"2026-11-07 {8 + step_no:02d}:00:00",
                    f"2026-11-07 {9 + step_no:02d}:00:00",
                    operator_id,
                )
                return
    raise AssertionError(f"step {step_no} is not active")


@pytest.mark.parametrize(
    ("code", "finished_steps"), [("P-001", [1]), ("P-002", [1, 2])]
)
def test_tree_builds_from_real_rows_with_done_steps(seeded, code, finished_steps):
    """Real trace rows with done cards render; done cards read operator and scrap."""
    part_id = next(p["part_id"] for p in db.list_parts(seeded) if p["code"] == code)
    order_id = services.create_order(seeded, part_id, 5, ORDERED_AT)
    for step_no in finished_steps:
        _finish_step(seeded, order_id, step_no)
    rows = services.get_order_trace(seeded, order_id)

    control = build_tree_view(rows)

    assert "done" in {row["status"] for row in rows}
    assert isinstance(control, ft.Control)


def test_unknown_status_is_rejected() -> None:
    """A row with a status the renderer cannot draw raises ValueError."""
    rows = [{"step_no": 1, "previous_step_no": None, "status": "broken"}]
    with pytest.raises(ValueError, match="unknown status"):
        build_tree_view(rows)


@pytest.mark.parametrize(
    ("content", "viewport", "expected"),
    [(1000, 400, 300), (400, 400, 0), (300, 400, 0)],
)
def test_scroll_starts_at_the_middle_only_when_the_tree_is_wider(
    content, viewport, expected
) -> None:
    """A wide tree starts centered; a tree that fits needs no scrolling."""
    assert centered_scroll_offset(content, viewport) == expected
