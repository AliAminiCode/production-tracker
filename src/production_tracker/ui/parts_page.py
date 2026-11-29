"""Parts page: a searchable list of parts, a full-width form to add or edit one.

How it works:
- `state` (a dict in the closure) holds the loaded parts, their plan steps, the
  search text, the current mode, the id being edited and the plan draft. The mode is:
    browse: only the table, at full width (the default)
    add:    the table is hidden; a full-width panel has the three fields and an
            interactive plan tree that the user builds step by step
    edit:   the table is hidden; a full-width panel shows the part's three fields
            and its saved process plan as a read-only tree
- `sync_mode()` is the single place that shows the table or the form panel and
  puts the header button ("add part" or "back to parts"), so the modes cannot
  drift apart.
- The plan cannot be edited after it is saved, so the tree of a saved part is
  display only. In add mode the plan is a draft: a list of steps in the shape that
  services.create_part_with_plan reads. Clicking a card opens a small popup with
  three actions: add a child, edit that step's station and description, or delete
  it with all its children (after a confirmation). Each action opens its own popup.
  The draft only lives in memory until the save.
- Both trees are built with the helpers in widgets (plan_to_draft and
  draft_rows_for_tree) and drawn without status badges, because a plan has no order.
- The form checks only that the fields are typed. Every other rule (duplicate code
  or drawing file, unsafe path, a broken plan, unknown id) comes back from services
  as a ValidationError and is shown in the banner.
- The step count in the table is display only: it is counted from the plan lists
  that services already return.
"""

import flet as ft

from production_tracker import config
from production_tracker.ui import theme, trace
from production_tracker.ui import widgets as w
from production_tracker.ui.tree_view import build_tree_view

MODE_BROWSE = "browse"
MODE_ADD = "add"
MODE_EDIT = "edit"

ADD_LABEL = "ثبت قطعه"
SAVE_LABEL = "ذخیره‌ی تغییرات"

# Column span of each field in a 12-column grid. On a window at least as wide as the
# "xl" breakpoint (1200 px) each of the three fields takes a third of the row, below
# it each field takes all 12 and the fields stack.
FIELD_COL = {"xs": 12, "xl": 4}

EDIT_NOTE = (
    "تغییر کد یا نام قطعه در گزارش‌ها و سفارش‌های قبلی هم دیده می‌شود. "
    "روند تولید پس از ثبت قابل ویرایش نیست و حذف قطعه ممکن نیست."
)
ADD_NOTE = (
    "روند تولید همراه با قطعه ذخیره می‌شود و پس از ثبت قابل ویرایش نیست. "
    "فایل PDF انتخاب‌شده در پوشه‌ی نقشه‌های برنامه کپی می‌شود و اگر فایلی با "
    "همان نام آنجا باشد، ثبت انجام نمی‌شود."
)

# The drawing field means a real file in add mode, a stored relative path in edit mode
ADD_PATH_LABEL = "فایل نقشه (مسیر کامل فایل PDF) *"
EDIT_PATH_LABEL = "فایل نقشه (نسبت به پوشه‌ی نقشه‌ها) *"
ADD_PATH_HINT = "مثلاً C:\\Users\\Ali\\Desktop\\roller.pdf"
EDIT_PATH_HINT = "مثلاً roller.pdf"
BROWSE_LABEL = "انتخاب فایل…"


def _soft_border() -> dict:
    """Light, rounded field border for popup dialogs (grey, teal while focused)."""
    return {
        ft.ControlState.DEFAULT: ft.OutlineInputBorder(
            border_radius=theme.DIALOG_FIELD_RADIUS,
            side=ft.BorderSide(1, theme.COLOR_CARD_BORDER),
        ),
        ft.ControlState.FOCUSED: ft.OutlineInputBorder(
            border_radius=theme.DIALOG_FIELD_RADIUS,
            side=ft.BorderSide(2, theme.COLOR_PRIMARY),
        ),
    }


