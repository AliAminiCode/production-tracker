"""Operator page: pick a station, pick an active job, record its result.

How it works:
- `state` (a dict in the closure) remembers the selected station and job.
- `refresh()` re-reads the active jobs from the client and rebuilds the job list, the
  detail panel and the station dropdown (with its "N کار" counts). Every action that
  changes data (select, save) ends with refresh() + page.update().
- The form is rebuilt from scratch for each selected job, so saving a step simply
  clears it by selecting nothing.
- The operator never types the input quantity: it is the output of the previous step
  (the order quantity for the first step), read from the client as `expected_input_qty`,
  shown in the job summary and sent to the core as `input_qty`.
- A logged-in operator records in their own name, so the operator dropdown is only
  there for the admin.
- An operator with nothing to record sees a full-page waiting card instead: either
  no workstation is allowed yet, or none of the allowed ones has an active job.
  The second case also appears right after the last job is saved.
- The drawing button asks the client for a local PDF path and opens it with Windows
  (os.startfile). With a remote client that path will be a downloaded temp file.
"""

import os
import re

import flet as ft
from persian_datepicker import PersianDatePicker

from production_tracker.client import ValidationError
from production_tracker.ui import theme, trace
from production_tracker.ui import widgets as w

SUBMIT_LABEL = "ثبت و پایان مرحله ✓"
TIME_MESSAGE = "ساعت وارد شده معتبر نیست."
COLON_MESSAGE = "در ساعت فقط یک بار می‌توان از «:» استفاده کرد."
CHAR_MESSAGE = "این کاراکتر در این فیلد پشتیبانی نمی‌شود."
ALLOWED_TIME_CHARS = frozenset("0123456789:")

NO_OPERATOR_NOTE = (
    "هنوز اپراتوری ثبت نشده است. برای ثبت این کار، اول از صفحه‌ی «اپراتورها» "
    "اپراتور بسازید."
)


def _readonly_box(content: ft.Control) -> ft.Container:
    """A field-sized soft box for a computed value, with `content` on the right."""
    return ft.Container(
        content=content,
        height=theme.FIELD_HEIGHT,
        bgcolor=theme.COLOR_SOFT_BG,
        border=ft.Border.all(1, theme.COLOR_CARD_BORDER),
        border_radius=theme.FIELD_RADIUS,
        padding=ft.Padding.symmetric(horizontal=theme.FIELD_PADDING_H, vertical=0),
        alignment=ft.Alignment(1, 0),
    )


def _normalize_time_text(raw: str | None) -> str | None:
    """Zero-pad 'H:M' ('9:5' -> '09:05'); None if the shape is wrong."""
    match = re.fullmatch(r"(\d{1,2}):(\d{1,2})", w.to_latin_digits(raw or "").strip())
    if match is None:
        return None
    return ":".join(part.zfill(2) for part in match.groups())


