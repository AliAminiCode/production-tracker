"""Pure layout of a process tree: step rows in, card positions out.

No Flet and no SQL here, so it is easy to test.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Mapping, Sequence
from typing import Any

Step = Mapping[str, Any]
Positions = dict[int, tuple[float, float]]


def compute_layout(
    steps: Sequence[Step],
    node_width: float,
    node_height: float,
    h_gap: float,
    v_gap: float,
) -> tuple[Positions, float, float]:
    """Lay a process tree out top-to-bottom.

    Uses only ``step_no`` and ``previous_step_no`` from each row. Returns the
    top-left position of every card keyed by step_no, plus the total canvas width
    and height. Leaves fill consecutive columns; siblings are visited in descending
    step_no order, so in the RTL tree the lowest step_no sits rightmost. Every
    parent is centered above the midpoint of its leftmost and rightmost child.
    """
    _validate_parent_references(steps)
    root_step_no = _find_root_step_no(steps)
    children = _group_children(steps)
    depths = _compute_depths(root_step_no, children)
    if len(depths) != len(steps):
        raise ValueError(
            "steps do not form one tree: a cycle is not reachable from the root"
        )

    # Leaves get consecutive columns in pre-order, so subtrees never overlap sideways.
    leaf_order = [
        step_no
        for step_no in _preorder_step_nos(root_step_no, children)
        if step_no not in children
    ]
    leaf_columns = {step_no: column for column, step_no in enumerate(leaf_order)}
    column_width = node_width + h_gap
    row_height = node_height + v_gap

    positions: Positions = {}
    # Deepest rows first, so a parent can read the final x of all its children.
    for step in sorted(steps, key=lambda row: depths[row["step_no"]], reverse=True):
        step_no = step["step_no"]
        siblings = children.get(step_no, [])
        if siblings:
            first_x = positions[siblings[0]["step_no"]][0]
            last_x = positions[siblings[-1]["step_no"]][0]
            # Centered above its first and last child, so the connector bus is symmetric.
            x = (first_x + last_x) / 2
        else:
            x = leaf_columns[step_no] * column_width
        positions[step_no] = (float(x), float(depths[step_no] * row_height))

    width = max(x + node_width for x, _ in positions.values())
    height = max(y + node_height for _, y in positions.values())
    return positions, float(width), float(height)


def _validate_parent_references(steps: Sequence[Step]) -> None:
    """Raise ValueError when a step points at a parent that does not exist."""
    known_step_nos = {step["step_no"] for step in steps}
    for step in steps:
        parent_no = step["previous_step_no"]
        if parent_no is not None and parent_no not in known_step_nos:
            raise ValueError(
                f"step {step['step_no']} references missing parent {parent_no}"
            )


def _find_root_step_no(steps: Sequence[Step]) -> int:
    """Return the step_no of the only step without a parent."""
    root_step_nos = [
        step["step_no"] for step in steps if step["previous_step_no"] is None
    ]
    if len(root_step_nos) != 1:
        raise ValueError(f"expected exactly one root step, found {len(root_step_nos)}")
    return root_step_nos[0]


def _group_children(steps: Sequence[Step]) -> dict[int, list[Step]]:
    """Group steps by parent step_no, ordering siblings by descending step_no (RTL)."""
    children: dict[int, list[Step]] = {}
    for step in steps:
        parent_no = step["previous_step_no"]
        if parent_no is not None:
            children.setdefault(parent_no, []).append(step)
    for siblings in children.values():
        siblings.sort(key=lambda row: row["step_no"], reverse=True)
    return children


def _compute_depths(
    root_step_no: int, children: dict[int, list[Step]]
) -> dict[int, int]:
    """Breadth-first depth (row index) of every step reachable from the root."""
    depths = {root_step_no: 0}
    queue: deque[int] = deque([root_step_no])
    while queue:
        step_no = queue.popleft()
        for child in children.get(step_no, []):
            child_no = child["step_no"]
            depths[child_no] = depths[step_no] + 1
            queue.append(child_no)
    return depths


def _preorder_step_nos(root_step_no: int, children: dict[int, list[Step]]) -> list[int]:
    """Iterative pre-order walk; siblings are visited left to right."""
    order: list[int] = []
    stack: list[int] = [root_step_no]
    while stack:
        step_no = stack.pop()
        order.append(step_no)
        stack.extend(child["step_no"] for child in reversed(children.get(step_no, [])))
    return order
