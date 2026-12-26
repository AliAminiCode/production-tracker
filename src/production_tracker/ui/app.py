"""Window shell: dark sidebar on the right (brand at its top), content area and navigation.

Started by production_tracker.main(), which owns logging. `run_app()` connects to the
API server (config.SERVER_URL), so the desktop app never opens the database.

How it works:
- `main(page, api)` shows the login page, then builds the shell for that user. Logging
  out ends the session and brings the login page back.
- The admin sees every page, other roles only the operator page. More than one page
  gives a sidebar; a single page gives a plain top bar. This only hides what the user
  cannot use: the API is what enforces access.
- Clicking a sidebar item calls `show(key)`, which builds that page from scratch (so
  data is always fresh and old banners disappear) and puts it in the content area.
- The pages receive `(page, api)`, where `api` is an HttpClient (see
  http_client.py).
  They never touch services or sqlite themselves.
"""

import functools

import flet as ft
import httpx2

from production_tracker import config
from production_tracker.http_client import HttpClient
from production_tracker.ui import theme, trace
from production_tracker.ui import widgets as w
from production_tracker.ui.login_page import build_login_page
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
                "ثبت عملیات",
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

# Pages of a user who is not the admin
NON_ADMIN_KEYS = {"operator"}
ROLE_LABELS = {"admin": "مدیر سیستم", "operator": "اپراتور"}
LOGOUT_LABEL = "خروج از حساب"


def nav_groups_for(role: str) -> list:
    """NAV_GROUPS limited to the pages of this role; empty groups are dropped."""
    if role == "admin":
        return NAV_GROUPS
    groups = [
        (label, [item for item in items if item[0] in NON_ADMIN_KEYS])
        for label, items in NAV_GROUPS
    ]
    return [(label, items) for label, items in groups if items]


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
                        color=theme.COLOR_SIDEBAR_LABEL,
                    ),
                ],
                spacing=0,
                expand=True,
            ),
        ],
        spacing=10,
    )


def main(page: ft.Page, api: HttpClient) -> None:
    """Configure the window and show the login page."""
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

    def show_login() -> None:
        page.controls.clear()
        page.add(build_login_page(page, api, on_login))

    def on_login(user: dict) -> None:
        page.controls.clear()
        _build_shell(page, api, user, on_logout)
        page.update()

    def on_logout(e) -> None:
        try:
            api.logout()
        except httpx2.HTTPError as error:
            # The token is already forgotten, so the user can still leave
            trace.warn("APP.LOGOUT", f"server did not end the session: {error}")
        trace.ok("APP.LOGOUT", "logged out")
        show_login()
        page.update()

    show_login()


def _user_block(user: dict) -> ft.Control:
    """The full name with the role below it, both aligned right."""
    return ft.Column(
        [
            w.text(
                f"{user['first_name']} {user['last_name']}",
                theme.FS_BODY,
                True,
                theme.COLOR_ON_DARK,
            ),
            w.text(
                ROLE_LABELS.get(user["role"], user["role"]),
                theme.FS_SMALL,
                color=theme.COLOR_SIDEBAR_LABEL,
            ),
        ],
        spacing=0,
        tight=True,
        horizontal_alignment=ft.CrossAxisAlignment.END,
    )


def _logout_button(page: ft.Page, on_logout) -> ft.Control:
    button = w.secondary_button(
        LOGOUT_LABEL, w.guard(page, on_logout), theme.BUTTON_SMALL_HEIGHT
    )
    button.style.side = ft.BorderSide(1, theme.COLOR_SIDEBAR_LABEL)
    # A plain Row is left to right: the icon first, so it is left of the label
    button.content = ft.Row(
        [
            ft.Icon(
                ft.Icons.LOGOUT,
                size=theme.ICON_SIZE_SMALL,
                color=theme.COLOR_ON_DARK,
            ),
            w.text(LOGOUT_LABEL, theme.FS_SMALL, True, theme.COLOR_ON_DARK),
        ],
        spacing=8,
        tight=True,
        alignment=ft.MainAxisAlignment.CENTER,
    )
    return button


