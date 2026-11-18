"""Operator page: pick a station, pick an active job, record its result.

How it works:
- `state` (a dict in the closure) remembers the selected station and job.
- `refresh()` re-reads the active jobs from services and rebuilds the job list, the
  detail panel and the station dropdown (with its "N کار" counts). Every action that
  changes data (select, save) ends with refresh() + page.update().
- The form is rebuilt from scratch for each selected job, so saving a step simply
  clears it by selecting nothing.
- The operator never types the input quantity: it is the output of the previous step
  (the order quantity for the first step), read from services as `expected_input_qty`,
  shown in the job summary and sent to services as `input_qty`.
"""

import os
import re

import flet as ft
import flet.canvas as cv
from persian_datepicker import PersianDatePicker

from production_tracker import config
from production_tracker.ui import theme, trace
from production_tracker.ui import widgets as w

SUBMIT_LABEL = "ثبت و پایان مرحله ✓"
TIME_MESSAGE = "ساعت وارد شده معتبر نیست."
COLON_MESSAGE = "در ساعت فقط یک بار می‌توان از «:» استفاده کرد."
CHAR_MESSAGE = "این کاراکتر در این فیلد پشتیبانی نمی‌شود."
ALLOWED_TIME_CHARS = frozenset("0123456789:")


def _dashed_box(content: ft.Control) -> ft.Container:
    """A field-sized soft box with a dashed border, holding `content` on the right.

    Flet borders can only be solid, so the dashes are drawn on a canvas under the
    content: a rounded rectangle with a dash pattern, resized to the box on layout.
    """
    paint = ft.Paint(
        color=theme.COLOR_FIELD_BORDER,
        stroke_width=1.5,
        style=ft.PaintingStyle.STROKE,
        stroke_dash_pattern=[6, 4],
    )
    outline = cv.Rect(
        x=1,
        y=1,
        width=0,
        height=theme.FIELD_HEIGHT - 2,
        border_radius=theme.FIELD_RADIUS,
        paint=paint,
    )

    def fit_outline(e) -> None:
        """Keep the dashed outline inside the canvas as the box is resized."""
        outline.width = max(e.width - 2, 0)
        outline.height = max(e.height - 2, 0)
        canvas.update()

    canvas = cv.Canvas(
        shapes=[outline], left=0, top=0, right=0, bottom=0, on_resize=fit_outline
    )
    text_layer = ft.Container(
        content=content,
        left=0,
        top=0,
        right=0,
        bottom=0,
        padding=ft.Padding(left=12, top=0, right=12, bottom=0),
        alignment=ft.Alignment(1, 0),
    )
    return ft.Container(
        content=ft.Stack([canvas, text_layer]),
        height=theme.FIELD_HEIGHT,
        bgcolor=theme.COLOR_SOFT_BG,
        border_radius=theme.FIELD_RADIUS,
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
    `read()` combines both into the Gregorian 'YYYY-MM-DD HH:MM:SS' text that services
    expect, or returns (None, Persian message) when the date or the time is missing.
    """
    picked = {"date": None}  # Gregorian datetime.date chosen in the picker
    picker = PersianDatePicker()
    time_box = w.text_input("", ltr=True, hint="HH:MM", expand=True)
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
        date_button.content.value = w.to_persian_digits(result["formatted_persian"])
        error.visible = False
        page.update()

    def open_picker(e) -> None:
        picker.show(page)

    picker.set_result_callback(on_result)
    date_button = w.secondary_button("انتخاب تاریخ", w.guard(page, open_picker))
    # rrow puts the first control on the right: date on the right, time on the left
    field, error = w.labeled_field(
        label, w.rrow([date_button, time_box]), editable=time_box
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


def _previous_step_finish(services, conn, job) -> tuple[int | None, str | None]:
    """Return (step_no, finished_at) of the job's parent step; (None, None) for the root."""
    rows = services.get_order_trace(conn, job["order_id"])
    by_step_no = {row["step_no"]: row for row in rows}
    previous_no = by_step_no[job["step_no"]]["previous_step_no"]
    if previous_no is None:
        return None, None
    return previous_no, by_step_no[previous_no]["finished_at"]


def _check_start_after_previous(
    started_at: str, previous_no: int | None, previous_finished_at: str | None
) -> str | None:
    """Return a Persian message if the start is earlier than the parent's finish."""
    if previous_finished_at is None:
        return None
    # Both texts use 'YYYY-MM-DD HH:MM:SS', so comparing them as text is safe.
    if started_at < previous_finished_at:
        return (
            "زمان شروع نمی‌تواند قبل از زمان پایان مرحله‌ی قبلی "
            f"(مرحله‌ی {w.to_persian_digits(previous_no)}، "
            f"{w.to_persian_digits(w.to_jalali_text(previous_finished_at))}) باشد."
        )
    return None


def _completion_message(services, conn, job) -> str:
    """Build the success text: which steps were unlocked, or that the order is done."""
    rows = services.get_order_trace(conn, job["order_id"])
    base = (
        f"مرحله‌ی {w.to_persian_digits(job['step_no'])} از سفارش "
        f"{w.to_persian_digits(job['order_id'])} ثبت شد."
    )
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


def build_operator_page(page: ft.Page, services, conn) -> ft.Control:
    """Build the operator page; `services` is the production_tracker.services module."""
    operators = services.list_operators(conn)
    workstations = services.list_workstations(conn)
    names = {ws["workstation_id"]: ws["name"] for ws in workstations}
    page_head = w.page_title(
        "محیط اپراتور",
        "ثبت عملیات تولید",
        "کار فعال ایستگاه را انتخاب و نتیجه‌ی همان مرحله را ثبت کنید.",
    )
    if not workstations:
        return w.page_column(
            [
                page_head,
                w.empty_state("ایستگاهی تعریف نشده است", "ابتدا seed را اجرا کنید."),
            ]
        )

    # Start on the first station that has work, otherwise on the first station
    first_with_work = next(
        (
            ws["workstation_id"]
            for ws in workstations
            if services.list_active_steps(conn, ws["workstation_id"])
        ),
        workstations[0]["workstation_id"],
    )
    state = {"station_id": first_with_work, "job_id": None}

    # ------------------------------------------------------------ detail form

    def build_form(job) -> ft.Control:
        """The result form for one job; all handlers close over its fields."""
        input_qty = job["expected_input_qty"]
        previous_no, previous_finished_at = _previous_step_finish(services, conn, job)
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
                (str(op["operator_id"]), f"{op['first_name']} {op['last_name']}")
                for op in operators
            ],
        )
        operator_field, operator_err = w.labeled_field("اپراتور", operator_box)
        errors = [output_err, start_err, end_err, operator_err]

        scrap_field = w.col(
            [
                w.text("ضایعات (ورودی - خروجی)", theme.FS_LABEL, True),
                _dashed_box(scrap_text),
            ],
            spacing=4,
        )

        def on_drawing(e) -> None:
            """Ask services for the PDF path, then open it with Windows."""
            try:
                path = services.get_drawing_path(
                    conn, config.DRAWINGS_DIR, job["order_step_id"]
                )
                if hasattr(os, "startfile"):
                    os.startfile(path)
                    trace.ok("OPERATOR.DRAWING", f"opened {path.name}")
                else:
                    w.show_toast(page, "باز کردن نقشه فقط در ویندوز ممکن است.", "error")
            except services.ValidationError as error:
                trace.warn("OPERATOR.DRAWING", str(error))
                w.show_toast(page, str(error), "error")
            except OSError as error:
                trace.err("OPERATOR.DRAWING", error)
                w.show_toast(page, "باز کردن فایل نقشه ممکن نشد.", "error")

        def on_submit(e) -> None:
            """Check the typing-level problems here; business rules go to services."""
            w.clear_errors(errors)
            # Input quantity is not typed: it is the previous step's output shown above
            qty_in = input_qty
            qty_out, output_message = _check_output_qty(output_box.value, qty_in)
            started_at, start_message = read_start()
            finished_at, end_message = read_end()
            if start_message is None:
                start_message = _check_start_after_previous(
                    started_at, previous_no, previous_finished_at
                )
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

            operator_id = int(operator_box.value) if operator_box.value else None
            # Disable the button while saving so a double click cannot save twice
            submit_button.disabled = True
            submit_button.content.value = "در حال ثبت…"
            page.update()
            saved = False
            try:
                services.complete_step(
                    conn,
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
            except services.ValidationError as error:
                trace.warn("OPERATOR.SUBMIT", str(error))
                w.show_toast(page, str(error), "error")
            finally:
                submit_button.disabled = False
                submit_button.content.value = SUBMIT_LABEL
            if saved:
                message = _completion_message(services, conn, job)
                state["job_id"] = None
                refresh()
                w.show_toast(page, message)
            page.update()

        submit_button = w.primary_button(SUBMIT_LABEL, w.guard(page, on_submit))
        refresh_scrap()

        # Job summary in two halves: texts on the right, drawing button on the left
        info_column = w.col(
            [
                w.text(job["part_name"], 17, True),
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
        drawing_column = ft.Row(
            [w.secondary_button("نمایش نقشه‌ی فنی (PDF)", w.guard(page, on_drawing))],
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
        return w.col(
            [
                ft.Container(
                    content=summary,
                    bgcolor=theme.COLOR_SOFT_BG,
                    border=ft.Border.all(1, theme.COLOR_CARD_BORDER),
                    border_radius=theme.CARD_RADIUS,
                    padding=14,
                ),
                # Operator takes the old input-quantity slot (right), output stays left
                w.rrow(
                    [operator_field, output_field],
                    vertical_alignment=ft.CrossAxisAlignment.START,
                ),
                w.rrow(
                    [start_field, end_field],
                    vertical_alignment=ft.CrossAxisAlignment.START,
                ),
                # Scrap now sits alone in its row, so it takes the full width
                w.rrow(
                    [scrap_field],
                    vertical_alignment=ft.CrossAxisAlignment.START,
                ),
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
        "انتخاب ایستگاه", [], width=260, bold=True, rtl=True, flat=True
    )
    # Blue pill at the left end of the station bar; refresh() fills its text
    active_count_chip = ft.Container(
        content=w.text("", theme.FS_SMALL, True, theme.COLOR_ACTIVE),
        bgcolor=theme.COLOR_ACTIVE_BG,
        border_radius=12,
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
        return len(services.list_active_steps(conn, ws["workstation_id"]))

    def refresh() -> None:
        """Reload jobs and counts from services and rebuild the changing parts."""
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

        jobs = services.list_active_steps(conn, station_id)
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
            trailing=w.chip(f"{w.to_persian_digits(len(jobs))} کار"),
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
        spacing=0,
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
        bgcolor=theme.COLOR_SOFT_BG,
        border=ft.Border.all(1, theme.COLOR_CARD_BORDER),
        border_radius=theme.CARD_RADIUS,
        padding=ft.Padding(left=16, top=8, right=16, bottom=8),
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
    return w.page_column(
        [
            page_head,
            station_bar,
            columns,
        ]
    )
