"""Reports page: completed orders (with step detail), multi-ordered parts and
the in-progress orders.

How it works:
- Three tab buttons switch `state["view"]` between "completed", "frequent" and
  "in_progress"; a fourth view, "trace", opens from a completed order's row.
  Tabs are plain clickable containers (not ft.Tabs) to keep the page simple.
- `render()` re-reads the needed report from the client and rebuilds the body, so the
  report always shows fresh data after an order is completed on the operator page.
- Clicking a row's «نمایش روند» button loads get_order_trace for that order and shows
  the detail view (tree + steps table) with a back button.
"""

import flet as ft

from production_tracker.client import ValidationError
from production_tracker.ui import theme, trace
from production_tracker.ui import widgets as w
from production_tracker.ui.tree_view import build_tree_view

UPPER_BOUND_NOTE = (
    "تعداد تحویل‌شده «حد بالا» است: کمترین خروجی مرحله‌های پایانی (برگ‌های درخت). "
    "عدد دقیق واحدهای کامل نیست."
)


def _tab_button(label: str, active: bool, on_click) -> ft.Container:
    """One tab: a white pill with teal text when active, plain muted text otherwise."""
    return ft.Container(
        content=w.text(
            label,
            theme.FS_BODY,
            True,
            theme.COLOR_PRIMARY_DARK if active else theme.COLOR_TEXT_MUTED,
        ),
        bgcolor=theme.COLOR_CARD if active else None,
        border=ft.Border.all(1, theme.COLOR_CARD_BORDER) if active else None,
        border_radius=theme.TABLE_RADIUS,
        padding=ft.Padding(left=18, top=9, right=18, bottom=9),
        on_click=on_click,
    )


def _info_item(label: str, value: str, weight: int = 1) -> ft.Control:
    """One cell of the order summary: small muted label above a bold value.

    `weight` is the share of the bar's width; long values (part name, date) get more,
    and a value that still does not fit is cut with an ellipsis on one line.
    """
    return ft.Container(
        content=w.col(
            [
                w.text(label, theme.FS_SMALL, color=theme.COLOR_TEXT_MUTED),
                w.text(
                    value,
                    theme.FS_BODY,
                    True,
                    max_lines=1,
                    overflow=ft.TextOverflow.ELLIPSIS,
                ),
            ],
            spacing=4,
        ),
        expand=weight,
        padding=ft.Padding(left=20, top=0, right=20, bottom=0),
    )


def _info_bar(items: list[ft.Control]) -> ft.Container:
    """One bordered bar of equal-width cells, with a thin vertical line between them."""
    cells: list[ft.Control] = []
    for index, item in enumerate(items):
        if index > 0:
            # A fixed height: a divider that stretches would fail inside a scrolling page
            cells.append(ft.Container(width=1, height=48, bgcolor=theme.COLOR_ROW_LINE))
        cells.append(item)
    return ft.Container(
        content=w.rrow(cells, spacing=0),
        bgcolor=theme.COLOR_CARD,
        border=ft.Border.all(1, theme.COLOR_CARD_BORDER),
        border_radius=theme.TABLE_RADIUS,
        padding=ft.Padding(left=0, top=16, right=0, bottom=16),
    )


