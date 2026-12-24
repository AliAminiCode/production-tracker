"""Login page: username and password, then the app shell is built.

How it works:
- `api.login` keeps the session token inside the client, so this page never sees it.
- A wrong username or password comes back as a ValidationError with a Persian message.
- A server that cannot be reached is not a business rule, so it has its own message.
- Layout: a card over a grid; the form is on the left, the brand panel on the right.
  The gears are a picture (assets/login_gears.svg).
"""

from collections.abc import Callable

import flet as ft
import flet.canvas as cv
import httpx2

from production_tracker.client import ValidationError
from production_tracker.ui import theme, trace
from production_tracker.ui import widgets as w

SERVER_DOWN = "اتصال به سرور برقرار نشد. مطمئن شوید سرور اجرا شده است."


# Larger than any screen, so the grid never has to follow the window size
_GRID_WIDTH, _GRID_HEIGHT = 3840, 2160


def _grid() -> ft.Control:
    """Thin grid lines behind the card."""
    paint = ft.Paint(color=theme.COLOR_LOGIN_GRID, stroke_width=1)
    step = theme.LOGIN_GRID_STEP
    lines = [cv.Line(x, 0, x, _GRID_HEIGHT, paint) for x in range(0, _GRID_WIDTH, step)]
    lines += [
        cv.Line(0, y, _GRID_WIDTH, y, paint) for y in range(0, _GRID_HEIGHT, step)
    ]
    return cv.Canvas(shapes=lines, left=0, top=0, right=0, bottom=0)


def _brand_panel() -> ft.Control:
    """Dark right half: the gears picture with the logo and the app name over it."""
    brand = ft.Column(
        [
            ft.Image(
                src="app_icon.svg",
                width=theme.LOGIN_LOGO_SIZE,
                height=theme.LOGIN_LOGO_SIZE,
            ),
            w.text("ردیابی تولید", theme.FS_LOGIN_BRAND, True, theme.COLOR_ON_DARK),
            w.text("کارگاه ماشین‌سازی", color=theme.COLOR_SIDEBAR_LABEL),
        ],
        spacing=16,
        alignment=ft.MainAxisAlignment.CENTER,
        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
    )
    return ft.Container(
        content=ft.Stack(
            [
                ft.Image(
                    src="login_gears.svg",
                    width=theme.LOGIN_PANEL_WIDTH,
                    height=theme.LOGIN_CARD_HEIGHT,
                ),
                ft.Container(content=brand, left=0, top=0, right=0, bottom=0),
            ]
        ),
        width=theme.LOGIN_PANEL_WIDTH,
        bgcolor=theme.COLOR_SIDEBAR_BG,
    )


def build_login_page(
    page: ft.Page, api, on_success: Callable[[dict], None]
) -> ft.Control:
    """Build the login form; `on_success(user)` is called after a correct login."""
    username_box = w.text_input(ltr=True, autofocus=True)
    password_box = w.text_input(ltr=True, password=True)
    username_field, username_err = w.labeled_field("نام کاربری", username_box)
    password_field, password_err = w.labeled_field("رمز عبور", password_box)
    banner = w.banner_slot()

    def on_toggle_password(e) -> None:
        password_box.password = not password_box.password
        eye.icon = (
            ft.Icons.VISIBILITY if password_box.password else ft.Icons.VISIBILITY_OFF
        )
        page.update()

    # can_reveal_password puts the eye on the right; prefix_icon puts ours on the left
    eye = ft.IconButton(
        icon=ft.Icons.VISIBILITY,
        icon_size=theme.ICON_SIZE,
        icon_color=theme.COLOR_TEXT_MUTED,
        on_click=w.guard(page, on_toggle_password),
    )
    password_box.prefix_icon = eye

    def on_submit(e) -> None:
        w.hide_banner(banner)
        w.clear_errors([username_err, password_err])
        username = (username_box.value or "").strip()
        password = password_box.value or ""
        if not username:
            w.show_error(username_err, "نام کاربری را وارد کنید.")
        if not password:
            w.show_error(password_err, "رمز عبور را وارد کنید.")
        if not username or not password:
            page.update()
            return
        try:
            user = api.login(username, password)
        except ValidationError as error:
            trace.warn("LOGIN.SUBMIT", str(error))
            w.show_banner(banner, str(error), "error")
            page.update()
            return
        except httpx2.TransportError as error:
            trace.warn("LOGIN.SUBMIT", f"server unreachable: {error}")
            w.show_banner(banner, SERVER_DOWN, "error")
            page.update()
            return
        trace.ok("LOGIN.SUBMIT", f"user {user['user_id']} ({user['role']})")
        on_success(user)

    submit = w.guard(page, on_submit)
    # Enter in either box does the same as the button
    username_box.on_submit = submit
    password_box.on_submit = submit

    button = w.primary_button("ورود", submit, theme.LOGIN_BUTTON_HEIGHT)
    form = ft.Container(
        content=ft.Column(
            [
                w.text("ورود به سامانه", theme.FS_LOGIN_TITLE, True),
                w.text(
                    "نام کاربری و رمز عبور خود را وارد کنید.",
                    theme.FS_LABEL,
                    color=theme.COLOR_TEXT_MUTED,
                ),
                banner,
                username_field,
                password_field,
                button,
                w.text(
                    "رمز را فراموش کرده‌اید؟ با مدیر سامانه تماس بگیرید.",
                    theme.FS_SMALL,
                    color=theme.COLOR_TEXT_MUTED,
                    align=ft.TextAlign.CENTER,
                ),
            ],
            spacing=14,
            alignment=ft.MainAxisAlignment.CENTER,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        ),
        width=theme.LOGIN_FORM_WIDTH,
        bgcolor=theme.COLOR_CARD,
        padding=theme.LOGIN_PADDING,
    )
    # A plain Row is left to right: the form first, the brand panel on the right
    card = ft.Container(
        content=ft.Row(
            [form, _brand_panel()],
            spacing=0,
            tight=True,
            vertical_alignment=ft.CrossAxisAlignment.STRETCH,
        ),
        height=theme.LOGIN_CARD_HEIGHT,
        border_radius=theme.LOGIN_CARD_RADIUS,
        clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
        shadow=ft.BoxShadow(
            blur_radius=40,
            color=theme.COLOR_LOGIN_SHADOW,
            offset=ft.Offset(0, 12),
        ),
    )
    center = ft.Container(
        content=card,
        left=0,
        top=0,
        right=0,
        bottom=0,
        alignment=ft.Alignment(0, 0),
    )
    return ft.Stack([_grid(), center], expand=True)