def _datetime_field(page: ft.Page, label: str):
    """Persian date button + HH:MM box; return (field, read, error_box).

    The picker only returns a Jalali date, so the time is typed in a separate box.
    `read()` combines both into the Gregorian 'YYYY-MM-DD HH:MM:SS' text that the core
    expects, or returns (None, Persian message) when the date or the time is missing.
    """
    picked = {"date": None}  # Gregorian datetime.date chosen in the picker
    picker = PersianDatePicker()
    time_box = w.text_input(
        "",
        ltr=True,
        hint="HH:MM",
        expand=True,
        prefix_icon=ft.Icon(
            ft.Icons.SCHEDULE, size=theme.ICON_SIZE, color=theme.COLOR_TEXT_MUTED
        ),
    )
    last_valid = {"text": ""}

    def on_time_change(e) -> None:
        """Accept only 0-9 and one ':'; otherwise go back to the last accepted text."""
        text = time_box.value or ""
        message = None
        if any(char not in ALLOWED_TIME_CHARS for char in text):
            message = CHAR_MESSAGE
        elif text.count(":") > 1:
            message = COLON_MESSAGE
        if message is not None:
            time_box.value = last_valid["text"]
            w.show_error(error, message)
            page.update()
            return
        last_valid["text"] = text

    # Wire the handler BEFORE labeled_field, which wraps on_change to clear errors
    time_box.on_change = w.guard(page, on_time_change)

    def on_result(result) -> None:
        """Called by the picker with a result dict, or None when it was cancelled."""
        if result is None:
            return
        picked["date"] = result["date"].togregorian()
        picker.set_default_date(result["date"])
        date_text.value = w.to_persian_digits(result["formatted_persian"])
        date_text.color = theme.COLOR_TEXT
        error.visible = False
        page.update()

    def open_picker(e) -> None:
        picker.show(page)

    picker.set_result_callback(on_result)
    # Looks like a field: muted hint until a date is picked, then the Jalali date
    date_text = w.text("انتخاب تاریخ", theme.FS_BODY, color=theme.COLOR_TEXT_MUTED)
    date_box = ft.Container(
        content=w.rrow(
            [
                ft.Icon(
                    ft.Icons.CALENDAR_MONTH_OUTLINED,
                    size=theme.ICON_SIZE,
                    color=theme.COLOR_TEXT_MUTED,
                ),
                date_text,
            ],
            spacing=8,
            tight=True,
        ),
        height=theme.FIELD_HEIGHT,
        bgcolor=theme.COLOR_CARD,
        border=ft.Border.all(1, theme.COLOR_FIELD_BORDER),
        border_radius=theme.FIELD_RADIUS,
        padding=ft.Padding.symmetric(horizontal=theme.FIELD_PADDING_H, vertical=0),
        ink=True,
        on_click=w.guard(page, open_picker),
    )
    # rrow puts the first control on the right: date on the right, time on the left
    field, error = w.labeled_field(
        label, w.rrow([date_box, time_box]), editable=time_box
    )

    def read() -> tuple[str | None, str | None]:
        if picked["date"] is None:
            return None, "تاریخ را انتخاب کنید."
        time_text = _normalize_time_text(time_box.value)
        if time_text is None:
            return None, TIME_MESSAGE
        # parse_time still checks the ranges (for example 25:00 or 10:75 is rejected)
        value = w.parse_time(f"{picked['date'].isoformat()} {time_text}")
        if value is None:
            return None, TIME_MESSAGE
        time_box.value = time_text  # show the padded form, e.g. 10:5 becomes 10:05
        return value, None

    return field, read, error


def _check_output_qty(raw: str | None, input_qty: int) -> tuple[int | None, str | None]:
    """Check the typed output quantity; return (value, None) or (None, Persian warning)."""
    try:
        value = int(w.to_latin_digits(raw or "").strip())
    except ValueError:
        return None, "تعداد خروجی باید یک عدد صحیح باشد."
    if value < 0:
        return None, "تعداد خروجی نباید منفی باشد."
    if value < 1:
        return None, "تعداد خروجی باید حداقل ۱ باشد."
    if value > input_qty:
        return None, (
            f"تعداد خروجی ({w.to_persian_digits(value)}) نباید از تعداد ورودی "
            f"({w.to_persian_digits(input_qty)}) بیشتر باشد."
        )
    return value, None


def _completion_message(api, job) -> str:
    """Build the success text; name unlocked steps if the trace is readable."""
    base = (
        f"مرحله‌ی {w.to_persian_digits(job['step_no'])} از سفارش "
        f"{w.to_persian_digits(job['order_id'])} ثبت شد."
    )
    try:
        rows = api.get_order_trace(job["order_id"])
    except ValidationError:
        # The trace is admin only; the step is already saved, so confirm just that
        return base
    if all(row["status"] == "done" for row in rows):
        return f"{base} همه‌ی مرحله‌ها تمام شد و سفارش در گزارش‌ها آمد."
    # Steps now active whose parent is the step just finished were unlocked by it
    unlocked = [
        row
        for row in rows
        if row["status"] == "active" and row["previous_step_no"] == job["step_no"]
    ]
    if not unlocked:
        return base
    names = "، ".join(
        f"مرحله‌ی {w.to_persian_digits(row['step_no'])} («{row['workstation_name']}»)"
        for row in unlocked
    )
    return f"{base} فعال شد: {names}."


