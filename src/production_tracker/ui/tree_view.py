"""Flet rendering of a process tree: connector canvas below, step cards above.

The positions come from tree_layout.compute_layout. Rows are read with
row["key"], so any mapping works (the services return plain dicts).

A tree wider than the space it sits in scrolls sideways and starts at its middle.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import Any

import flet as ft
import flet.canvas as cv

from production_tracker.ui import theme, trace
from production_tracker.ui.tree_layout import Positions, Step, compute_layout

FONT_FAMILY_FALLBACK: list[str] = theme.FONT_FALLBACK

PERSIAN_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")

# Visual constants of the tree (card size and gaps are build_tree_view arguments).
CANVAS_PADDING = theme.TREE_CANVAS_PADDING
CARD_BGCOLOR = theme.COLOR_CARD
CARD_BORDER_COLOR = theme.COLOR_CARD_BORDER
CARD_RADIUS = theme.TREE_CARD_RADIUS
CARD_PADDING = theme.TREE_CARD_PADDING
CARD_ROW_SPACING = theme.TREE_CARD_ROW_SPACING
CARD_SHADOW_COLOR = theme.COLOR_TREE_SHADOW
CARD_SHADOW_BLUR = theme.TREE_CARD_SHADOW_BLUR
ACCENT_WIDTH = theme.TREE_ACCENT_WIDTH
CHIP_BGCOLOR = theme.COLOR_TREE_CHIP_BG
CHIP_PADDING_H = theme.TREE_CHIP_PADDING_H
CHIP_PADDING_V = theme.TREE_CHIP_PADDING_V
DIVIDER_COLOR = theme.COLOR_ROW_LINE
TEXT_COLOR = theme.COLOR_TREE_TEXT
MUTED_TEXT_COLOR = theme.COLOR_TREE_TEXT_MUTED
SCRAP_COLOR = theme.COLOR_TREE_SCRAP
# Neutral bar on the right edge of a card without a status (plan tree)
PLAN_BAR_COLOR = theme.COLOR_TREE_PLAN_BAR
CONNECTOR_COLOR = theme.COLOR_TREE_CONNECTOR
CONNECTOR_WIDTH = theme.TREE_CONNECTOR_WIDTH
FONT_SIZE_CHIP = theme.TREE_FS_CHIP
FONT_SIZE_BADGE = theme.TREE_FS_BADGE
FONT_SIZE_WORKSTATION = theme.TREE_FS_WORKSTATION
FONT_SIZE_DESCRIPTION = theme.TREE_FS_DESCRIPTION
FONT_SIZE_DETAIL = theme.TREE_FS_DETAIL
# Cards that fit their content: Flet cannot measure text before it is drawn, so the
# height is estimated. Fixed part = padding, step chip, workstation name, row gaps.
PLAN_CARD_FIXED_HEIGHT = 86
PLAN_LINE_HEIGHT = FONT_SIZE_DESCRIPTION * 1.6
# Average width of a Persian character as a share of the font size
PLAN_CHAR_WIDTH_RATIO = 0.5


def _wrapped_lines(text: str, width: float) -> int:
    """Estimate how many lines a description takes in a box `width` wide (at least 1)."""
    chars_per_line = max(
        1, int(width / (FONT_SIZE_DESCRIPTION * PLAN_CHAR_WIDTH_RATIO))
    )
    lines = 1
    used = 0
    for word in text.split():
        if used == 0:
            used = len(word)
        elif used + 1 + len(word) <= chars_per_line:
            used += 1 + len(word)
        else:
            lines += 1
            used = len(word)
        # A word longer than a line is broken over several lines
        if used > chars_per_line:
            lines += (used - 1) // chars_per_line
            used = used % chars_per_line or chars_per_line
    return lines


def plan_card_height(description: str, node_width: float) -> float:
    """Estimated height of a card without a status: fixed parts plus the description."""
    text_width = node_width - 2 * CARD_PADDING - ACCENT_WIDTH
    return PLAN_CARD_FIXED_HEIGHT + _wrapped_lines(description, text_width) * (
        PLAN_LINE_HEIGHT
    )


def _stack_rows(
    positions: Positions,
    heights: Mapping[int, float],
    row_height: float,
    v_gap: float,
) -> tuple[Positions, float]:
    """Re-stack the rows of a layout so each row is as tall as its tallest card.

    `positions` came from a layout whose rows are `row_height` apart (card height
    plus gap). Returns the new positions (x is kept, cards are top-aligned in their
    row) and the total height of the tree.
    """
    depth_of = {
        step_no: round(y / row_height) for step_no, (_x, y) in positions.items()
    }
    row_heights: dict[int, float] = {}
    for step_no, depth in depth_of.items():
        row_heights[depth] = max(row_heights.get(depth, 0), heights[step_no])
    tops: dict[int, float] = {}
    top = 0.0
    for depth in sorted(row_heights):
        tops[depth] = top
        top += row_heights[depth] + v_gap
    stacked = {
        step_no: (x, tops[depth_of[step_no]]) for step_no, (x, _y) in positions.items()
    }
    return stacked, top - v_gap


def centered_scroll_offset(content_width: float, viewport_width: float) -> float:
    """Scroll offset that shows the middle of the content; 0 if it already fits."""
    return max(content_width - viewport_width, 0) / 2


def build_tree_view(
    steps: Sequence[Step],
    node_width: float = theme.TREE_NODE_WIDTH,
    node_height: float = theme.TREE_NODE_HEIGHT,
    h_gap: float = theme.TREE_H_GAP,
    v_gap: float = theme.TREE_V_GAP,
    on_step_click: Callable[[int], None] | None = None,
    show_status: bool = True,
    auto_height: bool = False,
) -> ft.Control:
    """Build a two-layer tree: connector canvas below, step cards above.

    The fonts in ``theme.FONT_FILES`` must be registered on the page before the tree
    is shown.

    With ``show_status=False`` the cards show only the step number, workstation and
    description, and the rows need no ``status`` key (a plan without an order).

    With ``auto_height=True`` (only for cards without a status) every card is as tall
    as its description needs and ``node_height`` is ignored; each row of the tree is
    as tall as its tallest card. Otherwise all cards have the height ``node_height``.

    The tree is exactly as large as its layout. When it is wider than the space it
    sits in, it scrolls sideways and starts centered; a narrower tree stays centered.
    """
    if auto_height and show_status:
        raise ValueError("auto_height is only for cards without a status")
    if show_status:
        _validate_statuses(steps)
    if auto_height:
        heights = {
            step["step_no"]: plan_card_height(step["description"], node_width)
            for step in steps
        }
        # Lay out with the tallest card, then stack the rows by their real heights.
        row_height = max(heights.values()) + v_gap
        positions, width, _ = compute_layout(
            steps, node_width, row_height - v_gap, h_gap, v_gap
        )
        positions, height = _stack_rows(positions, heights, row_height, v_gap)
    else:
        heights = {step["step_no"]: node_height for step in steps}
        positions, width, height = compute_layout(
            steps, node_width, node_height, h_gap, v_gap
        )
    padding = CANVAS_PADDING
    stack_width = width + 2 * padding
    stack_height = height + 2 * padding

    canvas = cv.Canvas(
        shapes=_build_connectors(steps, positions, node_width, heights),
        width=stack_width,
        height=stack_height,
    )
    cards = [
        _build_card(
            step,
            positions[step["step_no"]],
            node_width,
            heights[step["step_no"]],
            on_step_click,
            show_status,
            fit_description=auto_height,
        )
        for step in steps
    ]
    stack = ft.Stack(
        controls=[canvas, *cards],
        width=stack_width,
        height=stack_height,
    )

    # The holder is as wide as the viewport (or the tree, if wider) and centers the
    # tree, so a narrow tree sits in the middle and a wide one scrolls inside the Row.
    holder = ft.Container(
        content=stack, width=stack_width, alignment=ft.Alignment(0, 0)
    )
    scroller = ft.Row(
        controls=[holder],
        scroll=ft.ScrollMode.AUTO,
        spacing=0,
        vertical_alignment=ft.CrossAxisAlignment.START,
    )
    last_viewport = {"width": None}

    async def on_viewport_change(e: ft.LayoutSizeChangeEvent) -> None:
        """Fit the holder to the viewport and move the scroll to the tree's middle."""
        if e.width == last_viewport["width"]:
            return
        last_viewport["width"] = e.width
        try:
            holder.width = max(stack_width, e.width)
            holder.update()
            await scroller.scroll_to(
                offset=centered_scroll_offset(stack_width, e.width)
            )
        except Exception as error:  # noqa: BLE001 - last-resort handler, like guard
            trace.err("TREE_VIEW.SCROLL", error)

    return ft.Container(content=scroller, on_size_change=on_viewport_change)


