"""Parts page: a searchable list of parts and a full-width form to edit one.

How it works:
- `state` (a dict in the closure) holds the loaded parts, their plan steps, the
  search text, the current mode and the id being edited. The mode is one of:
    browse: only the table, at full width (the default)
    edit:   the table is hidden; a full-width panel shows the part's three fields
            and its process plan as a read-only tree
- `sync_mode()` is the single place that shows the table or the edit panel and
  puts the "back to parts" button in the header, so the modes cannot drift apart.
- The plan cannot be edited after it is saved, so the tree is display only. It is
  built from the plan steps with the helpers in widgets (plan_to_draft and
  draft_rows_for_tree) and drawn without status badges, because a plan has no order.
- The form checks only that the three fields are typed. Every other rule (duplicate
  code or drawing file, unsafe path, unknown id) comes back from services as a
  ValidationError and is shown in the banner.
- The step count in the table is display only: it is counted from the plan lists
  that services already return.
"""

import flet as ft

from production_tracker.ui import theme, trace
from production_tracker.ui import widgets as w
from production_tracker.ui.tree_view import build_tree_view

MODE_BROWSE = "browse"
MODE_EDIT = "edit"

SAVE_LABEL = "ذخیره‌ی تغییرات"

# Column span of each field in a 12-column grid. On a window at least as wide as the
# "xl" breakpoint (1200 px) each of the three fields takes a third of the row, below
# it each field takes all 12 and the fields stack.
FIELD_COL = {"xs": 12, "xl": 4}

EDIT_NOTE = (
    "تغییر کد یا نام قطعه در گزارش‌ها و سفارش‌های قبلی هم دیده می‌شود. "
    "روند تولید پس از ثبت قابل ویرایش نیست و حذف قطعه ممکن نیست."
)


def build_parts_page(page: ft.Page, services, conn) -> ft.Control:
    """Build the parts page; `services` is the production_tracker.services module."""
    state = {
        "mode": MODE_BROWSE,
        "editing_id": None,
        "query": "",
        "parts": [],
        "plans": {},
        "station_names": {},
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
    path_box = w.text_input(ltr=True, hint="مثلاً roller.pdf")
    code_field, code_err = w.labeled_field("کد قطعه *", code_box)
    name_field, name_err = w.labeled_field("نام قطعه *", name_box)
    path_field, path_err = w.labeled_field(
        "فایل نقشه (نسبت به پوشه‌ی نقشه‌ها) *", path_box
    )
    for field in (code_field, name_field, path_field):
        field.col = FIELD_COL
    banner = w.banner_slot()
    count_chip = w.neutral_chip("")
    table_slot = ft.Container()
    search_box = w.text_input(hint="جستجوی کد یا نام قطعه", width=320)
    # Holds the edit panel; a Column stretches the panel to the slot's full width
    edit_slot = w.col([], visible=False)
    # Empty in browse mode; holds the "back to parts" button while editing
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
                "قطعه‌ها پس از ثبت در این فهرست نمایش داده می‌شوند.",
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
        # ResponsiveRow places the first child on the left, so the order is reversed
        # to keep the code on the right (the page reads right to left)
        fields = ft.ResponsiveRow(
            [path_field, name_field, code_field],
            spacing=12,
            run_spacing=14,
            vertical_alignment=ft.CrossAxisAlignment.START,
        )
        form = w.panel(
            "ویرایش قطعه",
            "کد، نام و فایل نقشه‌ی قطعه را به‌روزرسانی کنید.",
            w.col([banner, fields, note, w.rrow([save_button])], spacing=14),
            trailing=w.neutral_chip("در حال ویرایش"),
        )
        return w.col([form, build_plan_panel(part)], spacing=16)

    def sync_mode() -> None:
        """Show the table or the edit panel, and set the header button to match."""
        editing = state["mode"] == MODE_EDIT
        list_panel.visible = not editing
        edit_slot.visible = editing
        action_slot.content = back_button if editing else None

    def reset_form() -> None:
        """Empty the form fields; the caller sets the mode afterwards."""
        state["editing_id"] = None
        code_box.value = ""
        name_box.value = ""
        path_box.value = ""
        w.hide_banner(banner)
        w.clear_errors([code_err, name_err, path_err])

    def start_edit(part) -> None:
        reset_form()
        state["mode"] = MODE_EDIT
        state["editing_id"] = part["part_id"]
        code_box.value = part["code"]
        name_box.value = part["name"]
        path_box.value = part["drawing_pdf_path"]
        edit_slot.controls = [build_edit_panel(part)]
        sync_mode()
        trace.ok("PARTS.EDIT", f"part {part['part_id']}")
        page.update()

    def close_panel() -> None:
        """Back to browse mode: empty form, edit panel hidden, table shown."""
        reset_form()
        state["mode"] = MODE_BROWSE
        edit_slot.controls = []
        sync_mode()

    def on_back(e) -> None:
        close_panel()
        trace.ok("PARTS.MODE", "browse (back)")
        page.update()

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
            w.show_error(path_err, "مسیر فایل نقشه را وارد کنید.")
            problems = True
        if problems:
            page.update()
            return
        editing_id = state["editing_id"]
        try:
            services.update_part(conn, editing_id, code, name, path)
        except services.ValidationError as error:
            # The panel stays open so the user can fix the fields
            trace.warn("PARTS.SUBMIT", str(error))
            w.show_banner(banner, str(error), "error")
            page.update()
            return
        trace.ok("PARTS.SUBMIT", f"saved part {editing_id} as '{code}'")
        close_panel()
        load()
        render_table()
        page.update()
        # The banner sits inside the hidden panel, so success is shown as a toast
        w.show_toast(page, f"مشخصات قطعه‌ی «{name}» ذخیره شد.")

    save_button = w.primary_button(SAVE_LABEL, w.guard(page, on_submit))
    back_button = w.secondary_button("← بازگشت به قطعات", w.guard(page, on_back))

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
                    "قطعه‌ها، فایل نقشه و روند تولید آن‌ها را ببینید و مشخصاتشان "
                    "را ویرایش کنید.",
                ),
                expand=True,
            ),
            action_slot,
        ],
        vertical_alignment=ft.CrossAxisAlignment.START,
    )
    return w.page_column([header, list_panel, edit_slot])