def build_reports_page(page: ft.Page, api) -> ft.Control:
    """Build the reports page; `api` is a production_tracker.client object."""
    state = {"view": "completed", "order": None, "steps": []}
    tabs_slot = ft.Container()
    body_slot = ft.Container()

    def show_view(view: str) -> None:
        state["view"] = view
        trace.ok("REPORTS.VIEW", f"showing '{view}'")
        render()
        page.update()

    def open_trace(order) -> None:
        """Load the steps of one completed order and switch to the detail view."""
        try:
            steps = api.get_order_trace(order["order_id"])
        except ValidationError as error:
            trace.warn("REPORTS.OPEN_TRACE", f"order {order['order_id']}: {error}")
            w.show_toast(page, str(error), "error")
            return
        trace.ok(
            "REPORTS.OPEN_TRACE", f"order {order['order_id']}: {len(steps)} step(s)"
        )
        state.update(order=order, steps=steps)
        show_view("trace")

    # ------------------------------------------------------------ the views

    def completed_view() -> ft.Control:
        orders = api.get_completed_orders()
        if not orders:
            body = w.empty_state(
                "هنوز سفارشی تکمیل نشده است",
                "پس از پایان همه‌ی مرحله‌ها، سفارش در این جدول نمایش داده می‌شود.",
            )
        else:
            rows = [
                [
                    w.fmt(o["order_id"]),
                    o["code"],
                    o["part_name"],
                    f"{w.fmt(o['quantity'])} عدد",
                    w.fmt_datetime(o["completed_at"]),
                    f"{w.fmt(o['delivered_qty'])} عدد",
                    w.row_button(
                        "نمایش روند ←",
                        w.guard(page, lambda e, o=o: open_trace(o)),
                    ),
                ]
                for o in orders
            ]
            table = w.data_table(
                [
                    "شماره‌ی سفارش",
                    "کد قطعه",
                    "نام قطعه",
                    "تعداد سفارش",
                    "زمان تکمیل",
                    "تعداد تحویل‌شده",
                    "",
                ],
                rows,
                full_width=True,
                last_column_left=True,
            )
            body = w.col([table, w.note_box(UPPER_BOUND_NOTE)])
        return w.panel(
            "سفارش‌های تکمیل‌شده",
            "برای مشاهده‌ی جزئیات روند، یک سفارش را انتخاب کنید.",
            body,
            trailing=w.solid_chip(f"{w.fmt(len(orders))} سفارش"),
        )

    def frequent_view() -> ft.Control:
        parts = api.get_multi_ordered_parts()
        if not parts:
            body = w.empty_state(
                "هنوز قطعه‌ی پرسفارشی ثبت نشده است",
                "قطعه‌ها پس از ثبت بیش از یک سفارش در این جدول قرار می‌گیرند.",
            )
        else:
            body = w.data_table(
                ["کد قطعه", "نام قطعه", "تعداد دفعات سفارش", "مجموع تعداد سفارش"],
                [
                    [
                        p["code"],
                        p["name"],
                        f"{w.fmt(p['order_count'])} سفارش",
                        f"{w.fmt(p['total_quantity'])} عدد",
                    ]
                    for p in parts
                ],
                full_width=True,
            )
        return w.panel(
            "قطعات پرسفارش",
            "قطعاتی که بیش از یک بار سفارش داده شده‌اند.",
            body,
            trailing=w.solid_chip(f"{w.fmt(len(parts))} قطعه"),
        )

    def in_progress_view() -> ft.Control:
        steps = api.get_in_progress_steps()
        if not steps:
            body = w.empty_state(
                "سفارش بازی وجود ندارد",
                "پس از ثبت سفارش، مرحله‌ی فعال آن در این جدول نمایش داده می‌شود.",
            )
        else:
            body = w.data_table(
                [
                    "شماره‌ی سفارش",
                    "کد قطعه",
                    "نام قطعه",
                    "تعداد سفارش",
                    "زمان ثبت",
                    "مرحله‌ی فعال",
                    "ایستگاه",
                    "پیشرفت",
                ],
                [
                    [
                        w.fmt(s["order_id"]),
                        s["code"],
                        s["part_name"],
                        f"{w.fmt(s['quantity'])} عدد",
                        w.fmt_datetime(s["ordered_at"]),
                        w.fmt(s["step_no"]),
                        s["workstation_name"],
                        f"{w.fmt(s['done_steps'])} از {w.fmt(s['total_steps'])}",
                    ]
                    for s in steps
                ],
                full_width=True,
            )
        return w.panel(
            "سفارش‌های در جریان",
            "مرحله‌ی فعال هر سفارش باز؛ هر شاخه‌ی هم‌زمان یک ردیف است.",
            body,
            trailing=w.solid_chip(f"{w.fmt(len(steps))} مرحله‌ی فعال"),
        )

    def trace_view() -> ft.Control:
        order, steps = state["order"], state["steps"]
        order_no = w.fmt(order["order_id"])
        header = w.rrow(
            [
                w.col(
                    [
                        w.text(
                            f"روند تولید · سفارش {order_no}",
                            theme.FS_SECTION_TITLE,
                            True,
                        ),
                        w.text(
                            "جدول جزئیات و نمای درختی همین سفارش",
                            theme.FS_LABEL,
                            color=theme.COLOR_TEXT_MUTED,
                        ),
                    ],
                    spacing=2,
                    expand=True,
                ),
                w.white_button(
                    w.secondary_button(
                        "← بازگشت به سفارش‌ها",
                        w.guard(page, lambda e: show_view("completed")),
                    )
                ),
            ]
        )
        info = _info_bar(
            [
                _info_item("قطعه", order["part_name"], weight=2),
                _info_item("کد", order["code"]),
                _info_item("تعداد سفارش", f"{w.fmt(order['quantity'])} عدد"),
                _info_item(
                    "زمان تکمیل", w.fmt_datetime(order["completed_at"]), weight=2
                ),
                _info_item("تحویل‌شده", f"{w.fmt(order['delivered_qty'])} عدد"),
            ]
        )
        table_rows = [
            [
                w.fmt(s["step_no"]),
                w.fmt(s["previous_step_no"]),
                s["workstation_name"],
                s["description"],
                w.status_badge(s["status"]),
                "—"
                if s["first_name"] is None
                else f"{s['first_name']} {s['last_name']}",
                w.fmt(s["input_qty"]),
                w.fmt(s["output_qty"]),
                w.fmt(s["scrap_qty"]),
                w.fmt_datetime(s["started_at"]),
                w.fmt_datetime(s["finished_at"]),
            ]
            for s in steps
        ]
        table = w.data_table(
            [
                "شماره‌ی مرحله",
                "مرحله‌ی قبلی",
                "ایستگاه",
                "شرح کار",
                "وضعیت",
                "اپراتور",
                "ورودی",
                "خروجی",
                "ضایعات",
                "شروع",
                "پایان",
            ],
            table_rows,
            full_width=True,
            row_height=theme.TABLE_ROW_HEIGHT_COMPACT,
        )
        return w.col(
            [
                header,
                info,
                w.panel(
                    "نمای درختی مرحله‌ها",
                    "هر مرحله با رنگ وضعیتش نمایش داده می‌شود.",
                    build_tree_view(steps),
                ),
                w.panel(
                    "جزئیات هر مرحله",
                    "",
                    w.col(
                        [
                            table,
                            w.note_box(UPPER_BOUND_NOTE),
                        ]
                    ),
                    trailing=w.neutral_chip(f"{w.fmt(len(steps))} مرحله"),
                ),
            ],
            spacing=14,
        )

    def render() -> None:
        """Rebuild the tab row and the body for the current view."""
        view = state["view"]
        # All tabs live in one rounded box; the outer row keeps the box at its own width
        tabs_box = ft.Container(
            content=w.rrow(
                [
                    _tab_button(
                        "سفارش‌های تکمیل‌شده",
                        view in ("completed", "trace"),
                        w.guard(page, lambda e: show_view("completed")),
                    ),
                    _tab_button(
                        "قطعات پرسفارش",
                        view == "frequent",
                        w.guard(page, lambda e: show_view("frequent")),
                    ),
                    _tab_button(
                        "سفارش‌های در جریان",
                        view == "in_progress",
                        w.guard(page, lambda e: show_view("in_progress")),
                    ),
                ],
                spacing=4,
                tight=True,
            ),
            bgcolor=theme.COLOR_TAB_TRACK,
            border=ft.Border.all(1, theme.COLOR_CARD_BORDER),
            border_radius=theme.CARD_RADIUS,
            padding=4,
        )
        tabs_slot.content = w.rrow([tabs_box])
        builders = {
            "completed": completed_view,
            "frequent": frequent_view,
            "in_progress": in_progress_view,
            "trace": trace_view,
        }
        body_slot.content = builders[view]()

    render()  # first fill; the page is not mounted yet, so no update() here
    return w.page_column(
        [
            w.page_title(
                "مرور ثبت‌ها",
                "گزارش‌ها",
                "سفارش‌های در جریان و تکمیل‌شده و قطعاتی را که بیش از یک‌بار سفارش شده‌اند ببینید.",
            ),
            tabs_slot,
            body_slot,
        ]
    )