def _build_connectors(
    steps: Sequence[Step],
    positions: Positions,
    node_width: float,
    heights: Mapping[int, float],
) -> list[cv.Path]:
    """Draw square elbow connectors from every parent down to its children."""
    # Must equal the offset used in _build_card, or the lines miss the cards.
    padding = CANVAS_PADDING
    paint = ft.Paint(
        color=CONNECTOR_COLOR,
        stroke_width=CONNECTOR_WIDTH,
        style=ft.PaintingStyle.STROKE,
    )
    children: dict[int, list[Step]] = {}
    for step in steps:
        parent_no = step["previous_step_no"]
        if parent_no is not None:
            children.setdefault(parent_no, []).append(step)

    paths: list[cv.Path] = []
    for parent_no, kids in children.items():
        parent_x, parent_y = positions[parent_no]
        start_x = parent_x + node_width / 2 + padding
        start_y = parent_y + heights[parent_no] + padding
        child_top = positions[kids[0]["step_no"]][1] + padding
        child_xs = [
            positions[kid["step_no"]][0] + node_width / 2 + padding for kid in kids
        ]

        # Shape: a stem down from the parent, a horizontal bus at bus_y spanning the
        # outer children, then a drop to each child. One child gets a straight line
        # because its x equals the parent's x.
        elements: list[Any] = [cv.Path.MoveTo(start_x, start_y)]
        if len(kids) == 1:
            elements.append(cv.Path.LineTo(child_xs[0], child_top))
        else:
            bus_y = (start_y + child_top) / 2
            elements.append(cv.Path.LineTo(start_x, bus_y))
            elements.append(cv.Path.MoveTo(min(child_xs), bus_y))
            elements.append(cv.Path.LineTo(max(child_xs), bus_y))
            for child_x in child_xs:
                elements.append(cv.Path.MoveTo(child_x, bus_y))
                elements.append(cv.Path.LineTo(child_x, child_top))
        paths.append(cv.Path(elements=elements, paint=paint))
    return paths


