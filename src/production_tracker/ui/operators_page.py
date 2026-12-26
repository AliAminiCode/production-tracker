"""Operators page: a searchable list and a form to add or edit an operator.

How it works:
- `state` (a dict in the closure) holds the loaded operators, the search text, the
  current mode and the id being edited. The mode is one of:
    browse: only the table, at full width (the default)
    add:    the form panel is open on the left and creates an operator
    edit:   the form panel is open and changes the chosen operator's names
- `sync_mode()` is the single place that shows or hides the form panel and sets
  its texts and width, so the three modes cannot drift apart. `w.panel` cannot
  change its title after it is built, so the panel is rebuilt for each mode.
- Only the table body is rebuilt on search and after saving; the search box and the
  two name boxes are built once, so typing never loses focus.
- The form checks only that both names are typed. A duplicate full name or an
  unknown id comes back from the client as a ValidationError and is shown in the
  banner.
- The "account" card has a switch in its header; its body (username, password)
  is shown only while the switch is on. The switch is the one state of the card.
- Add mode: with the switch on, the operator, the login and the chosen
  workstations are saved by one request.
- Edit mode: one button saves the names and then the account. The account is sent
  only if it changed, so renaming does not end the operator's sessions. Switching
  it off removes the login on save, after a confirmation. These are two requests:
  if the account one fails, the banner says the names were saved.
- The allowed workstations are chips inside the account card (they only matter
  for someone who logs in). In edit mode they are saved by a third request, only
  if the selection changed. Switching the account off keeps them.
"""

import flet as ft

from production_tracker.client import ValidationError
from production_tracker.ui import theme, trace
from production_tracker.ui import widgets as w

MODE_BROWSE = "browse"
MODE_ADD = "add"
MODE_EDIT = "edit"

ADD_LABEL = "افزودن اپراتور"
ADD_WITH_LOGIN_LABEL = "افزودن اپراتور و ساخت حساب"
SAVE_EDIT_LABEL = "ذخیره‌ی تغییرات"
ACCOUNT_TITLE = "حساب کاربری"
ACCOUNT_SUBTITLE = "برای ورود و ثبت کار با نام خود اپراتور"
LOGIN_NOTE = (
    "برای امنیت، رمز فعلی قابل مشاهده نیست. برای تغییر حساب رمز تازه وارد کنید؛ "
    "اپراتور باید دوباره وارد شود."
)

STATIONS_TITLE = "ایستگاه‌های مجاز"
NO_STATION_WARNING = "بدون ایستگاه، اپراتور هیچ کاری نمی‌بیند."
NO_STATION_DEFINED = (
    "برای انتخاب ایستگاه، اول باید آن را در صفحه‌ی «ایستگاه‌ها» تعریف کنید."
)

# Column span of each name field in a 12-column grid. On a window at least as wide
# as the "xl" breakpoint (1200 px) each field takes 6 of 12 columns (about half),
# below it each field takes all 12 and the fields stack.
NAME_FIELD_COL = {"xs": 12, "xl": 6}

# (panel title, panel subtitle) for each open mode
FORM_TEXTS = {
    MODE_ADD: (
        "افزودن اپراتور",
        "حذف اپراتور ممکن نیست؛ اطلاعات بعداً قابل ویرایش است.",
    ),
    MODE_EDIT: (
        "ویرایش اپراتور",
        "تغییر نام در گزارش‌های قبلی هم دیده می‌شود؛ حذف اپراتور ممکن نیست.",
    ),
}

# Width ratio (list : form) while the form panel is open: 3 : 2 gives 60% and 40%.
LIST_FORM_RATIO = {MODE_ADD: (3, 2), MODE_EDIT: (3, 2)}


def _station_chip(name: str, selected: bool, on_click) -> ft.Container:
    """One clickable workstation; a selected one is tinted and has a check mark."""
    return ft.Container(
        content=w.text(
            f"✓ {name}" if selected else name,
            theme.FS_LABEL,
            color=theme.COLOR_PRIMARY_DARK if selected else theme.COLOR_TEXT,
        ),
        bgcolor=theme.COLOR_SELECTED_BG if selected else theme.COLOR_CARD,
        border=ft.Border.all(
            1, theme.COLOR_PRIMARY if selected else theme.COLOR_FIELD_BORDER
        ),
        border_radius=theme.STATION_CHIP_RADIUS,
        padding=ft.Padding.symmetric(
            horizontal=theme.STATION_CHIP_PADDING_H,
            vertical=theme.STATION_CHIP_PADDING_V,
        ),
        ink=True,
        on_click=on_click,
    )


