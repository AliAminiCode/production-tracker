"""Flet rendering of a process tree: connector canvas below, step cards above.

The positions come from tree_layout.compute_layout. Rows are read with
row["key"], so any mapping works (the services return plain dicts).

A tree wider than the space it sits in scrolls sideways and starts at its middle.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

import flet as ft
import flet.canvas as cv

from production_tracker.ui import theme, trace
from production_tracker.ui.tree_layout import Positions, Step, compute_layout

FONT_FAMILY_FALLBACK: list[str] = ["Segoe UI"]

PERSIAN_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")

# Visual constants of the tree (card size and gaps are build_tree_view arguments).
CANVAS_PADDING = 24
CARD_BGCOLOR = "#FFFFFC"
CARD_BORDER_COLOR = "#D9D7CF"
CARD_RADIUS = 8
CARD_PADDING = 12
CARD_ROW_SPACING = 4
CARD_SHADOW_COLOR = "#17000000"
CARD_SHADOW_BLUR = 6
ACCENT_WIDTH = 4
CHIP_BGCOLOR = "#F1F0EA"
DIVIDER_COLOR = "#E5E3DB"
TEXT_COLOR = "#2B2B33"
MUTED_TEXT_COLOR = "#6F6F78"
SCRAP_COLOR = "#C2610A"
CONNECTOR_COLOR = "#5A5A64"
CONNECTOR_WIDTH = 2
FONT_SIZE_CHIP = 10
FONT_SIZE_BADGE = 10
FONT_SIZE_WORKSTATION = 15
FONT_SIZE_DESCRIPTION = 12
FONT_SIZE_DETAIL = 10.5
STATUS_COLORS: dict[str, str] = {
    "locked": "#6E6E76",
    "active": "#1D5FA8",
    "done": "#1F6B45",
}
# (background, text) of the soft status badge on a card
STATUS_BADGE_COLORS: dict[str, tuple[str, str]] = {
    "locked": ("#ECEAE5", "#55555D"),
    "active": ("#E6EEFA", "#1D5FA8"),
    "done": ("#E3F1E9", "#1F6B45"),
}


def centered_scroll_offset(content_width: float, viewport_width: float) -> float:
    """Scroll offset that shows the middle of the content; 0 if it already fits."""
    return max(content_width - viewport_width, 0) / 2


def build_tree_view(
    steps: Sequence[Step],
    node_width: float = 240,
    node_height: float = 150,
    h_gap: float = 32,
    v_gap: float = 64,
    on_step_click: Callable[[int], None] | None = None,
    show_status: bool = True,
) -> ft.Control:
    """Build a two-layer tree: connector canvas below, step cards above.

    The fonts in ``theme.FONT_FILES`` must be registered on the page before the tree
    is shown.

    With ``show_status=False`` the cards show only the step number, workstation and
    description, and the rows need no ``status`` key (a plan without an order).

    The tree is exactly as large as its layout. When it is wider than the space it
    sits in, it scrolls sideways and starts centered; a narrower tree stays centered.
    """
    if show_status:
        _validate_statuses(steps)
    positions, width, height = compute_layout(
        steps, node_width, node_height, h_gap, v_gap
    )
    padding = CANVAS_PADDING
    stack_width = width + 2 * padding
    stack_height = height + 2 * padding

    canvas = cv.Canvas(
        shapes=_build_connectors(steps, positions, node_width, node_height),
        width=stack_width,
        height=stack_height,
    )
    cards = [
        _build_card(
            step,
            positions[step["step_no"]],
            node_width,
            node_height,
            on_step_click,
            show_status,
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
    node_height: float,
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
        start_y = parent_y + node_height + padding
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
) -> ft.Container:
    """Build one absolutely positioned step card; the status accent is optional."""
    # Must equal the offset used in _build_connectors, or the lines miss the cards.
    padding = CANVAS_PADDING
    # None means "no status": no badge, no accent bar and no recorded values
    accent = STATUS_COLORS[step["status"]] if show_status else None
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
            max_lines=2,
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
    if accent is not None:
        row_controls.append(ft.Container(width=ACCENT_WIDTH, bgcolor=accent))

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
        padding=ft.Padding.symmetric(horizontal=8, vertical=3),
        bgcolor=CHIP_BGCOLOR,
        border_radius=6,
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
    badge_bg, badge_text = STATUS_BADGE_COLORS[step["status"]]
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