def _click_handler(
    step_no: int,
    on_step_click: Callable[[int], None] | None,
) -> Callable[[ft.Event[ft.Container]], None] | None:
    """Return a handler that reports the clicked step number, or None without a callback."""
    if on_step_click is None:
        return None

    def handle_click(event: ft.Event[ft.Container]) -> None:
        on_step_click(step_no)

    return handle_click


def _build_card(
    step: Step,
    position: tuple[float, float],
    node_width: float,
    node_height: float,
    on_step_click: Callable[[int], None] | None,
    show_status: bool,
    fit_description: bool = False,
) -> ft.Container:
    """Build one absolutely positioned step card; the bar is the status accent or neutral."""
    # Must equal the offset used in _build_connectors, or the lines miss the cards.
    padding = CANVAS_PADDING
    # None means "no status": no badge, no status color and no recorded values
    accent = theme.STATUS_COLORS[step["status"]] if show_status else None
    rows: list[ft.Control] = [
        _card_header(step, accent),
        _text(
            step["workstation_name"],
            size=FONT_SIZE_WORKSTATION,
            weight=ft.FontWeight.BOLD,
            max_lines=1,
        ),
        _text(
            step["description"],
            size=FONT_SIZE_DESCRIPTION,
            color=MUTED_TEXT_COLOR,
            max_lines=None if fit_description else 2,
        ),
    ]
    if show_status and step["status"] == "done":
        details = [
            line
            for line in (_operator_line(step), _quantity_line(step))
            if line is not None
        ]
        if details:
            rows.append(ft.Container(height=1, bgcolor=DIVIDER_COLOR))
            rows.extend(details)

    row_controls: list[ft.Control] = [
        ft.Container(
            content=ft.Column(
                controls=rows,
                spacing=CARD_ROW_SPACING,
                tight=True,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            ),
            padding=CARD_PADDING,
            expand=True,
        )
    ]
    # Same bar as a status card; a plan card gets the neutral color. The card clips
    # it, so its outer corners follow the card and its inner edge stays straight.
    bar_color = accent if accent is not None else PLAN_BAR_COLOR
    row_controls.append(ft.Container(width=ACCENT_WIDTH, bgcolor=bar_color))

    x, y = position
    return ft.Container(
        left=x + padding,
        top=y + padding,
        width=node_width,
        height=node_height,
        bgcolor=CARD_BGCOLOR,
        border=ft.Border.all(1, CARD_BORDER_COLOR),
        border_radius=CARD_RADIUS,
        shadow=ft.BoxShadow(
            spread_radius=0,
            blur_radius=CARD_SHADOW_BLUR,
            color=CARD_SHADOW_COLOR,
            offset=ft.Offset(0, 1),
        ),
        clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
        on_click=_click_handler(step["step_no"], on_step_click),
        content=ft.Row(
            controls=row_controls,
            spacing=0,
            vertical_alignment=ft.CrossAxisAlignment.STRETCH,
        ),
    )


