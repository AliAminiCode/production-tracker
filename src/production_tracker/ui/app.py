"""Window shell: dark sidebar on the right (brand at its top), content area and navigation.

Started by production_tracker.main(), which owns logging and the database connection:
it calls `run_app(conn)` with the one connection used by the whole app.

How it works:
- `main(page, conn)` builds the shell once. Clicking a sidebar item calls `show(key)`,
  which builds that page from scratch (so data is always fresh and old banners
  disappear) and puts it in the content area.
- The pages receive `(page, services, conn)` and never touch sqlite themselves.
  Pages in MIGRATED_PAGES receive `(page, api)` instead, where `api` is a LocalClient
  (see client.py); the pages move over one by one and MIGRATED_PAGES then goes away.
"""

import sqlite3

import flet as ft

from production_tracker import config, services
from production_tracker.client import LocalClient
from production_tracker.ui import theme, trace
from production_tracker.ui import widgets as w
from production_tracker.ui.operator_page import build_operator_page
from production_tracker.ui.operators_page import build_operators_page
from production_tracker.ui.orders_page import build_orders_page
from production_tracker.ui.parts_page import build_parts_page
from production_tracker.ui.reports_page import build_reports_page
from production_tracker.ui.workstations_page import build_workstations_page

# (group label, [(key, label, icon, page builder), ...])
NAV_GROUPS = [
    (
        "جریان تولید",
        [
            (
                "operator",
                "اپراتور",
                ft.Icons.PRECISION_MANUFACTURING_OUTLINED,
                build_operator_page,
            ),
            (
                "order",
                "ثبت سفارش",
                ft.Icons.ADD_CIRCLE_OUTLINE,
                build_orders_page,
            ),
            (
                "reports",
                "گزارش‌ها",
                ft.Icons.BAR_CHART_OUTLINED,
                build_reports_page,
            ),
        ],
    ),
    (
        "تعاریف پایه",
        [
            (
                "workstations",
                "ایستگاه‌ها",
                ft.Icons.FACTORY_OUTLINED,
                build_workstations_page,
            ),
            (
                "operators",
                "اپراتورها",
                ft.Icons.PEOPLE_OUTLINE,
                build_operators_page,
            ),
            (
                "parts",
                "قطعات",
                ft.Icons.INVENTORY_2_OUTLINED,
                build_parts_page,
            ),
        ],
    ),
]

# Flat list, so show() can find a page builder by its key
NAV_ITEMS = [item for _group, items in NAV_GROUPS for item in items]

# Temporary: pages already moved to the client; the last migration step removes this
MIGRATED_PAGES = {"workstations", "operators", "parts", "order", "reports", "operator"}


def _build_brand() -> ft.Control:
    """Logo mark + app title + subtitle; shown at the top of the sidebar."""
    # The icon file lives in <project root>/assets (served as assets_dir, see run_app)
    mark = ft.Image(src="app_icon.svg", width=36, height=36)
    return w.rrow(
        [
            mark,
            w.col(
                [
                    w.text(
                        "ردیابی تولید", theme.FS_PANEL_TITLE, True, theme.COLOR_ON_DARK
                    ),
                    w.text(
                        "کارگاه ماشین‌سازی",
                        theme.FS_SMALL,
                        color=theme.COLOR_SIDEBAR_TEXT,
                    ),
                ],
                spacing=0,
                expand=True,
            ),
        ],
        spacing=10,
    )


def main(page: ft.Page, conn: sqlite3.Connection) -> None:
    """Configure the window and build the shell."""
    page.title = "ردیابی تولید"
    page.bgcolor = theme.COLOR_APP_BG
    page.padding = 0
    page.theme_mode = ft.ThemeMode.LIGHT
    # Font files are served from assets_dir (see run_app); paths here are relative to it
    page.fonts = theme.FONT_FILES
    page.theme = ft.Theme(font_family=theme.FONT_FAMILY)
    page.window.width = 1366
    page.window.height = 800
    page.window.min_width = 1100
    page.window.min_height = 700
    page.window.icon = str(config.ASSETS_DIR / "app_icon.ico")

    api = LocalClient(conn, config.DRAWINGS_DIR)
    content = ft.Container(expand=True, bgcolor=theme.COLOR_APP_BG, padding=24)
    nav_boxes: dict[str, tuple[ft.Container, ft.Icon, ft.Text]] = {}

    def show(key: str) -> None:
        """Highlight the clicked sidebar item and build its page in the content area."""
        for item_key, (box, glyph, label) in nav_boxes.items():
            active = item_key == key
            box.bgcolor = theme.COLOR_CARD if active else None
            color = theme.COLOR_TEXT if active else theme.COLOR_SIDEBAR_TEXT
            glyph.color = color
            label.color = color
        builder = next(b for k, _, _, b in NAV_ITEMS if k == key)
        if key in MIGRATED_PAGES:
            content.content = builder(page, api)
        else:
            content.content = builder(page, services, conn)
        page.update()
        trace.ok("APP.NAV", f"opened page '{key}'")

    nav_controls: list[ft.Control] = []
    for group_index, (group_label, items) in enumerate(NAV_GROUPS):
        if group_index > 0:
            nav_controls.append(ft.Divider(height=24, color=theme.COLOR_HOVER_LINE))
        nav_controls.append(
            w.text(group_label, theme.FS_SMALL, True, theme.COLOR_SIDEBAR_TEXT)
        )
        for key, label, icon, _builder in items:
            icon_control = ft.Icon(
                icon, size=theme.FS_PANEL_TITLE + 5, color=theme.COLOR_SIDEBAR_TEXT
            )
            label_text = w.text(label, theme.FS_BODY, True, theme.COLOR_SIDEBAR_TEXT)
            box = ft.Container(
                content=w.rrow([icon_control, label_text], spacing=10),
                padding=ft.Padding(left=14, top=12, right=14, bottom=12),
                border_radius=theme.FIELD_RADIUS,
                on_click=w.guard(page, lambda e, k=key: show(k)),
            )
            nav_boxes[key] = (box, icon_control, label_text)
            nav_controls.append(box)

    sidebar = ft.Container(
        content=ft.Column(
            [
                _build_brand(),
                ft.Divider(height=24, color=theme.COLOR_HOVER_LINE),
                *nav_controls,
            ],
            spacing=6,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        ),
        width=theme.SIDEBAR_WIDTH,
        bgcolor=theme.COLOR_SIDEBAR_BG,
        padding=16,
    )

    # Row order is left to right on screen: content first, sidebar last = sidebar on the right
    page.add(
        ft.Row(
            [content, sidebar],
            expand=True,
            spacing=0,
            vertical_alignment=ft.CrossAxisAlignment.STRETCH,
        )
    )
    show("operator")


def run_app(conn: sqlite3.Connection) -> None:
    """Open the Flet window; logging and the connection are managed by the caller."""
    trace.ok("APP.START", "starting Flet window")

    def start(page: ft.Page) -> None:
        main(page, conn)

    ft.run(start, assets_dir=str(config.ASSETS_DIR))