def build_operators_page(page: ft.Page, api) -> ft.Control:
    """Build the operators page; `api` is a production_tracker.client object."""
    state = {
        "mode": MODE_BROWSE,
        "editing_id": None,
        "query": "",
        "operators": [],
        "logins": {},
        "stations": [],
        # Station ids of the edited operator: as saved, and as chosen on screen
        "saved_stations": set(),
        "chosen_stations": set(),
    }

    def load() -> None:
        """Read the operators (the core returns them ordered by last name)."""
        state["operators"] = api.list_operators()
        state["logins"] = {
            row["user_id"]: row["username"] for row in api.list_operator_logins()
        }
        state["stations"] = api.list_workstations()

    # ------------------------------------------------------------ controls

    first_box = w.text_input(hint="مثلاً رضا")
    last_box = w.text_input(hint="مثلاً احمدی")
    first_field, first_err = w.labeled_field("نام *", first_box)
    last_field, last_err = w.labeled_field("نام خانوادگی *", last_box)
    first_field.col = NAME_FIELD_COL
    last_field.col = NAME_FIELD_COL
    username_box = w.text_input(ltr=True)
    password_box = w.password_input(page)
    username_field, username_err = w.labeled_field("نام کاربری *", username_box)
    password_field, password_err = w.labeled_field("رمز عبور *", password_box)
    # rtl=True puts the thumb on the left when the switch is on. Off is drawn pale
    # with a grey outline and thumb, so it reads as inactive next to the filled on.
    account_switch = ft.Switch(
        value=False,
        rtl=True,
        scale=theme.SWITCH_SCALE,
        active_color=theme.COLOR_ON_DARK,
        active_track_color=theme.COLOR_PRIMARY,
        inactive_thumb_color=theme.COLOR_LOCKED,
        inactive_track_color=theme.COLOR_LOCKED_BG,
        track_outline_color={
            ft.ControlState.SELECTED: ft.Colors.TRANSPARENT,
            ft.ControlState.DEFAULT: theme.COLOR_LOCKED,
        },
    )
    banner = w.banner_slot()
    count_chip = w.solid_chip("")
    table_slot = ft.Container()
    search_box = w.text_input(hint="جستجوی نام اپراتور", width=theme.SEARCH_BOX_WIDTH)
    # Holds the form panel; a Column stretches the panel to the slot's full width
    form_slot = w.col([], visible=False)

    # ------------------------------------------------------------ stations

    stations_slot = ft.Container()

    def render_stations() -> None:
        """Rebuild the chips and the warning from the chosen station ids."""
        chosen = state["chosen_stations"]
        chips = [
            _station_chip(
                station["name"],
                station["workstation_id"] in chosen,
                w.guard(
                    page,
                    lambda e, key=station["workstation_id"]: toggle_station(key),
                ),
            )
            for station in state["stations"]
        ]
        controls: list[ft.Control] = [w.text(STATIONS_TITLE, theme.FS_LABEL, True)]
        if not chips:
            controls.append(
                w.text(NO_STATION_DEFINED, theme.FS_SMALL, color=theme.COLOR_TEXT_MUTED)
            )
        else:
            # rtl=True (not rrow): the first chip stays top right when the row wraps
            controls.append(
                ft.Row(chips, wrap=True, rtl=True, spacing=8, run_spacing=8)
            )
            if not chosen:
                controls.append(
                    w.text(
                        NO_STATION_WARNING,
                        theme.FS_SMALL,
                        color=theme.COLOR_WARNING_TEXT,
                    )
                )
        stations_slot.content = w.col(controls, spacing=8)

    def toggle_station(station_id: int) -> None:
        # ^ adds the id if it is missing and removes it if it is there
        state["chosen_stations"] = state["chosen_stations"] ^ {station_id}
        render_stations()
        page.update()

    # ------------------------------------------------------------ list

    def render_table() -> None:
        """Rebuild the table body for the current search text."""
        operators = state["operators"]
        count_chip.content.value = f"{w.fmt(len(operators))} اپراتور"
        visible = [
            op
            for op in operators
            if w.matches_search(state["query"], f"{op['first_name']} {op['last_name']}")
        ]
        if not operators:
            table_slot.content = w.empty_state(
                "هنوز اپراتوری ثبت نشده است",
                "با دکمه‌ی «افزودن اپراتور» اولین اپراتور را اضافه کنید.",
            )
            return
        if not visible:
            table_slot.content = w.empty_state(
                "اپراتوری پیدا نشد", "عبارت دیگری را جستجو کنید."
            )
            return
        rows = [
            [
                op["first_name"],
                op["last_name"],
                w.edit_button(w.guard(page, lambda e, op=op: start_edit(op))),
            ]
            for op in visible
        ]
        table_slot.content = w.data_table(
            ["نام", "نام خانوادگی", ""],
            rows,
            full_width=True,
            last_column_left=True,
        )

    def on_search(e) -> None:
        state["query"] = search_box.value or ""
        render_table()
        page.update()

    search_box.on_change = w.guard(page, on_search)

    # ------------------------------------------------------------ form

    def build_account_card(mode: str) -> ft.Control:
        """Header with the switch; the login fields below it while it is on."""
        is_on = bool(account_switch.value)
        header = ft.Container(
            content=w.rrow(
                [
                    w.col(
                        [
                            w.text(ACCOUNT_TITLE, theme.FS_BODY, True),
                            w.text(
                                ACCOUNT_SUBTITLE,
                                theme.FS_SMALL,
                                color=theme.COLOR_TEXT_MUTED,
                            ),
                        ],
                        spacing=2,
                        expand=True,
                    ),
                    account_switch,
                ],
                spacing=12,
            ),
            bgcolor=theme.COLOR_APP_BG,
            padding=theme.ACCOUNT_CARD_PADDING,
        )
        fields = [
            username_field,
            password_field,
        ]
        if mode == MODE_EDIT and state["editing_id"] in state["logins"]:
            fields.append(
                w.text(LOGIN_NOTE, theme.FS_SMALL, color=theme.COLOR_TEXT_MUTED)
            )
        render_stations()
        fields.append(stations_slot)
        body = ft.Container(
            content=w.col(fields, spacing=12),
            padding=theme.ACCOUNT_CARD_PADDING,
            visible=is_on,
        )
        return ft.Container(
            content=w.col([header, body], spacing=0),
            border=ft.Border.all(1, theme.COLOR_CARD_BORDER),
            border_radius=theme.TABLE_RADIUS,
            clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
        )

    def build_form_panel(mode: str) -> ft.Control:
        """Build the form panel of this mode: names, account card and buttons."""
        title, subtitle = FORM_TEXTS[mode]
        # ResponsiveRow places the first child on the left, so the order is reversed
        # to keep the first name on the right (the page reads right to left)
        names = ft.ResponsiveRow(
            [last_field, first_field],
            spacing=16,
            run_spacing=17,
            vertical_alignment=ft.CrossAxisAlignment.START,
        )
        body = w.col(
            [
                banner,
                names,
                build_account_card(mode),
                w.rrow([save_button, cancel_button], spacing=11),
            ],
            spacing=17,
        )
        return w.panel(title, subtitle, body, roomy=True)

    def sync_mode() -> None:
        """Show or hide the form panel and set its texts and width for the mode."""
        mode = state["mode"]
        editing = mode == MODE_EDIT
        form_slot.visible = mode != MODE_BROWSE
        if mode != MODE_BROWSE:
            list_panel.expand, form_slot.expand = LIST_FORM_RATIO[mode]
            form_slot.controls = [build_form_panel(mode)]
        if editing:
            save_button.content.value = SAVE_EDIT_LABEL
        elif account_switch.value:
            save_button.content.value = ADD_WITH_LOGIN_LABEL
        else:
            save_button.content.value = ADD_LABEL

    def reset_form() -> None:
        """Empty the form fields; the caller sets the mode afterwards."""
        state["editing_id"] = None
        state["saved_stations"] = set()
        state["chosen_stations"] = set()
        first_box.value = ""
        last_box.value = ""
        username_box.value = ""
        password_box.value = ""
        account_switch.value = False
        w.set_password_hidden(password_box, True)
        w.hide_banner(banner)
        w.clear_errors([first_err, last_err, username_err, password_err])

    def open_add(e) -> None:
        reset_form()
        state["mode"] = MODE_ADD
        sync_mode()
        trace.ok("OPERATORS.MODE", "add")
        page.update()

    def start_edit(operator) -> None:
        try:
            allowed = api.list_operator_workstations(operator["user_id"])
        except ValidationError as error:
            trace.warn("OPERATORS.EDIT", str(error))
            w.show_toast(page, str(error), "error")
            return
        reset_form()
        state["saved_stations"] = {row["workstation_id"] for row in allowed}
        state["chosen_stations"] = set(state["saved_stations"])
        state["mode"] = MODE_EDIT
        state["editing_id"] = operator["user_id"]
        first_box.value = operator["first_name"]
        last_box.value = operator["last_name"]
        username_box.value = state["logins"].get(operator["user_id"], "")
        account_switch.value = operator["user_id"] in state["logins"]
        sync_mode()
        trace.ok("OPERATORS.EDIT", f"operator {operator['user_id']}")
        page.update()

    def close_panel() -> None:
        """Back to browse mode: empty form, panel hidden, table at full width."""
        reset_form()
        state["mode"] = MODE_BROWSE
        sync_mode()

    def on_cancel(e) -> None:
        close_panel()
        trace.ok("OPERATORS.MODE", "browse (cancelled)")
        page.update()

    def on_submit(e) -> None:
        """Check the typing-level problems here; every other rule is in the core."""
        w.hide_banner(banner)
        w.clear_errors([first_err, last_err])
        first_name = (first_box.value or "").strip()
        last_name = (last_box.value or "").strip()
        problems = False
        if not first_name:
            w.show_error(first_err, "نام را وارد کنید.")
            problems = True
        if not last_name:
            w.show_error(last_err, "نام خانوادگی را وارد کنید.")
            problems = True
        login = None
        if state["mode"] == MODE_ADD and account_switch.value:
            login = read_login()
            problems = problems or login is None
        if problems:
            page.update()
            return
        editing_id = state["editing_id"]
        full_name = f"{first_name} {last_name}"
        if editing_id is None:
            # With the account off the chips are hidden, so none are sent
            stations = sorted(state["chosen_stations"]) if login else []
            try:
                api.create_operator(
                    first_name,
                    last_name,
                    *(login or (None, None)),
                    workstation_ids=stations,
                )
            except ValidationError as error:
                show_rejection(str(error))
                return
            finish(f"اپراتور «{full_name}» ثبت شد.")
            return

        # Edit mode: check the account fields before anything is sent
        old_username = state["logins"].get(editing_id)
        if account_switch.value:
            username = (username_box.value or "").strip()
            if username != old_username or password_box.value:
                login = read_login()
                if login is None:
                    page.update()
                    return
        if old_username is not None and not account_switch.value:
            confirm_remove(first_name, last_name)
        else:
            save_edit(first_name, last_name, login, remove=False)

    def save_edit(
        first_name: str,
        last_name: str,
        login: tuple[str, str] | None,
        remove: bool,
    ) -> None:
        """Save the names, then the login and the stations if they changed."""
        operator_id = state["editing_id"]
        try:
            api.update_operator(operator_id, first_name, last_name)
        except ValidationError as error:
            show_rejection(str(error))
            return
        saved = ["نام"]
        failing = "حساب کاربری"
        try:
            if remove:
                api.remove_operator_login(operator_id)
            elif login is not None:
                api.set_operator_login(operator_id, *login)
            if remove or login is not None:
                saved.append(failing)
            failing = STATIONS_TITLE
            chosen = state["chosen_stations"]
            # With the account off the chips are hidden, so nothing is sent
            if account_switch.value and chosen != state["saved_stations"]:
                api.set_operator_workstations(operator_id, sorted(chosen))
        except ValidationError as error:
            # The panel stays open; the table already shows the new names
            load()
            render_table()
            done = " و ".join(saved)
            show_rejection(f"{done} ذخیره شد، ولی {failing} نه: {error}")
            return
        finish(f"تغییرات «{first_name} {last_name}» ذخیره شد.")

    def show_rejection(message: str) -> None:
        """The panel stays open so the user can fix the fields."""
        trace.warn("OPERATORS.SUBMIT", message)
        w.show_banner(banner, message, "error")
        page.update()

    def finish(message: str) -> None:
        # The password is never logged
        trace.ok("OPERATORS.SUBMIT", message)
        close_panel()
        load()
        render_table()
        page.update()
        # The banner sits inside the hidden panel, so success is shown as a toast
        w.show_toast(page, message)

    def read_login() -> tuple[str, str] | None:
        """The typed username and password, or None after showing what is missing."""
        w.clear_errors([username_err, password_err])
        username = (username_box.value or "").strip()
        password = password_box.value or ""
        if not username:
            w.show_error(username_err, "نام کاربری را وارد کنید.")
        if not password:
            w.show_error(password_err, "رمز عبور را وارد کنید.")
        return (username, password) if username and password else None

    def confirm_remove(first_name: str, last_name: str) -> None:
        """Removing a login is confirmed at save time; cancelling saves nothing."""

        def on_confirm(e) -> None:
            page.pop_dialog()
            save_edit(first_name, last_name, None, remove=True)

        def line(mark: str, color: str, message: str) -> ft.Control:
            return w.rrow(
                [
                    ft.Icon(mark, size=theme.ICON_SIZE_SMALL, color=color),
                    w.text(message),
                ],
                spacing=6,
            )

        effects = ft.Container(
            content=w.col(
                [
                    line(
                        ft.Icons.CLOSE,
                        theme.COLOR_ERROR,
                        "دیگر نمی‌تواند وارد برنامه شود.",
                    ),
                    line(
                        ft.Icons.CHECK,
                        theme.COLOR_DONE,
                        "اپراتور و سابقه‌ی کارهایش باقی می‌ماند.",
                    ),
                ],
                spacing=8,
            ),
            bgcolor=theme.COLOR_APP_BG,
            border_radius=theme.TABLE_RADIUS,
            padding=14,
        )
        page.show_dialog(
            w.card_dialog(
                w.dialog_title(
                    ft.Icons.PERSON_REMOVE_OUTLINED,
                    "حساب کاربری حذف شود؟",
                    f"اپراتور: {first_name} {last_name}",
                ),
                effects,
                [
                    w.dialog_cancel_button(
                        w.guard(page, lambda e: page.pop_dialog()),
                        autofocus=True,
                        neutral=True,
                    ),
                    w.dialog_danger_button(
                        "ذخیره و حذف حساب", w.guard(page, on_confirm)
                    ),
                ],
            )
        )

    def on_account_switch(e) -> None:
        w.clear_errors([username_err, password_err])
        sync_mode()
        page.update()

    account_switch.on_change = w.guard(page, on_account_switch)
    save_button = w.primary_button(ADD_LABEL, w.guard(page, on_submit))
    cancel_button = w.secondary_button("انصراف", w.guard(page, on_cancel))
    add_button = w.primary_button("＋ " + ADD_LABEL, w.guard(page, open_add))

    # ------------------------------------------------------------ layout

    toolbar = w.rrow(
        [
            w.text(
                "مرتب‌شده بر اساس نام خانوادگی",
                theme.FS_SMALL,
                color=theme.COLOR_TEXT_MUTED,
            ),
            ft.Container(expand=True),  # pushes the search_box to the far left,
            search_box,
        ]
    )
    # In browse mode the form slot is hidden, so this panel fills the whole row
    list_panel = w.panel(
        "فهرست اپراتورها",
        "این فهرست در فرم ثبت عملیات نمایش داده می‌شود.",
        w.col([toolbar, table_slot]),
        trailing=count_chip,
        expand=3,
    )

    load()
    render_table()
    sync_mode()  # first fill; the page is not mounted yet, so no update() here
    # Title on the right, the add button at the far left
    header = w.rrow(
        [
            ft.Container(
                content=w.page_title(
                    "تعاریف پایه",
                    "اپراتورها",
                    "نام اپراتورهایی را که هنگام پایان هر مرحله از فهرست انتخاب می‌شوند ثبت کنید.",
                ),
                expand=True,
            ),
            add_button,
        ],
        vertical_alignment=ft.CrossAxisAlignment.START,
    )
    return w.page_column(
        [
            header,
            # rrow shows the first control on the right: list right, form left
            w.rrow(
                [list_panel, form_slot],
                spacing=16,
                vertical_alignment=ft.CrossAxisAlignment.START,
            ),
        ]
    )
