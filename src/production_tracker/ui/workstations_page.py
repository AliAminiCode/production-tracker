"""Workstations page: a searchable list and a form to add or rename a station.

How it works:
- `state` (a dict in the closure) holds the loaded stations, the search text, the
  current mode and the id being edited. The mode is one of:
    browse: only the table, at full width (the default)
    add:    the form panel is open on the left and creates a station
    edit:   the form panel is open and renames the chosen station
- `sync_mode()` is the single place that shows or hides the form panel and sets
  its texts and width, so the three modes cannot drift apart. `w.panel` cannot
  change its title after it is built, so the panel is rebuilt for each mode.
- Only the table body is rebuilt on search and after saving; the search box and the
  name box are built once, so typing never loses focus.
- The form checks only that the name is typed. Duplicate or unknown names come back
  from the client as a ValidationError and are shown in the banner.
- The OPC step count is display only: it is counted from the lists that the client
  already returns (parts and their plan steps).
"""

import flet as ft

from production_tracker.client import ValidationError
from production_tracker.ui import theme, trace
from production_tracker.ui import widgets as w

MODE_BROWSE = "browse"
MODE_ADD = "add"
MODE_EDIT = "edit"

ADD_LABEL = "افزودن ایستگاه"
SAVE_EDIT_LABEL = "ذخیره‌ی تغییرات"

# (panel title, panel subtitle, note under the field) for each open mode
FORM_TEXTS = {
    MODE_ADD: (
        "افزودن ایستگاه",
        "نام ایستگاه را دقیق و یکتا وارد کنید.",
        "نام ایستگاه بعداً قابل ویرایش است؛ حذف ممکن نیست.",
    ),
    MODE_EDIT: (
        "ویرایش ایستگاه",
        "نام ایستگاه را به‌روزرسانی کنید.",
        (
            "تغییر نام در روندها، گزارش‌ها و سفارش‌های قبلی هم دیده می‌شود. "
            "حذف ایستگاه ممکن نیست."
        ),
    ),
}

# Width ratio (list : form) while the form panel is open. Flet shares the row
LIST_FORM_RATIO = {MODE_ADD: (4, 2), MODE_EDIT: (4, 2)}


def build_workstations_page(page: ft.Page, api, open_add: bool = False) -> ft.Control:
    """Build the workstations page; `api` is a production_tracker.client object.

    open_add=True starts with the form for a new station already open.
    """
    state = {
        "mode": MODE_ADD if open_add else MODE_BROWSE,
        "editing_id": None,
        "query": "",
        "stations": [],
        "step_counts": {},
    }

    def load() -> None:
        """Read stations and count the plan steps that use each one."""
        state["stations"] = api.list_workstations()
        counts: dict[int, int] = {}
        for part in api.list_parts():
            for step in api.list_opc_steps(part["part_id"]):
                station_id = step["workstation_id"]
                counts[station_id] = counts.get(station_id, 0) + 1
        state["step_counts"] = counts

    # ------------------------------------------------------------ controls

    name_box = w.text_input(hint="مثلاً تراش CNC")
    name_field, name_err = w.labeled_field("نام ایستگاه *", name_box)
    banner = w.banner_slot()
    mode_chip = w.neutral_chip("")
    count_chip = w.solid_chip("")
    table_slot = ft.Container()
    search_box = w.text_input(hint="جستجوی ایستگاه", width=theme.SEARCH_BOX_WIDTH)
    # Holds the form panel; a Column stretches the panel to the slot's full width
    form_slot = w.col([], visible=False)

    # ------------------------------------------------------------ list

    def render_table() -> None:
        """Rebuild the table body for the current search text."""
        stations = state["stations"]
        count_chip.content.value = f"{w.fmt(len(stations))} ایستگاه"
        visible = [s for s in stations if w.matches_search(state["query"], s["name"])]
        if not stations:
            table_slot.content = w.empty_state(
                "هنوز ایستگاهی ثبت نشده است",
                "با دکمه‌ی «افزودن ایستگاه» اولین ایستگاه را اضافه کنید.",
            )
            return
        if not visible:
            table_slot.content = w.empty_state(
                "ایستگاهی پیدا نشد", "عبارت دیگری را جستجو کنید."
            )
            return
        rows = [
            [
                s["name"],
                w.fmt(state["step_counts"].get(s["workstation_id"], 0)),
                w.edit_button(w.guard(page, lambda e, s=s: start_edit(s))),
            ]
            for s in visible
        ]
        table_slot.content = w.data_table(
            ["نام ایستگاه", "استفاده در روندها", ""],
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

    def build_form_panel(mode: str) -> ft.Control:
        """Build the form panel with the title, subtitle and note of this mode."""
        title, subtitle, note_text = FORM_TEXTS[mode]
        note = w.info_note(note_text, padding_v=14)
        body = w.col(
            [
                banner,
                name_field,
                note,
                w.rrow([save_button, cancel_button], spacing=11),
            ],
            spacing=17,
        )
        return w.panel(title, subtitle, body, trailing=mode_chip, roomy=True)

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
        name_box.value = ""
        w.hide_banner(banner)
        w.clear_errors([name_err])

    def open_add(e) -> None:
        reset_form()
        state["mode"] = MODE_ADD
        sync_mode()
        trace.ok("WORKSTATIONS.MODE", "add")
        page.update()

    def start_edit(station) -> None:
        reset_form()
        state["mode"] = MODE_EDIT
        state["editing_id"] = station["workstation_id"]
        name_box.value = station["name"]
        sync_mode()
        trace.ok("WORKSTATIONS.EDIT", f"station {station['workstation_id']}")
        page.update()

    def close_panel() -> None:
        """Back to browse mode: empty form, panel hidden, table at full width."""
        reset_form()
        state["mode"] = MODE_BROWSE
        sync_mode()

    def on_cancel(e) -> None:
        close_panel()
        trace.ok("WORKSTATIONS.MODE", "browse (cancelled)")
        page.update()

    def on_submit(e) -> None:
        """Check the typing-level problem here; every other rule is in the core."""
        w.hide_banner(banner)
        w.clear_errors([name_err])
        name = (name_box.value or "").strip()
        if not name:
            w.show_error(name_err, "نام ایستگاه را وارد کنید.")
            page.update()
            return
        editing_id = state["editing_id"]
        try:
            if editing_id is None:
                api.create_workstation(name)
                message = f"ایستگاه «{name}» ثبت شد."
            else:
                api.update_workstation(editing_id, name)
                message = f"نام ایستگاه به «{name}» تغییر کرد."
        except ValidationError as error:
            # The panel stays open so the user can fix the name
            trace.warn("WORKSTATIONS.SUBMIT", str(error))
            w.show_banner(banner, str(error), "error")
            page.update()
            return
        trace.ok("WORKSTATIONS.SUBMIT", f"saved '{name}' (editing={editing_id})")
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
                "مرتب‌شده بر اساس نام ایستگاه",
                theme.FS_SMALL,
                color=theme.COLOR_TEXT_MUTED,
            ),
            ft.Container(expand=True),  # pushes the search_box to the far left,
            search_box,
        ]
    )
    # In browse mode the form slot is hidden, so this panel fills the whole row
    list_panel = w.panel(
        "فهرست ایستگاه‌ها",
        "ایستگاه‌های موجود برای ساخت روند تولید و فرم اپراتور.",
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
                    "ایستگاه‌ها",
                    "ایستگاه‌هایی را که در فرم اپراتور و روندهای تولید "
                    "استفاده می‌شوند مدیریت کنید.",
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
