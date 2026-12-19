"""Parts page: a searchable list of parts and a full-width form to add or edit one.

Modes (state["mode"]): browse (table only), add (fields and an interactive plan
draft), edit (code, name, drawing and the saved plan as a read-only tree).
`sync_mode()` is the single place that shows the table or the form panel.

- Only typing-level checks happen here; every other rule comes back from the client
  as a ValidationError and is shown in the banner.
- Edit mode never types a path: "replace file" picks a PDF whose full path waits in
  state["new_pdf"] until the core copies it on save.
- The plan draft lives in memory until the save; a saved plan is display only.
- PDFs are opened with Windows (os.startfile) from a local path: the client's path for
  the saved drawing, or the file the user just picked with FilePicker. With a remote
  client the saved drawing will be a downloaded temp file and a picked file will be
  uploaded when the part is saved.
"""

import os
from pathlib import Path

import flet as ft

from production_tracker.client import ValidationError
from production_tracker.ui import theme, trace
from production_tracker.ui import widgets as w
from production_tracker.ui.tree_view import build_tree_view

MODE_BROWSE = "browse"
MODE_ADD = "add"
MODE_EDIT = "edit"

ADD_LABEL = "ثبت قطعه"
SAVE_LABEL = "ذخیره‌ی تغییرات"

EDIT_NOTE = (
    "برای ذخیره‌ی تغییرات روی «ذخیره‌ی تغییرات» بزنید. اگر نمی‌خواهید چیزی "
    "ذخیره شود، روی «بازگشت به قطعات» بزنید؛ اطلاعات قبلی بدون تغییر می‌ماند. "
    "برای عوض کردن نقشه، «جایگزینی فایل…» را بزنید و PDF تازه را انتخاب کنید؛ "
    "با «نمایش PDF فعلی» می‌توانید نقشه‌ی انتخاب‌شده را ببینید. "
    "تغییر کد یا نام قطعه در گزارش‌ها و سفارش‌های قبلی هم دیده می‌شود. "
    "روند تولید و حذف قطعه در این صفحه ممکن نیست."
)
ADD_NOTE = (
    "روند تولید همراه با قطعه ذخیره می‌شود و پس از ثبت قابل ویرایش نیست. "
    "فایل PDF انتخاب‌شده در پوشه‌ی نقشه‌های برنامه کپی می‌شود و اگر فایلی با "
    "همان نام آنجا باشد، ثبت انجام نمی‌شود."
)

ADD_PATH_LABEL = "فایل نقشه (مسیر کامل فایل PDF)"
ADD_PATH_HINT = "مثلاً C:\\Users\\Ali\\Desktop\\roller.pdf"
EDIT_PATH_LABEL = "فایل نقشه‌ی فعلی"
BROWSE_LABEL = "انتخاب فایل…"
REPLACE_LABEL = "جایگزینی فایل…"
SHOW_LABEL = "نمایش PDF فعلی"


def _soft_border() -> dict:
    """Rounded field border for popup dialogs (grey, thicker teal while focused)."""
    return {
        ft.ControlState.DEFAULT: ft.OutlineInputBorder(
            border_radius=theme.DIALOG_FIELD_RADIUS,
            side=ft.BorderSide(1, theme.COLOR_FIELD_BORDER),
        ),
        ft.ControlState.FOCUSED: ft.OutlineInputBorder(
            border_radius=theme.DIALOG_FIELD_RADIUS,
            side=ft.BorderSide(2, theme.COLOR_PRIMARY),
        ),
    }


def _readonly_border() -> dict:
    """Thin light border for a read-only field; it looks the same when focused."""
    border = ft.OutlineInputBorder(
        border_radius=theme.FIELD_RADIUS,
        side=ft.BorderSide(1, theme.COLOR_CARD_BORDER),
    )
    return {ft.ControlState.DEFAULT: border, ft.ControlState.FOCUSED: border}