def _job_card(job, station_name: str, selected: bool, on_click) -> ft.Container:
    """Clickable card for one active job; the selected one is highlighted."""
    top = w.rrow(
        [
            w.text(
                f"سفارش {w.to_persian_digits(job['order_id'])}",
                theme.FS_BODY,
                True,
                theme.COLOR_PRIMARY_DARK,
            ),
            w.chip(f"مرحله {w.to_persian_digits(job['step_no'])}"),
            w.status_badge("active"),
        ]
    )
    # The English part code is isolated so it cannot reorder the Persian text
    code_and_work = w.rtl_line(w.ltr(job["code"]), f" · {job['description']}")
    footer = w.rrow(
        [
            w.text("تعداد ورودی", theme.FS_SMALL, color=theme.COLOR_TEXT_MUTED),
            w.text(
                f"{w.to_persian_digits(job['expected_input_qty'])} عدد",
                theme.FS_SMALL,
                True,
            ),
            ft.Container(expand=True),  # pushes the station name to the far left
            w.text(station_name, theme.FS_SMALL, color=theme.COLOR_TEXT_MUTED),
        ],
        spacing=4,
    )
    return ft.Container(
        content=w.col(
            [
                top,
                w.text(job["part_name"], theme.FS_PANEL_TITLE, True),
                w.text(code_and_work, theme.FS_LABEL, color=theme.COLOR_TEXT_MUTED),
                footer,
            ],
            spacing=6,
        ),
        bgcolor=theme.COLOR_SELECTED_BG if selected else theme.COLOR_CARD,
        border=ft.Border.all(
            2 if selected else 1,
            theme.COLOR_PRIMARY if selected else theme.COLOR_CARD_BORDER,
        ),
        border_radius=theme.CARD_RADIUS,
        padding=14,
        on_click=on_click,
    )


