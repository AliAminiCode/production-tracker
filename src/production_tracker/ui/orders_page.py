"""Order page: choose a part and a quantity, create a production order.

How it works:
- The form checks only typing-level problems (nothing chosen, quantity not a number,
  quantity above the sanity limit). Everything else (part without a process plan, ...)
  comes back from services as a ValidationError and is shown in the banner at the top
  of the form.
- The page is rebuilt every time the user navigates to it, so an old success banner
  disappears automatically when the user leaves and comes back.
- Two columns sit side by side: on the right an intro box above the order form, on
  the left the step preview. Choosing a part fills the preview with that part's card
  (a plain-text tree of its steps);
  clearing the form brings back the "no part selected" placeholder.
"""

import flet as ft
import flet.canvas as cv

from production_tracker.ui import theme, trace
from production_tracker.ui import widgets as w

# Sanity limit for one order: catches typos like an extra zero before anything is saved
MAX_ORDER_QUANTITY = 10_000
# The quantity box is narrower than the part dropdown, as in the design
QUANTITY_BOX_WIDTH = 410
# Horizontal indent per tree level in the text diagram (the page reads right to left)
TREE_INDENT = 24

ROOT_STEP_NOTE = "مرحله‌ی ریشه پس از ثبت سفارش فعال می‌شود؛ سایر مرحله‌ها قفل می‌مانند."


def _dashed_box(content: ft.Control, height: int) -> ft.Container:
    """A white box with a dashed border; `content` is centered inside it.

    Flet borders can only be solid, so the dashes are drawn on a canvas under the
    content: a rounded rectangle with a dash pattern, resized to the box on layout.
    """
    paint = ft.Paint(
        color=theme.COLOR_CARD_BORDER,
        stroke_width=1.5,
        style=ft.PaintingStyle.STROKE,
        stroke_dash_pattern=[6, 4],
    )
    outline = cv.Rect(
        x=1,
        y=1,
        width=0,
        height=height - 2,
        border_radius=theme.TABLE_RADIUS,
        paint=paint,
    )

    def fit_outline(e) -> None:
        """Keep the dashed outline inside the canvas as the box is resized."""
        outline.width = max(e.width - 2, 0)
        outline.height = max(e.height - 2, 0)
        canvas.update()

    canvas = cv.Canvas(
        shapes=[outline], left=0, top=0, right=0, bottom=0, on_resize=fit_outline
    )
    content_layer = ft.Container(
        content=content,
        left=0,
        top=0,
        right=0,
        bottom=0,
        alignment=ft.Alignment(0, 0),
    )
    return ft.Container(
        content=ft.Stack([canvas, content_layer]),
        height=height,
        bgcolor=theme.COLOR_CARD,
        border_radius=theme.TABLE_RADIUS,
    )


def _preview_placeholder() -> ft.Control:
    """The preview body shown while no part is selected."""
    icon_box = ft.Container(
        content=ft.Icon(ft.Icons.SEARCH, size=18, color=theme.COLOR_TEXT_MUTED),
        width=52,
        height=52,
        bgcolor=theme.COLOR_TABLE_HEAD,
        border_radius=theme.TABLE_RADIUS,
        alignment=ft.Alignment(0, 0),
    )
    message = ft.Column(
        [
            icon_box,
            w.text(
                "هنوز قطعه‌ای انتخاب نشده است",
                theme.FS_BODY,
                True,
                align=ft.TextAlign.CENTER,
            ),
            w.text(
                "برای دیدن روند، یک قطعه را از فهرست انتخاب کنید.",
                theme.FS_SMALL,
                color=theme.COLOR_TEXT_MUTED,
                align=ft.TextAlign.CENTER,
            ),
        ],
        spacing=8,
        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        alignment=ft.MainAxisAlignment.CENTER,
    )
    return _dashed_box(message, height=250)


def _steps_with_depth(steps) -> list[tuple[object, int]]:
    """Order plan steps as a tree walk: each parent comes right before its children.

    Siblings are listed by ascending step_no. Returns (step row, depth) pairs.
    """
    children: dict[int | None, list] = {}
    for step in steps:
        children.setdefault(step["parent_step_id"], []).append(step)
    for siblings in children.values():
        siblings.sort(key=lambda row: row["step_no"])

    ordered: list[tuple[object, int]] = []
    # Iterative walk; reversed() so the smallest step_no is popped (shown) first
    stack = [(step, 0) for step in reversed(children.get(None, []))]
    while stack:
        step, depth = stack.pop()
        ordered.append((step, depth))
        stack.extend(
            (child, depth + 1) for child in reversed(children.get(step["step_id"], []))
        )
    return ordered