def build_parts_page(page: ft.Page, services, conn) -> ft.Control:
    """Build the parts page; `services` is the production_tracker.services module."""
    state = {
        "mode": MODE_BROWSE,
        "editing_id": None,
        "query": "",
        "parts": [],
        "plans": {},
        "station_names": {},
        "draft": [],
    }

    def load() -> None:
        """Read the parts, the plan steps of each and the station names."""
        state["parts"] = services.list_parts(conn)
        state["plans"] = {
            part["part_id"]: services.list_opc_steps(conn, part["part_id"])
            for part in state["parts"]
        }
        state["station_names"] = {
            ws["workstation_id"]: ws["name"] for ws in services.list_workstations(conn)
        }

    # ------------------------------------------------------------ controls

    code_box = w.text_input(ltr=True, hint="مثلاً P-003")
    name_box = w.text_input(hint="مثلاً دسته‌ی نورد")
    path_box = w.text_input(ltr=True, hint=ADD_PATH_HINT, expand=True)
    # The click handler is set later (on_browse), after the controls it uses exist
    browse_button = w.secondary_button(BROWSE_LABEL, None)
    code_field, code_err = w.labeled_field("کد قطعه *", code_box)
    name_field, name_err = w.labeled_field("نام قطعه *", name_box)
    # rrow puts the box on the right and the button on its left; `editable` is the box
    path_field, path_err = w.labeled_field(
        ADD_PATH_LABEL, w.rrow([path_box, browse_button]), editable=path_box
    )
    for field in (code_field, name_field, path_field):
        field.col = FIELD_COL
    banner = w.banner_slot()
    count_chip = w.neutral_chip("")
    table_slot = ft.Container()
    search_box = w.text_input(hint="جستجوی کد یا نام قطعه", width=320)
    # Holds the add or edit panel; a Column stretches it to the slot's full width
    panel_slot = w.col([], visible=False)
    # Holds the plan panel of add mode; render_plan() refills it after every change
    plan_slot = ft.Container()
    # Holds the "add part" button in browse mode, "back to parts" in the other modes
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
                ft.TextButton(
                    content=w.text("ویرایش", theme.FS_LABEL, True, theme.COLOR_PRIMARY),
                    on_click=w.guard(page, lambda e, part=part: start_edit(part)),
                ),
            ]
            for part in visible
        ]
        table_slot.content = w.data_table(
            ["کد قطعه", "نام قطعه", "تعداد مرحله", "عملیات"], rows, full_width=True
        )

    def on_search(e) -> None:
        state["query"] = search_box.value or ""
        render_table()
        page.update()

    search_box.on_change = w.guard(page, on_search)

    # ------------------------------------------------------------ fields row

    def fields_row() -> ft.Control:
        """The three fields in one row (reversed: ResponsiveRow starts on the left)."""
        for field in (code_field, name_field, path_field):
            field.col = FIELD_COL
        # ResponsiveRow places the first child on the left, so the order is reversed
        # to keep the code on the right (the page reads right to left)
        return ft.ResponsiveRow(
            [path_field, name_field, code_field],
            spacing=12,
            run_spacing=14,
            vertical_alignment=ft.CrossAxisAlignment.START,
        )

    # ------------------------------------------------------------ edit panel

    def build_plan_panel(part) -> ft.Control:
        """The read-only tree of the part's plan, or a note when it has none."""
        steps = state["plans"][part["part_id"]]
        if steps:
            rows = w.draft_rows_for_tree(w.plan_to_draft(steps), state["station_names"])
            body = build_tree_view(rows, show_status=False)
        else:
            body = w.empty_state(
                "برای این قطعه روندی ثبت نشده است",
                "قطعه‌ی بدون روند تولید قابل سفارش نیست.",
            )
        return w.panel(
            "روند تولید قطعه",
            "فقط نمایش؛ روند پس از ثبت قابل ویرایش نیست.",
            body,
            trailing=w.neutral_chip(f"{w.fmt(len(steps))} مرحله"),
        )

    def build_edit_panel(part) -> ft.Control:
        """The full-width panel: three fields, a note, the save button and the tree."""
        note = w.note_box(EDIT_NOTE)
        note.border = ft.Border.all(1, theme.COLOR_CARD_BORDER)
        form = w.panel(
            "ویرایش قطعه",
            "کد، نام و فایل نقشه‌ی قطعه را به‌روزرسانی کنید.",
            w.col([banner, fields_row(), note, w.rrow([save_button])], spacing=14),
            trailing=w.neutral_chip("در حال ویرایش"),
        )
        return w.col([form, build_plan_panel(part)], spacing=16)

    # ------------------------------------------------------------ add panel: plan draft

    def show_card(
        title: str | ft.Control, body: ft.Control, actions: list[ft.Control]
    ) -> None:
        """Show a popup with the shared look: rounded card, big title, soft padding."""
        if isinstance(title, str):
            title = w.text(title, theme.FS_SECTION_TITLE, True)
        page.show_dialog(
            ft.AlertDialog(
                modal=True,
                bgcolor=theme.COLOR_CARD,
                shape=ft.RoundedRectangleBorder(radius=theme.DIALOG_RADIUS),
                title=title,
                title_padding=ft.Padding(left=28, top=26, right=28, bottom=8),
                content=ft.Container(content=body, width=theme.DIALOG_WIDTH),
                content_padding=ft.Padding(left=28, top=8, right=28, bottom=8),
                actions=actions,
                actions_alignment=ft.MainAxisAlignment.END,
                actions_padding=ft.Padding(left=28, top=8, right=28, bottom=24),
            )
        )

    def close_dialog(e) -> None:
        page.pop_dialog()

    def rounded(button):
        """Give a popup button the larger corner radius of the popups."""
        button.style.shape = ft.RoundedRectangleBorder(radius=theme.DIALOG_FIELD_RADIUS)
        return button

    def cancel_button() -> ft.Control:
        return ft.TextButton(
            content=w.text("انصراف", theme.FS_BODY, True),
            on_click=w.guard(page, close_dialog),
        )

    def step_by_no(step_no: int) -> dict:
        return next(s for s in state["draft"] if s["step_no"] == step_no)

    def render_plan() -> None:
        """Rebuild the plan panel of add mode from the draft."""
        draft = state["draft"]
        if draft:
            rows = w.draft_rows_for_tree(draft, state["station_names"])
            body = w.col(
                [
                    w.text(
                        "برای افزودن فرزند، ویرایش یا حذف، روی یک مرحله کلیک کنید.",
                        theme.FS_LABEL,
                        color=theme.COLOR_TEXT_MUTED,
                    ),
                    build_tree_view(rows, show_status=False, on_step_click=on_pick),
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
            trailing=w.neutral_chip(f"{w.fmt(len(draft))} مرحله"),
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
        desc_box = w.text_input(hint="مثلاً فرزکاری بدنه")
        desc_box.border = _soft_border()
        if editing is not None:
            station_box.value = str(editing["workstation_id"])
            desc_box.value = editing["description"]
        station_field, station_err = w.labeled_field(
            "ایستگاه", w.rrow([station_box]), editable=station_box
        )
        desc_field, desc_err = w.labeled_field("شرح کار", desc_box)

        def on_confirm(e) -> None:
            """Check the typing-level problems; services checks the whole plan later."""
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
                rounded(w.primary_button(confirm_label, w.guard(page, on_confirm))),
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
            message = f"مرحله‌ی {w.fmt(step_no)} («{station}») از پیش‌نویس حذف می‌شود."
        else:
            message = (
                f"مرحله‌ی {w.fmt(step_no)} («{station}») و {w.fmt(removed - 1)} "
                "مرحله‌ی زیرمجموعه‌اش (فرزندان و نوه‌ها) از پیش‌نویس حذف می‌شوند."
            )

        def on_confirm(e) -> None:
            state["draft"] = w.remove_with_descendants(state["draft"], step_no)
            trace.ok("PARTS.REMOVE_STEP", f"step {step_no}: {removed} removed")
            page.pop_dialog()
            render_plan()
            page.update()

        delete_button = rounded(w.primary_button("حذف", w.guard(page, on_confirm)))
        delete_button.style.bgcolor = theme.COLOR_ERROR
        body = w.col(
            [
                w.text(message, theme.FS_BODY),
                w.text(
                    "برای برگرداندن، مرحله‌ها را باید دوباره اضافه کنید.",
                    theme.FS_LABEL,
                    color=theme.COLOR_TEXT_MUTED,
                ),
            ],
            spacing=10,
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
        show_card(title, body, [cancel_button(), delete_button])

    def on_add_root_click(e) -> None:
        open_step_dialog()

    def add_fields_rows() -> ft.Control:
        """Add mode: code and name in the first row; the drawing path with its
        browse button in the second. Spans use "xs", so the rows keep their shape."""
        code_field.col = {"xs": 4}
        name_field.col = {"xs": 8}
        path_field.col = {"xs": 12}
        first = ft.ResponsiveRow(
            # The first child is shown on the left: name left, code right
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
        note = w.note_box(ADD_NOTE)
        note.border = ft.Border.all(1, theme.COLOR_CARD_BORDER)
        form = w.panel(
            "افزودن قطعه",
            "کد، نام و فایل نقشه را وارد کنید و روند تولید را بسازید.",
            w.col([banner, add_fields_rows(), note, w.rrow([save_button])], spacing=14),
            trailing=w.neutral_chip("افزودن"),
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
        code_box.value = ""
        name_box.value = ""
        path_box.value = ""
        w.hide_banner(banner)
        w.clear_errors([code_err, name_err, path_err])

    def open_add(e) -> None:
        reset_form()
        state["mode"] = MODE_ADD
        save_button.content.value = ADD_LABEL
        path_field.controls[0].value = ADD_PATH_LABEL
        path_box.hint_text = ADD_PATH_HINT
        browse_button.visible = True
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
        path_box.value = part["drawing_pdf_path"]
        save_button.content.value = SAVE_LABEL
        path_field.controls[0].value = EDIT_PATH_LABEL
        path_box.hint_text = EDIT_PATH_HINT
        # A picked file has a full path, but edit mode stores a relative one
        browse_button.visible = False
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
        """Open the system file dialog and put the chosen PDF's full path in the box."""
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
            path_box.value = files[0].path
            w.clear_errors([path_err])
            trace.ok("PARTS.PICK_FILE", f"picked {files[0].name}")
            page.update()
        except Exception as error:  # noqa: BLE001 - last-resort handler, like guard
            trace.err("PARTS.PICK_FILE", error)
            w.show_toast(page, w.GENERIC_ERROR, "error")
            page.update()

    browse_button.on_click = on_browse

    def on_submit(e) -> None:
        """Check the typing-level problems here; every other rule is in services."""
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
        if not path:
            w.show_error(path_err, "فایل نقشه را وارد کنید.")
            problems = True
        if problems:
            page.update()
            return
        editing_id = state["editing_id"]
        try:
            if state["mode"] == MODE_ADD:
                services.create_part_with_plan(
                    conn, config.DRAWINGS_DIR, code, name, path, state["draft"]
                )
                message = f"قطعه‌ی «{name}» با روند تولیدش ثبت شد."
            else:
                services.update_part(conn, editing_id, code, name, path)
                message = f"مشخصات قطعه‌ی «{name}» ذخیره شد."
        except services.ValidationError as error:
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
    back_button = w.secondary_button("← بازگشت به قطعات", w.guard(page, on_back))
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
    # Title on the right, the header button at the far left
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