def _waiting_view(
    page: ft.Page,
    icon: str,
    title: str,
    lines: tuple[str, ...],
    button_label: str,
    on_click,
    subtitle: str | None = None,
) -> ft.Control:
    """Full-height card shown when there is nothing to record yet."""
    circle = ft.Container(
        content=ft.Icon(
            icon,
            size=theme.EMPTY_ICON_SIZE,
            color=theme.COLOR_PRIMARY,
        ),
        width=theme.EMPTY_CIRCLE_SIZE,
        height=theme.EMPTY_CIRCLE_SIZE,
        bgcolor=theme.COLOR_SELECTED_BG,
        border_radius=theme.EMPTY_CIRCLE_SIZE / 2,
        alignment=ft.Alignment(0, 0),
    )
    texts = [
        w.text(line, color=theme.COLOR_TEXT_MUTED, align=ft.TextAlign.CENTER)
        for line in lines
    ]
    message = ft.Column(
        [
            circle,
            w.text(title, theme.FS_SECTION_TITLE, True, align=ft.TextAlign.CENTER),
            ft.Column(
                texts,
                spacing=6,
                tight=True,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            w.primary_button(button_label, w.guard(page, on_click)),
        ],
        spacing=18,
        alignment=ft.MainAxisAlignment.CENTER,
        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
    )
    card = ft.Container(
        content=message,
        expand=True,
        bgcolor=theme.COLOR_CARD,
        border=ft.Border.all(1, theme.COLOR_CARD_BORDER),
        border_radius=theme.CARD_RADIUS,
        alignment=ft.Alignment(0, 0),
    )
    heading = [w.text("ثبت عملیات تولید", theme.FS_PAGE_TITLE, True)]
    if subtitle is not None:
        heading.append(w.text(subtitle, theme.FS_LABEL, color=theme.COLOR_TEXT_MUTED))
    return w.col(
        [w.col(heading, spacing=2), card],
        spacing=16,
        expand=True,
    )


def build_operator_page(
    page: ft.Page, api, user: dict, on_add_station=None
) -> ft.Control:
    """Build the operator page for `user`; `api` is a production_tracker.client object.

    on_add_station() opens the form for a new workstation (used by the admin only).
    """
    is_operator = user["role"] == "operator"
    operators = [] if is_operator else api.list_operators()
    workstations = api.list_workstations()
    names = {ws["workstation_id"]: ws["name"] for ws in workstations}
    subtitle = "کار فعال ایستگاه را انتخاب و نتیجه‌ی همان مرحله را ثبت کنید."
    page_head = w.page_title("محیط اپراتور", "ثبت عملیات تولید", subtitle)
    # Holds the page, so it can be swapped for a waiting card and back
    view = ft.Container(expand=True)

    def station_has_operator(station_id: int) -> bool:
        """True if any operator is allowed to work at this station."""
        return any(
            row["workstation_id"] == station_id
            for op in operators
            for row in api.list_operator_workstations(op["user_id"])
        )

    def has_work(stations) -> bool:
        return any(api.list_active_steps(ws["workstation_id"]) for ws in stations)

    def rebuild() -> None:
        view.content = build_operator_page(page, api, user, on_add_station)
        page.update()

    if not workstations and is_operator:

        def on_recheck(e) -> None:
            if api.list_workstations():
                rebuild()
            else:
                w.show_toast(page, "هنوز ایستگاهی تعیین نشده است.", "info")

        view.content = _waiting_view(
            page,
            ft.Icons.FACTORY_OUTLINED,
            "هنوز ایستگاهی برای شما تعیین نشده",
            (
                "از مدیر بخواهید ایستگاه کاری شما را مشخص کند.",
                "بعد از آن، «بررسی دوباره» را بزنید.",
            ),
            "بررسی دوباره",
            on_recheck,
        )
        return view

    def on_reload(e) -> None:
        # Read again: the admin may have changed the allowed stations meanwhile
        stations = api.list_workstations()
        if stations and not has_work(stations):
            w.show_toast(page, "هنوز کار تازه‌ای نرسیده است.", "info")
        else:
            rebuild()

    def show_no_work() -> None:
        view.content = _waiting_view(
            page,
            ft.Icons.CHECK_CIRCLE_OUTLINE,
            "فعلاً کاری منتظر شما نیست",
            (
                "وقتی کار تازه‌ای به ایستگاه‌های شما برسد، اینجا نمایش داده می‌شود.",
                "برای دیدن آن، فهرست را تازه کنید.",
            ),
            "تازه کردن فهرست",
            on_reload,
        )

    if is_operator and not has_work(workstations):
        show_no_work()
        return view
    if not workstations:
        view.content = _waiting_view(
            page,
            ft.Icons.FACTORY_OUTLINED,
            "هنوز ایستگاهی تعریف نشده است",
            (
                "برای ثبت عملیات، اول باید یک ایستگاه کاری اضافه کنید.",
                "بعد از آن، کارهای هر ایستگاه در همین صفحه دیده می‌شود.",
            ),
            "＋ افزودن ایستگاه",
            lambda e: on_add_station(),
            subtitle,
        )
        return view

    # Start on the first station that has work, otherwise on the first station
    first_with_work = next(
        (
            ws["workstation_id"]
            for ws in workstations
            if api.list_active_steps(ws["workstation_id"])
        ),
        workstations[0]["workstation_id"],
    )
    state = {"station_id": first_with_work, "job_id": None}

    # ------------------------------------------------------------ detail form

    def build_form(job) -> ft.Control:
        """The result form for one job; all handlers close over its fields."""
        input_qty = job["expected_input_qty"]
        input_text = w.to_persian_digits(input_qty)
        output_box = w.text_input(input_text)
        scrap_text = w.text("—", theme.FS_BODY, True)

        def refresh_scrap(e=None) -> None:
            """Live scrap readout: input quantity minus output, while output is valid."""
            qty_out = w.parse_count(output_box.value)
            valid = qty_out is not None and qty_out <= input_qty
            scrap_text.value = (
                f"{w.to_persian_digits(input_qty - qty_out)} عدد" if valid else "—"
            )
            if e is not None:
                scrap_text.update()

        # Wire the handler BEFORE labeled_field, which wraps on_change to clear errors
        output_box.on_change = w.guard(page, refresh_scrap)
        output_field, output_err = w.labeled_field("تعداد خروجی", output_box)
        start_field, read_start, start_err = _datetime_field(page, "زمان شروع")
        end_field, read_end, end_err = _datetime_field(page, "زمان پایان")
        operator_box = w.dropdown(
            "انتخاب اپراتور",
            [
                (str(op["user_id"]), f"{op['first_name']} {op['last_name']}")
                for op in operators
            ],
        )
        operator_field, operator_err = w.labeled_field("اپراتور", operator_box)
        errors = [output_err, start_err, end_err]
        if not is_operator:
            errors.append(operator_err)

        scrap_field = w.col(
            [
                w.text("ضایعات (ورودی - خروجی)", theme.FS_LABEL, True),
                _readonly_box(scrap_text),
            ],
            spacing=4,
        )

        def on_drawing(e) -> None:
            """Ask the client for the PDF path, then open it with Windows."""
            try:
                path = api.get_drawing_path(job["order_step_id"])
                if hasattr(os, "startfile"):
                    os.startfile(path)
                    trace.ok("OPERATOR.DRAWING", f"opened {path.name}")
                else:
                    w.show_toast(page, "باز کردن نقشه فقط در ویندوز ممکن است.", "error")
            except ValidationError as error:
                trace.warn("OPERATOR.DRAWING", str(error))
                w.show_toast(page, str(error), "error")
            except OSError as error:
                trace.err("OPERATOR.DRAWING", error)
                w.show_toast(page, "باز کردن فایل نقشه ممکن نشد.", "error")

        def on_submit(e) -> None:
            """Check the typing-level problems here; business rules go to the core."""
            w.clear_errors(errors)
            # Input quantity is not typed: it is the previous step's output shown above
            qty_in = input_qty
            qty_out, output_message = _check_output_qty(output_box.value, qty_in)
            started_at, start_message = read_start()
            finished_at, end_message = read_end()
            problems = False
            if output_message is not None:
                w.show_error(output_err, output_message)
                problems = True
            if start_message is not None:
                w.show_error(start_err, start_message)
                problems = True
            if end_message is not None:
                w.show_error(end_err, end_message)
                problems = True
            if problems:
                trace.warn(
                    "OPERATOR.SUBMIT",
                    f"input check failed for order_step {job['order_step_id']}",
                )
                w.show_toast(page, "لطفاً خطاهای مشخص‌شده را برطرف کنید.", "error")
                page.update()
                return

            if is_operator:
                operator_id = user["user_id"]
            else:
                operator_id = int(operator_box.value) if operator_box.value else None
            # Disable the button while saving so a double click cannot save twice
            submit_button.disabled = True
            submit_button.content.value = "در حال ثبت…"
            page.update()
            saved = False
            try:
                api.complete_step(
                    job["order_step_id"],
                    qty_in,
                    qty_out,
                    started_at,
                    finished_at,
                    operator_id,
                )
                saved = True
                trace.ok(
                    "OPERATOR.SUBMIT",
                    f"order_step {job['order_step_id']} completed "
                    f"(in={qty_in}, out={qty_out}, operator={operator_id})",
                )
            except ValidationError as error:
                trace.warn("OPERATOR.SUBMIT", str(error))
                w.show_toast(page, str(error), "error")
            finally:
                submit_button.disabled = False
                submit_button.content.value = SUBMIT_LABEL
            if saved:
                message = _completion_message(api, job)
                state["job_id"] = None
                if is_operator and not has_work(workstations):
                    show_no_work()
                else:
                    refresh()
                w.show_toast(page, message)
            page.update()

        submit_button = w.primary_button(
            SUBMIT_LABEL, w.guard(page, on_submit), theme.BUTTON_LARGE_HEIGHT
        )
        refresh_scrap()

        # Only the admin picks an operator. Without any operator nothing can be saved.
        # Without one for this station it still can: the admin may record a job in the
        # name of an operator whose stations have changed since.
        warning = None
        if not is_operator and not operators:
            warning = NO_OPERATOR_NOTE
            operator_field.visible = False
            submit_button.disabled = True
        elif not is_operator and not station_has_operator(state["station_id"]):
            warning = (
                f"برای ایستگاه «{names[state['station_id']]}» هنوز اپراتوری تعیین "
                "نشده است. از صفحه‌ی «اپراتورها» اپراتور بسازید یا این ایستگاه را "
                "برای یک اپراتور مجاز کنید."
            )

        # Job summary in two halves: texts on the right, drawing button on the left
        info_column = w.col(
            [
                w.text(job["part_name"], theme.FS_JOB_TITLE, True),
                w.text(
                    # The English part code is isolated so it cannot reorder the line
                    w.rtl_line(
                        f"سفارش {w.to_persian_digits(job['order_id'])} · کد ",
                        w.ltr(job["code"]),
                        f" · تعداد ورودی {input_text} عدد",
                    ),
                    theme.FS_LABEL,
                    color=theme.COLOR_TEXT_MUTED,
                ),
                w.text(
                    f"مرحله‌ی {w.to_persian_digits(job['step_no'])} · "
                    f"{names[state['station_id']]} — {job['description']}",
                    theme.FS_LABEL,
                ),
            ],
            spacing=6,
            expand=1,
        )
        # A plain Row (not rrow): alignment START puts the button at the left edge
        drawing_button = w.white_button(
            w.secondary_button(
                "نمایش نقشه‌ی فنی (PDF)",
                w.guard(page, on_drawing),
                icon=ft.Icons.INSERT_DRIVE_FILE_OUTLINED,
            )
        )
        # Wider than the default so the icon and the label are not cramped
        drawing_button.style.padding = ft.Padding.symmetric(
            horizontal=theme.DRAWING_BUTTON_PADDING, vertical=0
        )
        drawing_column = ft.Row(
            [drawing_button],
            alignment=ft.MainAxisAlignment.START,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            expand=1,
        )
        # rrow shows the first control on the right, so the texts come first
        summary = w.rrow(
            [info_column, drawing_column],
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )
        for field in (
            operator_field,
            output_field,
            start_field,
            end_field,
            scrap_field,
        ):
            field.expand = 1
        # The admin picks the operator next to the output, so the scrap gets its own
        # row; an operator has no dropdown and the scrap sits next to the output
        if is_operator:
            quantity_rows = [[output_field, scrap_field]]
            last_rows = []
        else:
            quantity_rows = [[operator_field, output_field]]
            last_rows = [[scrap_field]]

        def field_row(fields: list[ft.Control]) -> ft.Control:
            return w.rrow(fields, vertical_alignment=ft.CrossAxisAlignment.START)

        return w.col(
            [
                ft.Container(
                    content=summary,
                    bgcolor=theme.COLOR_SOFT_BG,
                    border=ft.Border.all(1, theme.COLOR_CARD_BORDER),
                    border_radius=theme.CARD_RADIUS,
                    padding=14,
                ),
                *([w.info_note(warning)] if warning else []),
                *[field_row(fields) for fields in quantity_rows],
                field_row([start_field, end_field]),
                *[field_row(fields) for fields in last_rows],
                ft.Divider(height=1, color=theme.COLOR_ROW_LINE),
                w.rrow(
                    [
                        submit_button,
                        w.text(
                            "با پایان مرحله، مرحله‌های وابسته فعال می‌شوند.",
                            theme.FS_SMALL,
                            color=theme.COLOR_TEXT_MUTED,
                        ),
                    ],
                    spacing=12,
                ),
            ],
            spacing=14,
        )

    # ------------------------------------------------------------ list and refresh

    station_box = w.dropdown(
        "انتخاب ایستگاه",
        [],
        width=theme.STATION_BOX_WIDTH,
        bold=True,
        rtl=True,
        border_color=theme.COLOR_TEXT,
        text_size=theme.FS_LABEL,
        content_padding=ft.Padding.symmetric(
            horizontal=theme.FIELD_PADDING_H, vertical=theme.STATION_BOX_PAD_V
        ),
    )
    # Blue pill at the left end of the station bar; refresh() fills its text
    active_count_chip = ft.Container(
        content=w.text("", theme.FS_SMALL, True, theme.COLOR_ACTIVE),
        bgcolor=theme.COLOR_ACTIVE_BG,
        border_radius=theme.CHIP_RADIUS,
        padding=ft.Padding(left=12, top=4, right=12, bottom=4),
    )
    jobs_slot = ft.Container()
    detail_slot = ft.Container(expand=True)

    def select_job(job_id: int) -> None:
        state["job_id"] = job_id
        trace.ok("OPERATOR.SELECT_JOB", f"order_step {job_id}")
        refresh()
        page.update()

    def on_station(e) -> None:
        state["station_id"] = int(station_box.value)
        state["job_id"] = None
        trace.ok("OPERATOR.SELECT_STATION", f"station {state['station_id']}")
        refresh()
        page.update()

    def count_of(ws) -> int:
        return len(api.list_active_steps(ws["workstation_id"]))

    def refresh() -> None:
        """Reload jobs and counts from the client and rebuild the changing parts."""
        station_id = state["station_id"]
        station_box.options = w.dropdown_options(
            [
                (
                    str(ws["workstation_id"]),
                    f"{ws['name']} — {w.to_persian_digits(count_of(ws))} کار",
                )
                for ws in workstations
            ]
        )
        station_box.value = str(station_id)

        jobs = api.list_active_steps(station_id)
        selected = next(
            (j for j in jobs if j["order_step_id"] == state["job_id"]), None
        )
        state["job_id"] = selected["order_step_id"] if selected else None

        if jobs:
            cards = [
                _job_card(
                    job,
                    names[station_id],
                    job is selected,
                    w.guard(page, lambda e, j=job["order_step_id"]: select_job(j)),
                )
                for job in jobs
            ]
            jobs_body = w.col(cards, spacing=10)
        else:
            jobs_body = w.empty_state(
                "کار فعالی در این ایستگاه نیست",
                f"در حال حاضر مرحله‌ی فعالی برای «{names[station_id]}» وجود ندارد.",
            )
        trace.ok("OPERATOR.REFRESH", f"station {station_id}: {len(jobs)} active job(s)")
        active_count_chip.content.value = f"{w.to_persian_digits(len(jobs))} کار فعال"
        jobs_slot.content = w.panel(
            "کارهای آماده‌ی انجام",
            "فقط مرحله‌های فعال این ایستگاه نمایش داده می‌شود.",
            jobs_body,
        )

        if selected:
            detail_body = build_form(selected)
        else:
            detail_body = w.empty_state(
                "یک کار را انتخاب کنید",
                "پس از انتخاب کار فعال، جزئیات و فرم ثبت در این بخش نمایش داده می‌شود.",
            )
        detail_slot.content = w.panel(
            "جزئیات و ثبت کار", "اطلاعات مرحله‌ی انتخاب‌شده را وارد کنید.", detail_body
        )

    station_box.on_select = w.guard(page, on_station)
    refresh()  # first fill; the page is not mounted yet, so no update() here

    # Station bar, built from small parts (Left to right on screen = list order here):
    #   [count pill] ............ [station texts] [icon]
    icon_box = ft.Container(
        content=ft.Icon(ft.Icons.SETTINGS_OUTLINED, size=20, color=theme.COLOR_PRIMARY),
        width=40,
        height=40,
        bgcolor=theme.COLOR_SELECTED_BG,
        border_radius=theme.FIELD_RADIUS,
        alignment=ft.Alignment(0, 0),
    )
    station_texts = ft.Column(
        [
            w.text("ایستگاه کاری", theme.FS_SMALL, color=theme.COLOR_TEXT_MUTED),
            station_box,
        ],
        spacing=theme.STATION_LABEL_GAP,
        tight=True,
        horizontal_alignment=ft.CrossAxisAlignment.END,
    )
    station_group = ft.Row(
        [station_texts, icon_box],
        spacing=12,
        tight=True,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
    )
    # SPACE_BETWEEN puts the pill at the far left and the group at the far right
    station_bar = ft.Container(
        content=ft.Row(
            [active_count_chip, station_group],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        bgcolor=theme.COLOR_CARD,
        border=ft.Border.all(1, theme.COLOR_CARD_BORDER),
        border_radius=theme.CARD_RADIUS,
        padding=ft.Padding(left=16, top=20, right=16, bottom=20),
    )
    # Right column: the job list. Left column: the form of the selected job.
    columns = w.rrow(
        [
            w.col([jobs_slot], spacing=12, expand=2),
            ft.Container(content=detail_slot, expand=3),
        ],
        spacing=16,
        vertical_alignment=ft.CrossAxisAlignment.START,
    )
    view.content = w.page_column(
        [
            page_head,
            station_bar,
            columns,
        ]
    )
    return view