def _tree_line(step, depth: int, station_name: str) -> ft.Control:
    """One text line of the tree: indent by depth, an arrow for children, then the step."""
    label = w.text(
        f"{w.to_persian_digits(step['step_no'])} · {station_name}",
        theme.FS_LABEL,
        depth == 0,
    )
    parts = [label]
    if depth > 0:
        # rrow shows the first control on the right, so the arrow goes first
        parts.insert(0, w.text("↲", theme.FS_LABEL, color=theme.COLOR_TEXT_MUTED))
    return ft.Container(
        content=w.rrow(parts, spacing=6),
        padding=ft.Padding(left=0, top=0, right=depth * TREE_INDENT, bottom=0),
    )


def _part_preview(part, steps, station_names: dict[int, str]) -> ft.Control:
    """Preview card of the chosen part: code, step count, name, text tree, a note."""
    code_chip = ft.Container(
        content=w.text(w.ltr(part["code"]), theme.FS_SMALL, True),
        bgcolor=theme.COLOR_TABLE_HEAD,
        border_radius=6,
        padding=ft.Padding(left=10, top=3, right=10, bottom=3),
    )
    top = w.rrow(
        [
            code_chip,
            ft.Container(expand=True),  # pushes the step count to the far left
            w.neutral_chip(f"{w.to_persian_digits(len(steps))} مرحله"),
        ]
    )
    # No fixed height: the card grows with the number of steps
    tree = w.col(
        [
            _tree_line(step, depth, station_names[step["workstation_id"]])
            for step, depth in _steps_with_depth(steps)
        ],
        spacing=10,
    )
    card = ft.Container(
        content=w.col(
            [top, w.text(part["name"], theme.FS_PANEL_TITLE, True), tree],
            spacing=14,
        ),
        bgcolor=theme.COLOR_SOFT_BG,
        border=ft.Border.all(1, theme.COLOR_CARD_BORDER),
        border_radius=theme.TABLE_RADIUS,
        padding=16,
    )
    return w.col([card, w.note_box(ROOT_STEP_NOTE)], spacing=12)


