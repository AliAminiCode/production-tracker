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
  unknown id comes back from services as a ValidationError and is shown in the banner.
"""

import flet as ft

from production_tracker.ui import theme, trace
from production_tracker.ui import widgets as w

MODE_BROWSE = "browse"
MODE_ADD = "add"
MODE_EDIT = "edit"

ADD_LABEL = "افزودن اپراتور"
SAVE_EDIT_LABEL = "ذخیره‌ی تغییرات"

# Column span of each name field in a 12-column grid. On a window at least as wide
# as the "xl" breakpoint (1200 px) each field takes 6 of 12 columns (about half),
# below it each field takes all 12 and the fields stack.
NAME_FIELD_COL = {"xs": 12, "xl": 6}

# (panel title, panel subtitle, note under the fields) for each open mode
FORM_TEXTS = {
    MODE_ADD: (
        "افزودن اپراتور",
        "نام و نام خانوادگی برای انتخاب در فرم اپراتور.",
        "اطلاعات اپراتور بعداً قابل ویرایش است؛ حذف ممکن نیست.",
    ),
    MODE_EDIT: (
        "ویرایش اپراتور",
        "نام و نام خانوادگی اپراتور را به‌روزرسانی کنید.",
        ("تغییر نام در گزارش‌ها و کارهای قبلی هم دیده می‌شود. حذف اپراتور ممکن نیست."),
    ),
}

# Width ratio (list : form) while the form panel is open: 3 : 2 gives 60% and 40%.
LIST_FORM_RATIO = {MODE_ADD: (3, 2), MODE_EDIT: (3, 2)}


def build_operators_page(page: ft.Page, services, conn) -> ft.Control:
    """Build the operators page; `services` is the production_tracker.services module."""
    state = {
        "mode": MODE_BROWSE,
        "editing_id": None,
        "query": "",
        "operators": [],
    }

    def load() -> None:
        """Read the operators (services returns them ordered by last name)."""
        state["operators"] = services.list_operators(conn)

    # ------------------------------------------------------------ controls

    first_box = w.text_input(hint="مثلاً رضا")
    last_box = w.text_input(hint="مثلاً احمدی")
    first_field, first_err = w.labeled_field("نام *", first_box)
    last_field, last_err = w.labeled_field("نام خانوادگی *", last_box)
    first_field.col = NAME_FIELD_COL
    last_field.col = NAME_FIELD_COL
    banner = w.banner_slot()
    mode_chip = w.neutral_chip("")
    count_chip = w.neutral_chip("")
    table_slot = ft.Container()
    search_box = w.text_input(hint="جستجوی نام اپراتور", width=320)
    # Holds the form panel; a Column stretches the panel to the slot's full width
    form_slot = w.col([], visible=False)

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
                ft.TextButton(
                    content=w.text("ویرایش", theme.FS_LABEL, True, theme.COLOR_PRIMARY),
                    on_click=w.guard(page, lambda e, op=op: start_edit(op)),
                ),
            ]
            for op in visible
        ]
        table_slot.content = w.data_table(
            ["نام", "نام خانوادگی", "عملیات"], rows, full_width=True
        )

    def on_search(e) -> None:
        state["query"] = search_box.value or ""
        render_table()
        page.update()

    search_box.on_change = w.guard(page, on_search)

    # ------------------------------------------------------------ form

    def build_form_panel(mode: str) -> ft.Control:
        """Build the form panel with the title, subtitle and note of this mode."""
        title, subtitle, note_text = FORM_TEXTS[mode]
        note = w.note_box(note_text)
        note.border = ft.Border.all(1, theme.COLOR_CARD_BORDER)
        # ResponsiveRow places the first child on the left, so the order is reversed
        # to keep the first name on the right (the page reads right to left)
        names = ft.ResponsiveRow(
            [last_field, first_field],
            spacing=12,
            run_spacing=14,
            vertical_alignment=ft.CrossAxisAlignment.START,
        )
        body = w.col(
            [
                banner,
                names,
                note,
                w.rrow([save_button, cancel_button], spacing=10),
            ],
            spacing=14,
        )
        return w.panel(title, subtitle, body, trailing=mode_chip)

    def sync_mode() -> None:
        """Show or hide the form panel and set its texts and width for the mode."""
        mode = state["mode"]
        editing = mode == MODE_EDIT
        form_slot.visible = mode != MODE_BROWSE
        if mode != MODE_BROWSE:
            list_panel.expand, form_slot.expand = LIST_FORM_RATIO[mode]
            form_slot.controls = [build_form_panel(mode)]
        mode_chip.content.value = "در حال ویرایش" if editing else "افزودن"
        save_button.content.value = SAVE_EDIT_LABEL if editing else ADD_LABEL

    def reset_form() -> None:
        """Empty the form fields; the caller sets the mode afterwards."""
        state["editing_id"] = None
        first_box.value = ""
        last_box.value = ""
        w.hide_banner(banner)
        w.clear_errors([first_err, last_err])

    def open_add(e) -> None:
        reset_form()
        state["mode"] = MODE_ADD
        sync_mode()
        trace.ok("OPERATORS.MODE", "add")
        page.update()

    def start_edit(operator) -> None:
        reset_form()
        state["mode"] = MODE_EDIT
        state["editing_id"] = operator["operator_id"]
        first_box.value = operator["first_name"]
        last_box.value = operator["last_name"]
        sync_mode()
        trace.ok("OPERATORS.EDIT", f"operator {operator['operator_id']}")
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
        """Check the typing-level problems here; every other rule is in services."""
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
        if problems:
            page.update()
            return
        editing_id = state["editing_id"]
        full_name = f"{first_name} {last_name}"
        try:
            if editing_id is None:
                services.create_operator(conn, first_name, last_name)
                message = f"اپراتور «{full_name}» ثبت شد."
            else:
                services.update_operator(conn, editing_id, first_name, last_name)
                message = f"مشخصات اپراتور به «{full_name}» تغییر کرد."
        except services.ValidationError as error:
            # The panel stays open so the user can fix the names
            trace.warn("OPERATORS.SUBMIT", str(error))
            w.show_banner(banner, str(error), "error")
            page.update()
            return
        trace.ok("OPERATORS.SUBMIT", f"saved '{full_name}' (editing={editing_id})")
        close_panel()
        load()
        render_table()
        page.update()
        # The banner sits inside the hidden panel, so success is shown as a toast
        w.show_toast(page, message)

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