def _required_label(label: str) -> ft.Text:
    """Bold field label followed by a red star (the star sits left of the text in RTL)."""
    base = {
        "size": theme.FS_LABEL,
        "font_family": theme.FONT_FAMILY_BOLD,
        "weight": ft.FontWeight.W_700,
    }
    return ft.Text(
        spans=[
            ft.TextSpan(label, style=ft.TextStyle(color=theme.COLOR_TEXT, **base)),
            ft.TextSpan(" *", style=ft.TextStyle(color=theme.COLOR_ERROR, **base)),
        ],
        rtl=True,
        text_align=ft.TextAlign.RIGHT,
    )


def _required_field(
    label: str, control: ft.Control, editable: ft.Control | None = None
) -> tuple[ft.Column, ft.Container]:
    """labeled_field with a red-star label; the label is given without the star."""
    field, error = w.labeled_field(label, control, editable=editable)
    field.controls[0] = _required_label(label)
    return field, error


def _rich_text(*pieces: tuple[str, bool]) -> ft.Text:
    """One RTL paragraph built from (text, bold) pieces."""

    def style(bold: bool) -> ft.TextStyle:
        return ft.TextStyle(
            size=theme.FS_BODY,
            color=theme.COLOR_TEXT,
            font_family=theme.FONT_FAMILY_BOLD if bold else theme.FONT_FAMILY,
            weight=ft.FontWeight.W_700 if bold else ft.FontWeight.W_400,
        )

    return ft.Text(
        spans=[ft.TextSpan(piece, style=style(bold)) for piece, bold in pieces],
        rtl=True,
        text_align=ft.TextAlign.RIGHT,
    )