def _top_bar(page: ft.Page, user: dict, on_logout) -> ft.Control:
    """Brand on the right, user and logout on the left (for a single page)."""
    brand = w.rrow(
        [
            ft.Image(src="app_icon.svg", width=36, height=36),
            w.text("ردیابی تولید", theme.FS_PANEL_TITLE, True, theme.COLOR_ON_DARK),
            w.text("کارگاه ماشین‌سازی", theme.FS_SMALL, color=theme.COLOR_SIDEBAR_LABEL),
        ],
        spacing=10,
        tight=True,
    )
    divider = ft.Container(
        width=1, height=theme.TOP_BAR_DIVIDER_HEIGHT, bgcolor=theme.COLOR_HOVER_LINE
    )
    account = ft.Row(
        [_logout_button(page, on_logout), divider, _user_block(user)],
        spacing=24,
        tight=True,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
    )
    return ft.Container(
        content=ft.Row([account, brand], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
        height=theme.TOP_BAR_HEIGHT,
        bgcolor=theme.COLOR_SIDEBAR_BG,
        padding=ft.Padding(left=24, top=0, right=24, bottom=0),
    )


def _build_shell(page: ft.Page, api: HttpClient, user: dict, on_logout) -> None:
    """Add the sidebar or the top bar and the content area, and open the first page."""
    content = ft.Container(expand=True, bgcolor=theme.COLOR_APP_BG, padding=24)
    nav_boxes: dict[str, tuple[ft.Container, ft.Icon, ft.Text, ft.Container]] = {}
    groups = nav_groups_for(user["role"])
    builders = {key: builder for _g, items in groups for key, _l, _i, builder in items}
    # The operator page also needs to know who is logged in
    builders["operator"] = functools.partial(
        build_operator_page,
        user=user,
        on_add_station=lambda: show("workstations", open_add=True),
    )

    def show(key: str, **options) -> None:
        """Highlight the clicked sidebar item and build its page in the content area."""
        for item_key, (box, glyph, label, bar) in nav_boxes.items():
            active = item_key == key
            box.bgcolor = theme.COLOR_SIDEBAR_ACTIVE_BG if active else None
            bar.visible = active
            color = theme.COLOR_ON_DARK if active else theme.COLOR_SIDEBAR_TEXT
            glyph.color = color
            label.color = color
            # Bold only for the active item (Vazirmatn Bold is a separate family)
            label.weight = ft.FontWeight.W_700 if active else ft.FontWeight.W_400
            label.font_family = theme.FONT_FAMILY_BOLD if active else theme.FONT_FAMILY
        content.content = builders[key](page, api, **options)
        page.update()
        trace.ok("APP.NAV", f"opened page '{key}'")

    if len(builders) == 1:
        page.add(
            ft.Column(
                [_top_bar(page, user, on_logout), content],
                expand=True,
                spacing=0,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            )
        )
        show(next(iter(builders)))
        return

    nav_controls: list[ft.Control] = []
    for group_index, (group_label, items) in enumerate(groups):
        if group_index > 0:
            nav_controls.append(ft.Divider(height=24, color=theme.COLOR_HOVER_LINE))
        nav_controls.append(
            w.text(group_label, theme.FS_SMALL, False, theme.COLOR_SIDEBAR_LABEL)
        )
        for key, label, icon, _builder in items:
            icon_control = ft.Icon(
                icon, size=theme.FS_PANEL_TITLE + 5, color=theme.COLOR_SIDEBAR_TEXT
            )
            label_text = w.text(label, theme.FS_BODY, False, theme.COLOR_SIDEBAR_TEXT)
            # Thin bar on the right edge; shown only while the item is active
            bar = ft.Container(
                width=3,
                right=0,
                top=10,
                bottom=10,
                bgcolor=theme.COLOR_SIDEBAR_ACCENT,
                border_radius=3,
                visible=False,
            )
            row_layer = ft.Container(
                content=w.rrow([icon_control, label_text], spacing=10),
                left=0,
                top=0,
                right=0,
                bottom=0,
                padding=ft.Padding(left=14, top=0, right=14, bottom=0),
                alignment=ft.Alignment(1, 0),
            )
            box = ft.Container(
                content=ft.Stack([row_layer, bar]),
                height=theme.SIDEBAR_ITEM_HEIGHT,
                border_radius=theme.SIDEBAR_ITEM_RADIUS,
                on_click=w.guard(page, lambda e, k=key: show(k)),
            )
            nav_boxes[key] = (box, icon_control, label_text, bar)
            nav_controls.append(box)

    sidebar = ft.Container(
        content=ft.Column(
            [
                _build_brand(),
                ft.Divider(height=24, color=theme.COLOR_HOVER_LINE),
                *nav_controls,
                ft.Container(expand=True),  # pushes the account to the bottom
                ft.Divider(height=24, color=theme.COLOR_HOVER_LINE),
                _user_block(user),
                ft.Container(height=theme.SIDEBAR_ACCOUNT_GAP),
                _logout_button(page, on_logout),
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


def run_app() -> None:
    """Open the Flet window; logging is set up by the caller."""
    trace.ok("APP.START", f"starting Flet window, server {config.SERVER_URL}")
    with httpx2.Client(base_url=config.SERVER_URL) as http:
        api = HttpClient(http)

        def start(page: ft.Page) -> None:
            main(page, api)

        try:
            ft.run(start, assets_dir=str(config.ASSETS_DIR))
        finally:
            api.close()  # removes the downloaded drawings