def _card_header(step: Step, accent: str | None) -> ft.Row:
    """Build the step chip (right) and, when accent is set, the status badge (left)."""
    chip = ft.Container(
        padding=ft.Padding.symmetric(
            horizontal=CHIP_PADDING_H, vertical=CHIP_PADDING_V
        ),
        bgcolor=CHIP_BGCOLOR,
        border_radius=theme.SMALL_RADIUS,
        content=_text(
            f"مرحله {_fa(step['step_no'])}",
            size=FONT_SIZE_CHIP,
            color=TEXT_COLOR,
            weight=ft.FontWeight.BOLD,
        ),
    )
    if accent is None:
        return ft.Row(
            controls=[chip],
            alignment=ft.MainAxisAlignment.END,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )
    badge_bg, badge_text = theme.STATUS_BADGE_COLORS[step["status"]]
    dot = ft.Container(width=5, height=5, bgcolor=accent, border_radius=3)
    badge = ft.Container(
        padding=ft.Padding.symmetric(horizontal=9, vertical=3),
        bgcolor=badge_bg,
        border_radius=20,
        content=ft.Row(
            controls=[
                _text(
                    theme.STATUS_LABELS[step["status"]],
                    size=FONT_SIZE_BADGE,
                    color=badge_text,
                    weight=ft.FontWeight.BOLD,
                ),
                dot,
            ],
            spacing=5,
            tight=True,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
    )
    return ft.Row(
        controls=[badge, chip],
        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
    )


def _operator_line(step: Step) -> ft.Text | None:
    """Build the operator row (muted label, bold name), or None without an operator."""
    operator = _operator_name(step)
    if operator is None:
        return None
    size = FONT_SIZE_DETAIL
    return _span_text(
        [
            ft.TextSpan(
                "اپراتور: ", style=_span_style(size=size, color=MUTED_TEXT_COLOR)
            ),
            ft.TextSpan(
                operator,
                style=_span_style(
                    size=size,
                    color=TEXT_COLOR,
                    weight=ft.FontWeight.BOLD,
                ),
            ),
        ],
    )


def _quantity_line(step: Step) -> ft.Text | None:
    """Build the input/output/scrap row, or None when quantities are unknown."""
    input_qty = step["input_qty"]
    output_qty = step["output_qty"]
    if input_qty is None or output_qty is None:
        return None
    size = FONT_SIZE_DETAIL
    text_color = TEXT_COLOR
    spans = [
        ft.TextSpan("ورودی ", style=_span_style(size=size, color=text_color)),
        ft.TextSpan(
            _fa(input_qty),
            style=_span_style(size=size, color=text_color, weight=ft.FontWeight.BOLD),
        ),
        ft.TextSpan(" ← خروجی ", style=_span_style(size=size, color=text_color)),
        ft.TextSpan(
            _fa(output_qty),
            style=_span_style(size=size, color=text_color, weight=ft.FontWeight.BOLD),
        ),
    ]
    scrap_qty = step["scrap_qty"]
    if scrap_qty is not None:
        has_scrap = scrap_qty > 0
        spans.extend(
            [
                ft.TextSpan(
                    " · ضایعات ", style=_span_style(size=size, color=text_color)
                ),
                ft.TextSpan(
                    _fa(scrap_qty),
                    style=_span_style(
                        size=size,
                        color=SCRAP_COLOR if has_scrap else text_color,
                        weight=ft.FontWeight.BOLD,
                    ),
                ),
            ]
        )
    return _span_text(spans)


def _font_family(weight: ft.FontWeight | None) -> str:
    """Pick the configured face; Flet registers one static font file per family name."""
    return theme.FONT_FAMILY_BOLD if weight == ft.FontWeight.BOLD else theme.FONT_FAMILY


def _span_style(
    *,
    size: float,
    color: str,
    weight: ft.FontWeight | None = None,
) -> ft.TextStyle:
    """Build a text style carrying the configured font stack."""
    return ft.TextStyle(
        size=size,
        color=color,
        weight=weight,
        font_family=_font_family(weight),
        font_family_fallback=FONT_FAMILY_FALLBACK,
    )


def _span_text(spans: list[ft.TextSpan]) -> ft.Text:
    """Build one right-aligned RTL line from mixed-style spans."""
    return ft.Text(
        spans=spans,
        max_lines=1,
        no_wrap=True,
        overflow=ft.TextOverflow.ELLIPSIS,
        rtl=True,
        text_align=ft.TextAlign.RIGHT,
        font_family=theme.FONT_FAMILY,
        font_family_fallback=FONT_FAMILY_FALLBACK,
    )


def _operator_name(step: Step) -> str | None:
    """Join the operator's name parts, or None when the step has no operator."""
    parts = [part for part in (step["first_name"], step["last_name"]) if part]
    return " ".join(parts) if parts else None


def _fa(value: int | str) -> str:
    """Render a number with Persian-Indic digits; display only, data stays unchanged."""
    return str(value).translate(PERSIAN_DIGITS)


def _text(
    value: str,
    *,
    size: float,
    color: str | None = None,
    weight: ft.FontWeight | None = None,
    max_lines: int | None = None,
) -> ft.Text:
    """Build a right-aligned Persian text line with the configured font stack."""
    return ft.Text(
        value,
        size=size,
        color=color if color is not None else TEXT_COLOR,
        weight=weight,
        max_lines=max_lines,
        no_wrap=max_lines == 1,
        overflow=ft.TextOverflow.ELLIPSIS if max_lines else ft.TextOverflow.CLIP,
        rtl=True,
        text_align=ft.TextAlign.RIGHT,
        font_family=_font_family(weight),
        font_family_fallback=FONT_FAMILY_FALLBACK,
    )


def _validate_statuses(steps: Sequence[Step]) -> None:
    """Raise a clear ValueError when a row carries a status the renderer cannot draw."""
    allowed = sorted(theme.STATUS_LABELS)
    for step in steps:
        status = step["status"]
        if status not in theme.STATUS_LABELS:
            raise ValueError(
                f"step {step['step_no']} has unknown status {status!r}; expected one of {allowed}"
            )