def build_parts_page(page: ft.Page, api) -> ft.Control:
    """Build the parts page; `api` is a production_tracker.client object."""
    state = {
        "mode": MODE_BROWSE,
        "editing_id": None,
        "query": "",
        "parts": [],
        "plans": {},
        "station_names": {},
        "draft": [],
        "current_pdf": None,
        "new_pdf": None,
    }

    def load() -> None:
        """Read the parts, the plan steps of each and the station names."""
        state["parts"] = api.list_parts()
        state["plans"] = {
            part["part_id"]: api.list_opc_steps(part["part_id"])
            for part in state["parts"]
        }
        state["station_names"] = {
            ws["workstation_id"]: ws["name"] for ws in api.list_workstations()
        }

    # ------------------------------------------------------------ controls

    code_box = w.text_input(ltr=True, hint="مثلاً P-003")
    name_box = w.text_input(hint="مثلاً دسته‌ی نورد")
    code_field, code_err = _required_field("کد قطعه", code_box)
    name_field, name_err = _required_field("نام قطعه", name_box)
    # Add mode: the full path of the PDF to copy, typed or picked with the button
    path_box = w.text_input(ltr=True, hint=ADD_PATH_HINT, expand=True)
    browse_button = w.white_button(w.secondary_button(BROWSE_LABEL, None))
    path_field, path_err = _required_field(
        ADD_PATH_LABEL, w.rrow([path_box, browse_button]), editable=path_box
    )
    # Edit mode: the current file name (read only) with its two buttons; the click
    # handlers are set below, after the functions they use exist
    current_box = w.text_input(ltr=True, read_only=True, expand=True)
    current_box.bgcolor = theme.COLOR_SOFT_BG
    current_box.border = _readonly_border()
    replace_button = w.white_button(w.secondary_button(REPLACE_LABEL, None))
    show_button = w.white_button(w.secondary_button(SHOW_LABEL, None))
    # The viewer button carries a file icon on the right of its text
    show_button.content = w.rrow(
        [
            ft.Icon(
                ft.Icons.INSERT_DRIVE_FILE_OUTLINED,
                size=theme.ICON_SIZE,
                color=theme.COLOR_PRIMARY,
            ),
            w.text(SHOW_LABEL, theme.FS_BODY, True, theme.COLOR_PRIMARY),
        ],
        spacing=8,
        tight=True,
    )
    banner = w.banner_slot()
    count_chip = w.solid_chip("")
    table_slot = ft.Container()
    search_box = w.text_input(
        hint="جستجوی کد یا نام قطعه", width=theme.SEARCH_BOX_WIDTH
    )
    # Holds the add or edit panel
    panel_slot = w.col([], visible=False)
    # Plan panel of add mode; render_plan() refills it after every change
    plan_slot = ft.Container()
    # "Add part" button in browse mode, "back to parts" in the other modes
    action_slot = ft.Container()

    # ------------------------------------------------------------ list

    def render_table() -> None:
        """Rebuild the table body for the current search text."""
        parts = state["parts"]
        count_chip.content.value = f"{w.fmt(len(parts))} قطعه"
        visible = [
            part
            for part in parts
            if w.matches_search(state["query"], f"{part['code']} {part['name']}")
        ]
        if not parts:
            table_slot.content = w.empty_state(
                "هنوز قطعه‌ای ثبت نشده است",
                "با دکمه‌ی «افزودن قطعه» اولین قطعه را اضافه کنید.",
            )
            return
        if not visible:
            table_slot.content = w.empty_state(
                "قطعه‌ای پیدا نشد", "عبارت دیگری را جستجو کنید."
            )
            return
        rows = [
            [
                part["code"],
                part["name"],
                w.fmt(len(state["plans"][part["part_id"]])),
                w.edit_button(w.guard(page, lambda e, part=part: start_edit(part))),
            ]
            for part in visible
        ]
        table_slot.content = w.data_table(
            ["کد قطعه", "نام قطعه", "تعداد مرحله", ""],
            rows,
            full_width=True,
            last_column_left=True,
        )

    def on_search(e) -> None:
        state["query"] = search_box.value or ""
        render_table()
        page.update()

    search_box.on_change = w.guard(page, on_search)

    # ------------------------------------------------------------ edit rows

    def edit_rows() -> ft.Control:
        """Row 1: code and name. Row 2: current file with its two buttons on the left."""
        code_field.col = {"xs": 4}
        name_field.col = {"xs": 8}
        # ResponsiveRow places the first child on the left (the page reads right to left)
        first = ft.ResponsiveRow(
            [name_field, code_field],
            spacing=12,
            vertical_alignment=ft.CrossAxisAlignment.START,
        )
        # rrow: file box on the right (it fills the row), then the viewer, then replace
        file_row = w.rrow([current_box, show_button, replace_button], spacing=12)
        second = w.col(
            [w.text(EDIT_PATH_LABEL, theme.FS_LABEL, True), file_row], spacing=4
        )
        return w.col([first, second], spacing=14)

    # ------------------------------------------------------------ edit panel

    def build_plan_panel(part) -> ft.Control:
        """The read-only tree of the part's plan, or a note when it has none."""
        steps = state["plans"][part["part_id"]]
        if steps:
            rows = w.draft_rows_for_tree(w.plan_to_draft(steps), state["station_names"])
            body = build_tree_view(rows, show_status=False, auto_height=True)
        else:
            body = w.empty_state(
                "برای این قطعه روندی ثبت نشده است",
                "قطعه‌ی بدون روند تولید قابل سفارش نیست.",
            )
        return w.panel(
            "روند تولید قطعه",
            "فقط نمایش؛ روند پس از ثبت قابل ویرایش نیست.",
            body,
            trailing=w.solid_chip(f"{w.fmt(len(steps))} مرحله"),
        )

    def build_edit_panel(part) -> ft.Control:
        """Edit panel: the rows, a note, the save button and the read-only plan tree."""
        note = w.info_note(EDIT_NOTE)
        form = w.panel(
            "ویرایش قطعه",
            "کد، نام و فایل نقشه‌ی قطعه را به‌روزرسانی کنید.",
            w.col(
                [
                    banner,
                    edit_rows(),
                    note,
                    ft.Divider(height=1, color=theme.COLOR_ROW_LINE),
                    w.rrow([save_button]),
                ],
                spacing=14,
            ),
        )
        return w.col([form, build_plan_panel(part)], spacing=16)

    # ------------------------------------------------------------ add panel: plan draft

    def show_card(
        title: str | ft.Control,
        body: ft.Control,
        actions: list[ft.Control],
        bottom_padding: int | None = None,
    ) -> None:
        """Show a popup: title and body on white, then a soft footer holding the buttons."""
        if isinstance(title, str):
            title = w.text(title, theme.FS_SECTION_TITLE, True)
        pad = theme.DIALOG_PADDING
        top = ft.Container(
            content=w.col([title, body], spacing=20, tight=True),
            padding=ft.Padding(
                left=pad,
                top=pad,
                right=pad,
                bottom=pad if bottom_padding is None else bottom_padding,
            ),
        )
        # The footer spans the full dialog width; the dialog clips its corners
        footer = ft.Container(
            content=ft.Row(
                actions,
                alignment=ft.MainAxisAlignment.END,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=10,
            ),
            bgcolor=theme.COLOR_SOFT_BG,
            padding=ft.Padding(
                left=pad,
                top=theme.DIALOG_FOOTER_PADDING_V,
                right=pad,
                bottom=theme.DIALOG_FOOTER_PADDING_V,
            ),
        )
        page.show_dialog(
            ft.AlertDialog(
                modal=True,
                bgcolor=theme.COLOR_CARD,
                shape=ft.RoundedRectangleBorder(radius=theme.DIALOG_RADIUS),
                clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
                content_padding=ft.Padding.all(0),
                # Flet always builds an (empty) actions area; its default padding
                # left a white strip under the footer
                actions_padding=ft.Padding.all(0),
                content=ft.Container(
                    content=w.col(
                        [top, ft.Divider(height=1, color=theme.COLOR_ROW_LINE), footer],
                        spacing=0,
                        tight=True,
                    ),
                    width=theme.DIALOG_WIDTH,
                ),
            )
        )

    def close_dialog(e) -> None:
        page.pop_dialog()

    def rounded(button, padding: int | None = None):
        """Give a popup button the popup corner radius, and wider sides if asked."""
        button.style.shape = ft.RoundedRectangleBorder(radius=theme.DIALOG_FIELD_RADIUS)
        if padding is not None:
            button.style.padding = ft.Padding(
                left=padding, top=0, right=padding, bottom=0
            )
        return button

    def cancel_button(autofocus: bool = False) -> ft.Control:
        button = rounded(
            w.secondary_button(
                "انصراف", w.guard(page, close_dialog), theme.FIELD_HEIGHT
            )
        )
        button.style.bgcolor = theme.COLOR_CARD
        button.style.side = ft.BorderSide(
            theme.DIALOG_CANCEL_BORDER, theme.COLOR_PRIMARY
        )
        # The default focus tint would make the autofocused button look grey
        button.style.overlay_color = {ft.ControlState.FOCUSED: ft.Colors.TRANSPARENT}
        button.autofocus = autofocus
        return button

    def step_by_no(step_no: int) -> dict:
        return next(s for s in state["draft"] if s["step_no"] == step_no)

    def render_plan() -> None:
        """Rebuild the plan panel of add mode from the draft."""
        draft = state["draft"]
        if draft:
            rows = w.draft_rows_for_tree(draft, state["station_names"])
            body = w.col(
                [
                    w.info_note(
                        "برای افزودن فرزند، ویرایش یا حذف، روی یک مرحله کلیک کنید."
                    ),
                    # The draft tree sits in its own soft box, like the reference design
                    ft.Container(
                        content=build_tree_view(
                            rows,
                            show_status=False,
                            on_step_click=on_pick,
                            auto_height=True,
                        ),
                        bgcolor=theme.COLOR_SOFT_BG,
                        border=ft.Border.all(1, theme.COLOR_CARD_BORDER),
                        border_radius=theme.TABLE_RADIUS,
                        padding=16,
                        clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
                    ),
                ],
                spacing=12,
            )
        else:
            # The root button sits centered under the message
            root_button = w.secondary_button(
                "＋ افزودن مرحله‌ی ریشه", w.guard(page, on_add_root_click)
            )
            body = w.col(
                [
                    w.empty_state(
                        "هنوز مرحله‌ای اضافه نشده است",
                        "با «افزودن مرحله‌ی ریشه» شروع کنید؛ مرحله‌های بعدی فرزند آن‌اند.",
                    ),
                    ft.Row([root_button], alignment=ft.MainAxisAlignment.CENTER),
                ],
                spacing=0,
            )
        plan_slot.content = w.panel(
            "روند تولید قطعه",
            "پیش‌نویس؛ همراه با قطعه ذخیره می‌شود و پس از ثبت قابل ویرایش نیست.",
            body,
            trailing=w.solid_chip(f"{w.fmt(len(draft))} مرحله"),
        )

    def action_row(icon, label: str, on_click, color: str | None = None) -> ft.Control:
        """One tappable row of the action popup: icon on the right, then the label."""
        return ft.Container(
            content=w.rrow(
                [
                    ft.Icon(icon, size=22, color=color or theme.COLOR_PRIMARY),
                    w.text(label, theme.FS_BODY, False, color or theme.COLOR_TEXT),
                ],
                spacing=14,
            ),
            padding=ft.Padding(left=8, top=14, right=8, bottom=14),
            border_radius=theme.DIALOG_FIELD_RADIUS,
            ink=True,
            on_click=on_click,
        )

    def pick_step(step_no) -> None:
        """Called by the tree with the clicked step number: ask which action to do."""
        step = step_by_no(step_no)
        station = state["station_names"][step["workstation_id"]]
        trace.ok("PARTS.PICK_STEP", f"step {step_no}")

        def on_add_child(e) -> None:
            page.pop_dialog()
            open_step_dialog(parent_no=step_no)

        def on_edit(e) -> None:
            page.pop_dialog()
            open_step_dialog(editing=step)

        def on_delete(e) -> None:
            page.pop_dialog()
            open_delete_dialog(step_no)

        body = w.col(
            [
                w.text(
                    step["description"], theme.FS_LABEL, color=theme.COLOR_TEXT_MUTED
                ),
                action_row(ft.Icons.ADD, "افزودن فرزند", w.guard(page, on_add_child)),
                action_row(
                    ft.Icons.EDIT_OUTLINED,
                    "ویرایش اطلاعات مرحله",
                    w.guard(page, on_edit),
                ),
                ft.Divider(height=1, color=theme.COLOR_ROW_LINE),
                # Red icon and text mark the destructive action
                action_row(
                    ft.Icons.DELETE_OUTLINE,
                    "حذف مرحله و فرزندانش",
                    w.guard(page, on_delete),
                    theme.COLOR_ERROR,
                ),
            ],
            spacing=2,
            tight=True,
        )
        show_card(f"مرحله‌ی {w.fmt(step_no)} · {station}", body, [cancel_button()])

    # guard only forwards its one argument, so it also works with a step number
    on_pick = w.guard(page, pick_step)

    def open_step_dialog(
        parent_no: int | None = None, editing: dict | None = None
    ) -> None:
        """Ask for the station and description of a step; add it or edit `editing`."""
        station_names = state["station_names"]
        if not station_names:
            w.show_toast(page, "ابتدا یک ایستگاه تعریف کنید.", "error")
            return
        station_box = w.dropdown(
            "انتخاب ایستگاه",
            [(str(key), name) for key, name in station_names.items()],
            width=None,
            rtl=True,
        )
        station_box.expand = True
        station_box.border = _soft_border()
        desc_box = w.text_input(hint="مثلاً فرزکاری بدنه", multiline=True, min_lines=3)
        desc_box.height = None
        desc_box.content_padding = ft.Padding(left=12, top=12, right=12, bottom=12)
        desc_box.border = _soft_border()
        if editing is not None:
            station_box.value = str(editing["workstation_id"])
            desc_box.value = editing["description"]
        station_field, station_err = w.labeled_field(
            "ایستگاه", w.rrow([station_box]), editable=station_box
        )
        desc_field, desc_err = w.labeled_field("شرح کار", desc_box)

        def on_confirm(e) -> None:
            """Check the typing-level problems; the core checks the whole plan later."""
            w.clear_errors([station_err, desc_err])
            description = (desc_box.value or "").strip()
            problems = False
            if not station_box.value:
                w.show_error(station_err, "یک ایستگاه انتخاب کنید.")
                problems = True
            if not description:
                w.show_error(desc_err, "شرح کار را وارد کنید.")
                problems = True
            if problems:
                page.update()
                return
            if editing is not None:
                # Only the station and the description change; the tree shape is kept
                editing["workstation_id"] = int(station_box.value)
                editing["description"] = description
                trace.ok("PARTS.EDIT_STEP", f"step {editing['step_no']}")
            else:
                draft = state["draft"]
                step_no = max((s["step_no"] for s in draft), default=0) + 1
                draft.append(
                    {
                        "step_no": step_no,
                        "workstation_id": int(station_box.value),
                        "parent_step_no": parent_no,
                        "description": description,
                    }
                )
                trace.ok("PARTS.ADD_STEP", f"step {step_no} under {parent_no}")
            page.pop_dialog()
            render_plan()
            page.update()

        if editing is not None:
            title = f"ویرایش مرحله‌ی {w.fmt(editing['step_no'])}"
            confirm_label = "ذخیره‌ی تغییرات"
        elif parent_no is None:
            title = "افزودن مرحله‌ی ریشه"
            confirm_label = "افزودن مرحله"
        else:
            title = f"افزودن فرزند به مرحله‌ی {w.fmt(parent_no)}"
            confirm_label = "افزودن مرحله"
        # tight=True: without it the Column fills the dialog's full height
        body = w.col([station_field, desc_field], spacing=18, tight=True)
        show_card(
            title,
            body,
            [
                cancel_button(),
                rounded(
                    w.primary_button(
                        confirm_label, w.guard(page, on_confirm), theme.FIELD_HEIGHT
                    ),
                    theme.DIALOG_PRIMARY_PADDING,
                ),
            ],
        )

    def open_delete_dialog(step_no: int) -> None:
        """Ask for confirmation, naming how many steps the delete removes."""
        step = step_by_no(step_no)
        station = state["station_names"][step["workstation_id"]]
        removed = len(state["draft"]) - len(
            w.remove_with_descendants(state["draft"], step_no)
        )
        if removed == 1:
            message = _rich_text(
                ("مرحله‌ی ", False),
                (w.fmt(step_no), True),
                (" ", False),
                (f"«{station}»", True),
                (" از پیش‌نویس حذف می‌شود.", False),
            )
        else:
            message = _rich_text(
                ("مرحله‌ی ", False),
                (w.fmt(step_no), True),
                (" ", False),
                (f"«{station}»", True),
                (" و ", False),
                (f"{w.fmt(removed - 1)} مرحله‌ی زیرمجموعه‌اش", True),
                (" (فرزندان و نوه‌ها) از پیش‌نویس حذف می‌شوند.", False),
            )

        def on_confirm(e) -> None:
            state["draft"] = w.remove_with_descendants(state["draft"], step_no)
            trace.ok("PARTS.REMOVE_STEP", f"step {step_no}: {removed} removed")
            page.pop_dialog()
            render_plan()
            page.update()

        delete_button = rounded(
            w.primary_button("حذف", w.guard(page, on_confirm), theme.FIELD_HEIGHT),
            theme.DIALOG_PRIMARY_PADDING,
        )
        delete_button.style.bgcolor = theme.COLOR_ERROR
        body = w.col(
            [
                message,
                w.info_note(
                    "برای برگرداندن، مرحله‌ها را باید دوباره اضافه کنید.",
                    background=theme.COLOR_SOFT_BG,
                    padding_v=theme.DIALOG_NOTE_PADDING_V,
                ),
            ],
            spacing=14,
            tight=True,
        )
        # The badge sits on the right, then the title (rrow: first control on the right)
        badge = ft.Container(
            content=ft.Icon(
                ft.Icons.WARNING_AMBER_ROUNDED, size=24, color=theme.COLOR_ERROR
            ),
            width=theme.DIALOG_ICON_BOX,
            height=theme.DIALOG_ICON_BOX,
            bgcolor=theme.COLOR_ERROR_BG,
            border_radius=theme.DIALOG_ICON_BOX / 2,
            alignment=ft.Alignment(0, 0),
        )
        title = w.rrow(
            [badge, w.text("حذف مرحله؟", theme.FS_SECTION_TITLE, True)], spacing=14
        )
        # Cancel has the focus, so a stray Enter never deletes
        show_card(
            title,
            body,
            [cancel_button(autofocus=True), delete_button],
            bottom_padding=theme.DIALOG_COMPACT_BOTTOM,
        )

    def on_add_root_click(e) -> None:
        open_step_dialog()

    def add_fields_rows() -> ft.Control:
        """Add mode: code and name in row 1; the drawing path and its button in row 2."""
        code_field.col = {"xs": 4}
        name_field.col = {"xs": 8}
        path_field.col = {"xs": 12}
        first = ft.ResponsiveRow(
            [name_field, code_field],
            spacing=12,
            vertical_alignment=ft.CrossAxisAlignment.START,
        )
        second = ft.ResponsiveRow(
            [path_field], vertical_alignment=ft.CrossAxisAlignment.START
        )
        return w.col([first, second], spacing=14)

    def build_add_panel() -> ft.Control:
        """The full-width panel: three fields, a note, the save button and the draft."""
        note = w.info_note(ADD_NOTE)
        form = w.panel(
            "افزودن قطعه",
            "کد، نام و فایل نقشه را وارد کنید و روند تولید را بسازید.",
            w.col([banner, add_fields_rows(), note, w.rrow([save_button])], spacing=14),
        )
        render_plan()
        return w.col([form, plan_slot], spacing=16)

    # ------------------------------------------------------------ modes

    def sync_mode() -> None:
        """Show the table or the form panel, and set the header button to match."""
        browsing = state["mode"] == MODE_BROWSE
        list_panel.visible = browsing
        panel_slot.visible = not browsing
        action_slot.content = add_button if browsing else back_button

    def reset_form() -> None:
        """Empty the form fields and the draft; the caller sets the mode afterwards."""
        state["editing_id"] = None
        state["draft"] = []
        state["current_pdf"] = None
        state["new_pdf"] = None
        code_box.value = ""
        name_box.value = ""
        path_box.value = ""
        current_box.value = ""
        w.hide_banner(banner)
        w.clear_errors([code_err, name_err, path_err])

    def open_add(e) -> None:
        reset_form()
        state["mode"] = MODE_ADD
        save_button.content.value = ADD_LABEL
        panel_slot.controls = [build_add_panel()]
        sync_mode()
        trace.ok("PARTS.MODE", "add")
        page.update()

    def start_edit(part) -> None:
        reset_form()
        state["mode"] = MODE_EDIT
        state["editing_id"] = part["part_id"]
        code_box.value = part["code"]
        name_box.value = part["name"]
        state["current_pdf"] = part["drawing_pdf_path"]
        # Only the file name is shown; the user never sees the stored path
        current_box.value = state["current_pdf"].replace("\\", "/").split("/")[-1]
        save_button.content.value = SAVE_LABEL
        panel_slot.controls = [build_edit_panel(part)]
        sync_mode()
        trace.ok("PARTS.EDIT", f"part {part['part_id']}")
        page.update()

    def close_panel() -> None:
        """Back to browse mode: empty form, panel hidden, table shown."""
        reset_form()
        state["mode"] = MODE_BROWSE
        panel_slot.controls = []
        sync_mode()

    def on_back(e) -> None:
        close_panel()
        trace.ok("PARTS.MODE", "browse (back)")
        page.update()

    async def on_browse(e) -> None:
        """Pick a PDF: add mode fills the path box, edit mode replaces the current file."""
        try:
            files = await ft.FilePicker().pick_files(
                dialog_title="انتخاب فایل نقشه",
                file_type=ft.FilePickerFileType.CUSTOM,
                allowed_extensions=["pdf"],
            )
            if not files:
                return  # the dialog was cancelled
            if not files[0].path:
                w.show_toast(
                    page, "انتخاب فایل فقط در برنامه‌ی دسکتاپ ممکن است.", "error"
                )
                return
            if state["mode"] == MODE_ADD:
                path_box.value = files[0].path
            else:
                # Keep the full path for the core and show only the name
                state["new_pdf"] = files[0].path
                current_box.value = files[0].name
            w.clear_errors([path_err])
            trace.ok("PARTS.PICK_FILE", f"picked {files[0].name}")
            page.update()
        except Exception as error:  # noqa: BLE001 - last-resort handler, like guard
            trace.err("PARTS.PICK_FILE", error)
            w.show_toast(page, w.GENERIC_ERROR, "error")
            page.update()

    browse_button.on_click = on_browse
    replace_button.on_click = on_browse

    def on_show_pdf(e) -> None:
        """Open the chosen new PDF, or else the part's saved drawing, with Windows."""
        if state["new_pdf"]:
            pdf_path = Path(state["new_pdf"])
            if not pdf_path.is_file():
                w.show_toast(page, "فایل نقشه‌ی انتخاب‌شده پیدا نشد.", "error")
                return
        else:
            try:
                pdf_path = api.get_part_drawing_path(state["editing_id"])
            except ValidationError as error:
                trace.warn("PARTS.SHOW_PDF", str(error))
                w.show_toast(page, str(error), "error")
                return
        if not hasattr(os, "startfile"):
            w.show_toast(page, "باز کردن نقشه فقط در ویندوز ممکن است.", "error")
            return
        try:
            os.startfile(pdf_path)
            trace.ok("PARTS.SHOW_PDF", f"opened {pdf_path.name}")
        except OSError as error:
            trace.err("PARTS.SHOW_PDF", error)
            w.show_toast(page, "باز کردن فایل نقشه ممکن نشد.", "error")

    show_button.on_click = w.guard(page, on_show_pdf)

    def on_submit(e) -> None:
        """Check the typing-level problems here; every other rule is in the core."""
        w.hide_banner(banner)
        w.clear_errors([code_err, name_err, path_err])
        code = (code_box.value or "").strip()
        name = (name_box.value or "").strip()
        path = (path_box.value or "").strip()
        problems = False
        if not code:
            w.show_error(code_err, "کد قطعه را وارد کنید.")
            problems = True
        if not name:
            w.show_error(name_err, "نام قطعه را وارد کنید.")
            problems = True
        if state["mode"] == MODE_ADD and not path:
            w.show_error(path_err, "فایل نقشه را وارد کنید.")
            problems = True
        if problems:
            page.update()
            return
        editing_id = state["editing_id"]
        try:
            if state["mode"] == MODE_ADD:
                api.create_part_with_plan(code, name, path, state["draft"])
                message = f"قطعه‌ی «{name}» با روند تولیدش ثبت شد."
            else:
                api.update_part(editing_id, code, name, state["new_pdf"])
                message = f"مشخصات قطعه‌ی «{name}» ذخیره شد."
        except ValidationError as error:
            # The panel stays open (and the draft is kept) so the user can fix it
            trace.warn("PARTS.SUBMIT", str(error))
            w.show_banner(banner, str(error), "error")
            page.update()
            return
        trace.ok("PARTS.SUBMIT", f"saved '{code}' (editing={editing_id})")
        close_panel()
        load()
        render_table()
        page.update()
        # The banner sits inside the hidden panel, so success is shown as a toast
        w.show_toast(page, message)

    save_button = w.primary_button(SAVE_LABEL, w.guard(page, on_submit))
    back_button = w.white_button(
        w.secondary_button("← بازگشت به قطعات", w.guard(page, on_back))
    )
    add_button = w.primary_button("＋ افزودن قطعه", w.guard(page, open_add))

    # ------------------------------------------------------------ layout

    toolbar = w.rrow(
        [
            w.text(
                "مرتب‌شده بر اساس کد قطعه",
                theme.FS_SMALL,
                color=theme.COLOR_TEXT_MUTED,
            ),
            ft.Container(expand=True),  # pushes the search_box to the far left
            search_box,
        ]
    )
    list_panel = w.panel(
        "فهرست قطعات",
        "قطعه‌هایی که برای ثبت سفارش و گزارش‌ها استفاده می‌شوند.",
        w.col([toolbar, table_slot]),
        trailing=count_chip,
    )

    load()
    render_table()
    sync_mode()  # first fill; the page is not mounted yet, so no update() here
    header = w.rrow(
        [
            ft.Container(
                content=w.page_title(
                    "تعاریف پایه",
                    "قطعات",
                    "قطعه‌ها، فایل نقشه و روند تولید آن‌ها را ببینید، قطعه‌ی تازه "
                    "اضافه کنید و مشخصاتشان را ویرایش کنید.",
                ),
                expand=True,
            ),
            action_slot,
        ],
        vertical_alignment=ft.CrossAxisAlignment.START,
    )
    return w.page_column([header, list_panel, panel_slot])