def build_orders_page(page: ft.Page, services, conn) -> ft.Control:
    """Build the order registration page."""
    parts = {str(p["part_id"]): p for p in services.list_parts(conn)}
    station_names = {
        ws["workstation_id"]: ws["name"] for ws in services.list_workstations(conn)
    }

    banner = w.banner_slot()
    part_box = w.dropdown(
        "انتخاب قطعه از فهرست",
        [(key, f"{p['code']} — {p['name']}") for key, p in parts.items()],
        width=None,
        rtl=True,
    )
    # No fixed width: inside a Row, expand=True makes the dropdown fill the whole line
    part_box.expand = True
    quantity_box = w.text_input(hint="مثلاً ۱۸", width=QUANTITY_BOX_WIDTH)
    preview_slot = ft.Container(content=_preview_placeholder())

    def on_part_change(e) -> None:
        """Show the chosen part's preview card, or the placeholder if nothing is chosen."""
        part = parts.get(part_box.value)
        if part is None:
            preview_slot.content = _preview_placeholder()
        else:
            steps = services.list_opc_steps(conn, part["part_id"])
            preview_slot.content = _part_preview(part, steps, station_names)
            trace.ok("ORDER.SELECT_PART", f"{part['code']}: {len(steps)} step(s)")
        page.update()

    # Wire the handler BEFORE labeled_field, which wraps on_select to clear errors
    part_box.on_select = w.guard(page, on_part_change)
    # rrow puts each control at the right edge; `editable` is the real input inside it
    part_field, part_err = w.labeled_field(
        "قطعه", w.rrow([part_box]), editable=part_box
    )
    quantity_field, quantity_err = w.labeled_field(
        "تعداد سفارش (عدد)", w.rrow([quantity_box]), editable=quantity_box
    )
    errors = [part_err, quantity_err]

    def station_of_new_order(order_id: int) -> str:
        """Find the station where the new order's first step is active."""
        for station in services.list_workstations(conn):
            rows = services.list_active_steps(conn, station["workstation_id"])
            if any(row["order_id"] == order_id for row in rows):
                return station["name"]
        return "—"

    def on_submit(e) -> None:
        w.clear_errors(errors)
        w.hide_banner(banner)
        quantity = w.parse_count(quantity_box.value)
        problems = False
        if not part_box.value:
            w.show_error(part_err, "یک قطعه از فهرست انتخاب کنید.")
            problems = True
        if quantity is None or quantity <= 0:
            w.show_error(quantity_err, "تعداد باید عدد صحیح و بزرگ‌تر از صفر باشد.")
            problems = True
        elif quantity > MAX_ORDER_QUANTITY:
            limit = w.to_persian_digits(f"{MAX_ORDER_QUANTITY:,}").replace(",", "٬")
            w.show_error(
                quantity_err, f"تعداد سفارش نمی‌تواند بیشتر از {limit} عدد باشد."
            )
            problems = True
        if problems:
            trace.warn("ORDER.SUBMIT", "input check failed (part or quantity)")
            w.show_toast(page, "لطفاً اطلاعات سفارش را بررسی کنید.", "error")
            page.update()
            return

        part = parts[part_box.value]
        try:
            order_id = services.create_order(conn, part["part_id"], quantity)
        except services.ValidationError as error:
            trace.warn("ORDER.SUBMIT", f"{part['code']}: {error}")
            w.show_banner(banner, str(error), "error")
            w.show_toast(page, "سفارش ایجاد نشد.", "error")
            page.update()
            return
        trace.ok(
            "ORDER.SUBMIT", f"order {order_id} created: {part['code']} x {quantity}"
        )
        w.show_banner(
            banner,
            f"سفارش با موفقیت ایجاد شد — شماره‌ی {w.to_persian_digits(order_id)} · "
            f"{part['name']} · {w.to_persian_digits(quantity)} عدد · مرحله‌ی اول در "
            f"ایستگاه «{station_of_new_order(order_id)}» فعال شد.",
            "success",
        )
        quantity_box.value = ""
        page.update()

    def on_clear(e) -> None:
        """Reset the form, the banner and the preview."""
        part_box.value = None
        quantity_box.value = ""
        preview_slot.content = _preview_placeholder()
        w.clear_errors(errors)
        w.hide_banner(banner)
        page.update()

    form = w.col(
        [
            banner,
            part_field,
            quantity_field,
            w.rrow(
                [
                    w.primary_button("＋ ایجاد سفارش", w.guard(page, on_submit)),
                    w.secondary_button("پاک کردن فرم", w.guard(page, on_clear)),
                ],
                spacing=10,
            ),
        ],
        spacing=14,
    )
    form_panel = w.panel(
        "مشخصات سفارش",
        "قطعه و تعداد سفارش را تعیین کنید.",
        form,
    )
    # Small white square with a plus sign, shown at the right end of the intro box
    plus_box = ft.Container(
        content=w.text("＋", 22, True, theme.COLOR_PRIMARY, align=ft.TextAlign.CENTER),
        width=44,
        height=44,
        bgcolor=theme.COLOR_CARD,
        border=ft.Border.all(1, theme.COLOR_CARD_BORDER),
        border_radius=theme.FIELD_RADIUS,
        alignment=ft.Alignment(0, 0),
    )
    intro_box = ft.Container(
        content=w.rrow(
            [
                plus_box,
                w.col(
                    [
                        w.text("شروع یک سفارش تولید", theme.FS_BODY, True),
                        w.text(
                            "مرحله‌ی ریشه فعال می‌شود و سایر مرحله‌ها تا پایان "
                            "پیش‌نیاز قفل می‌مانند.",
                            theme.FS_SMALL,
                            color=theme.COLOR_TEXT_MUTED,
                        ),
                    ],
                    spacing=4,
                    expand=True,
                ),
            ],
            spacing=14,
        ),
        bgcolor=theme.COLOR_INTRO_BG,
        border=ft.Border.all(1, theme.COLOR_CARD_BORDER),
        border_radius=theme.CARD_RADIUS,
        padding=18,
    )
    # Right column: intro box above the form
    right_column = w.col([intro_box, form_panel], spacing=16, expand=3)
    preview_panel = w.panel(
        "روند تولید قطعه",
        "پیش‌نمایش ترتیب مرحله‌ها",
        preview_slot,
        expand=2,
    )
    # rrow shows the first control on the right, so the form column stays on the right
    panels = w.rrow(
        [right_column, preview_panel],
        spacing=16,
        vertical_alignment=ft.CrossAxisAlignment.START,
    )
    return w.page_column(
        [
            w.page_title(
                "مدیریت سفارش",
                "ثبت سفارش تولید",
                "قطعه و تعداد موردنیاز را وارد کنید؛ زمان ثبت خودکار است.",
            ),
            panels,
        ]
    )
