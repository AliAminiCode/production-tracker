"""Small reusable UI builders and display helpers shared by all pages.

How it works:
- Layout is right-to-left, but it is done by hand instead of a global RTL switch:
  `rrow` reverses the children of a Row (first logical child ends up on the right)
  and `data_table` reverses columns the same way. Text is right-aligned.
- Every page handler is wrapped by `guard`, so an unexpected exception is logged and
  the user sees a generic Persian toast instead of a crash.
"""

import functools
from datetime import datetime

import flet as ft
import jdatetime

from production_tracker.ui import theme, trace

GENERIC_ERROR = "خطای غیرمنتظره رخ داد. لطفاً دوباره تلاش کنید."
# Full time text; seconds are optional for the user (parse_time adds them)
TIME_INPUT_FORMAT = "%Y-%m-%d %H:%M:%S"
TIME_INPUT_FORMAT_SHORT = "%Y-%m-%d %H:%M"

_TO_PERSIAN = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
# Persian and Arabic-Indic digits both map back to Latin digits for parsing
_TO_LATIN = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
_ARABIC_TO_PERSIAN = str.maketrans("يك", "یک")

# Unicode bidi controls: RLM marks the line as right-to-left; LRI...PDI wraps an
# English fragment (like a part code) so it stays one block inside Persian text.
_RLM = "\u200f"
_LRI = "\u2066"
_PDI = "\u2069"


# ---------------------------------------------------------------- display helpers


def to_persian_digits(value: object) -> str:
    """Show digits as Persian-Indic. Display only; the data itself stays Latin."""
    return str(value).translate(_TO_PERSIAN)


def to_latin_digits(value: str) -> str:
    """Undo to_persian_digits so text typed by the user can be parsed."""
    return value.translate(_TO_LATIN)


def fmt(value: object) -> str:
    """Persian digits for a value, or a dash when it is None (step not done yet)."""
    return "—" if value is None else to_persian_digits(value)


def ltr(value: object) -> str:
    """Isolate an English/Latin fragment (code, number) inside a Persian sentence."""
    return f"{_LRI}{value}{_PDI}"


def rtl_line(*parts: object) -> str:
    """Join parts into one Persian line that always reads right to left."""
    return _RLM + "".join(str(part) for part in parts)


def parse_count(value: str | None) -> int | None:
    """Parse a whole number typed by the user, or None if it is not one."""
    raw = to_latin_digits(value or "").strip()
    return int(raw) if raw.isdigit() else None


def parse_time(value: str | None) -> str | None:
    """Convert 'YYYY-MM-DD HH:MM[:SS]' to the service format with seconds, or None."""
    raw = to_latin_digits(value or "").strip()
    for time_format in (TIME_INPUT_FORMAT, TIME_INPUT_FORMAT_SHORT):
        try:
            parsed = datetime.strptime(raw, time_format)
        except ValueError:
            continue
        # Seconds are optional for the user; services always get them
        return parsed.strftime(TIME_INPUT_FORMAT)
    return None


def to_jalali_text(value: str) -> str:
    """Turn 'YYYY-MM-DD HH:MM:SS' (Gregorian) into 'YYYY/MM/DD HH:MM' (Jalali)."""
    parsed = datetime.strptime(value, "%Y-%m-%d %H:%M:%S")
    jalali = jdatetime.datetime.fromgregorian(datetime=parsed)
    return jalali.strftime("%Y/%m/%d %H:%M")


def fmt_datetime(value: str | None) -> str:
    """Show a stored time as Jalali 'YYYY/MM/DD HH:MM' with Persian digits, or a dash."""
    return "—" if value is None else to_persian_digits(to_jalali_text(value))


def normalize_search_text(value: str | None) -> str:
    """Key for list search: Persian letters, lower case, single spaces."""
    text_value = (value or "").translate(_ARABIC_TO_PERSIAN).casefold()
    return " ".join(text_value.split())


def matches_search(query: str | None, value: str) -> bool:
    """True when the typed query is inside the value; an empty query matches all."""
    return normalize_search_text(query) in normalize_search_text(value)


def plan_to_draft(opc_steps: list[dict]) -> list[dict]:
    """Turn saved plan steps (services.list_opc_steps) into the draft shape.

    The edit page shows a saved plan read-only through draft_rows_for_tree. In the
    draft shape parents are named by step_no instead of the internal step_id, the
    same shape create_part_with_plan takes, so one display path serves both a saved
    plan and a draft being built.
    """
    step_no_by_id = {step["step_id"]: step["step_no"] for step in opc_steps}
    return [
        {
            "step_no": step["step_no"],
            "workstation_id": step["workstation_id"],
            "parent_step_no": (
                None
                if step["parent_step_id"] is None
                else step_no_by_id[step["parent_step_id"]]
            ),
            "description": step["description"],
        }
        for step in opc_steps
    ]


def remove_with_descendants(draft: list[dict], step_no: int) -> list[dict]:
    """Return the draft without step_no and every step below it (input is kept)."""
    removed = {step_no}
    grew = True
    # Repeat until no step is left whose parent was removed (any list order works)
    while grew:
        grew = False
        for step in draft:
            if step["parent_step_no"] in removed and step["step_no"] not in removed:
                removed.add(step["step_no"])
                grew = True
    return [step for step in draft if step["step_no"] not in removed]


def draft_rows_for_tree(draft: list[dict], station_names: dict[int, str]) -> list[dict]:
    """Turn draft steps into the rows build_tree_view reads (no status needed)."""
    return [
        {
            "step_no": step["step_no"],
            "previous_step_no": step["parent_step_no"],
            "workstation_name": station_names[step["workstation_id"]],
            "description": step["description"],
        }
        for step in draft
    ]


# ---------------------------------------------------------------- layout helpers


def text(
    value: object,
    size: int = theme.FS_BODY,
    bold: bool = False,
    color: str = theme.COLOR_TEXT,
    align: ft.TextAlign = ft.TextAlign.RIGHT,
    **kwargs,
) -> ft.Text:
    """A right-aligned Text; all other text in the app goes through this."""
    # Right-to-left paragraph direction: without it, a final "." or "…" of a Persian
    # sentence is drawn at the wrong end of the line (the paragraph would be left-to-right)
    kwargs.setdefault("rtl", True)
    # Bold uses the Vazirmatn Bold file AND an explicit weight, so the text is still
    # bold if the font file is missing and Flet falls back to another font
    return ft.Text(
        str(value),
        size=size,
        color=color,
        font_family=theme.FONT_FAMILY_BOLD if bold else theme.FONT_FAMILY,
        weight=ft.FontWeight.W_700 if bold else ft.FontWeight.W_400,
        text_align=align,
        **kwargs,
    )


def col(controls: list[ft.Control], spacing: int = 8, **kwargs) -> ft.Column:
    """A Column whose children fill the width (so right-aligned text hugs the right)."""
    return ft.Column(
        controls,
        spacing=spacing,
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        **kwargs,
    )


def rrow(
    controls: list[ft.Control],
    spacing: int = 8,
    vertical_alignment: ft.CrossAxisAlignment = ft.CrossAxisAlignment.CENTER,
    **kwargs,
) -> ft.Row:
    """A right-to-left Row: the first control in the list is shown at the far right.

    A Flet Row is always left-to-right, so RTL is built by reversing the order.
    """
    return ft.Row(
        list(reversed(controls)),
        spacing=spacing,
        alignment=ft.MainAxisAlignment.END,
        vertical_alignment=vertical_alignment,
        **kwargs,
    )


def page_column(controls: list[ft.Control]) -> ft.Column:
    """Root of a page: scrolls vertically when the content is taller than the window."""
    return col(controls, spacing=16, scroll=ft.ScrollMode.AUTO, expand=True)


def page_title(eyebrow: str, title: str, subtitle: str) -> ft.Control:
    """Page heading block: small eyebrow, big title and a one-line description."""
    return col(
        [
            text(eyebrow, theme.FS_SMALL, True, theme.COLOR_PRIMARY),
            text(title, theme.FS_PAGE_TITLE, True),
            text(subtitle, theme.FS_LABEL, color=theme.COLOR_TEXT_MUTED),
        ],
        spacing=2,
    )


def panel(
    title: str,
    subtitle: str,
    body: ft.Control,
    trailing: ft.Control | None = None,
    **kwargs,
) -> ft.Container:
    """A white card with a title row (optional chip beside the title) and a body."""
    # The optional chip sits right next to the title, subtitle below both
    title_row = rrow(
        [text(title, theme.FS_PANEL_TITLE, True)] + ([trailing] if trailing else []),
        spacing=10,
    )
    header = col(
        [title_row, text(subtitle, theme.FS_SMALL, color=theme.COLOR_TEXT_MUTED)],
        spacing=2,
    )
    return ft.Container(
        content=col(
            [header, ft.Divider(height=1, color=theme.COLOR_ROW_LINE), body],
            spacing=12,
        ),
        bgcolor=theme.COLOR_CARD,
        border=ft.Border.all(1, theme.COLOR_CARD_BORDER),
        border_radius=theme.CARD_RADIUS,
        padding=18,
        **kwargs,
    )


# ---------------------------------------------------------------- badges and states


def status_badge(status: str) -> ft.Container:
    """Soft pill for done / active / locked: tinted background, colored text."""
    styles = {
        "done": (theme.COLOR_SUCCESS_BG, theme.COLOR_DONE),
        "active": (theme.COLOR_ACTIVE_BG, theme.COLOR_ACTIVE),
        "locked": (theme.COLOR_LOCKED_BG, theme.COLOR_TEXT_MUTED),
    }
    background, foreground = styles[status]
    return ft.Container(
        content=text(theme.STATUS_LABELS[status], theme.FS_BADGE, True, foreground),
        bgcolor=background,
        border_radius=10,
        padding=ft.Padding(left=10, top=3, right=10, bottom=3),
    )


def chip(label: str) -> ft.Container:
    """Small rounded label, used for counts such as '3 کار'."""
    return ft.Container(
        content=text(label, theme.FS_SMALL, True, theme.COLOR_PRIMARY_DARK),
        bgcolor=theme.COLOR_SELECTED_BG,
        border=ft.Border.all(1, theme.COLOR_PRIMARY),
        border_radius=12,
        padding=ft.Padding(left=10, top=3, right=10, bottom=3),
    )


def neutral_chip(label: str) -> ft.Container:
    """Beige count label without a border (e.g. '2 سفارش' in the reports panels)."""
    return ft.Container(
        content=text(label, theme.FS_SMALL, False, theme.COLOR_TEXT_MUTED),
        bgcolor=theme.COLOR_LOCKED_BG,
        border_radius=12,
        padding=ft.Padding(left=10, top=3, right=10, bottom=3),
    )


def note_box(message: str) -> ft.Container:
    """Small explanatory note in a soft rounded box (under a table)."""
    return ft.Container(
        content=text(message, theme.FS_SMALL, False, theme.COLOR_TEXT_MUTED),
        bgcolor=theme.COLOR_APP_BG,
        border_radius=theme.TABLE_RADIUS,
        padding=ft.Padding(left=14, top=10, right=14, bottom=10),
    )


def empty_state(title: str, message: str) -> ft.Container:
    """Centered 'nothing here yet' block."""
    return ft.Container(
        content=ft.Column(
            [
                text("⌕", 28, color=theme.COLOR_TEXT_MUTED, align=ft.TextAlign.CENTER),
                text(title, theme.FS_PANEL_TITLE, True, align=ft.TextAlign.CENTER),
                text(
                    message,
                    theme.FS_LABEL,
                    color=theme.COLOR_TEXT_MUTED,
                    align=ft.TextAlign.CENTER,
                ),
            ],
            spacing=6,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        padding=32,
        alignment=ft.Alignment(0, 0),
    )


# ---------------------------------------------------------------- buttons


def primary_button(
    label: str, on_click, height: int = theme.BUTTON_HEIGHT
) -> ft.Button:
    """Filled teal button (height 42 unless `height` is given)."""
    return ft.Button(
        content=text(label, theme.FS_BODY, True, theme.COLOR_ON_DARK),
        on_click=on_click,
        height=height,
        style=ft.ButtonStyle(
            bgcolor=theme.COLOR_PRIMARY,
            shape=ft.RoundedRectangleBorder(radius=theme.FIELD_RADIUS),
        ),
    )


def secondary_button(label: str, on_click, height: int = theme.FIELD_HEIGHT):
    """Outlined teal button (height 44, same as the fields)."""
    return ft.OutlinedButton(
        content=text(label, theme.FS_BODY, True, theme.COLOR_PRIMARY),
        on_click=on_click,
        height=height,
        style=ft.ButtonStyle(
            side=ft.BorderSide(1.5, theme.COLOR_PRIMARY),
            shape=ft.RoundedRectangleBorder(radius=theme.FIELD_RADIUS),
        ),
    )


def row_button(label: str, on_click) -> ft.OutlinedButton:
    """Small outlined button for the actions column of a table row (height 34)."""
    return ft.OutlinedButton(
        content=text(label, theme.FS_LABEL, True, theme.COLOR_PRIMARY),
        on_click=on_click,
        height=theme.BUTTON_SMALL_HEIGHT,
        style=ft.ButtonStyle(
            side=ft.BorderSide(1, "#730F6E6E"),
            padding=ft.Padding(left=14, top=0, right=14, bottom=0),
            shape=ft.RoundedRectangleBorder(radius=theme.FIELD_RADIUS),
        ),
    )


# ---------------------------------------------------------------- inputs


def _input_border() -> dict:
    """Border of TextField/Dropdown: grey normally, thicker teal while focused.

    Flet 1.x takes a dict keyed by control state instead of the old
    border_color / focused_border_color / border_radius properties.
    """
    return {
        ft.ControlState.DEFAULT: ft.OutlineInputBorder(
            border_radius=theme.FIELD_RADIUS,
            side=ft.BorderSide(1, theme.COLOR_FIELD_BORDER),
        ),
        ft.ControlState.FOCUSED: ft.OutlineInputBorder(
            border_radius=theme.FIELD_RADIUS,
            side=ft.BorderSide(2, theme.COLOR_PRIMARY),
        ),
    }


def _flat_border() -> dict:
    """No visible border: used when the dropdown sits inside a bar that has its own."""
    none = ft.OutlineInputBorder(
        border_radius=theme.FIELD_RADIUS,
        side=ft.BorderSide(0, ft.Colors.TRANSPARENT),
    )
    return {ft.ControlState.DEFAULT: none, ft.ControlState.FOCUSED: none}


def text_input(
    value: str = "",
    ltr: bool = False,
    hint: str | None = None,
    **kwargs,
) -> ft.TextField:
    """A 44px high TextField; ltr=True is for times (left aligned)."""
    return ft.TextField(
        value=value,
        hint_text=hint,
        text_align=ft.TextAlign.LEFT if ltr else ft.TextAlign.RIGHT,
        text_size=theme.FS_BODY,
        height=theme.FIELD_HEIGHT,
        filled=True,
        bgcolor=theme.COLOR_CARD,
        border=_input_border(),
        content_padding=ft.Padding(left=12, top=0, right=12, bottom=0),
        **kwargs,
    )


def dropdown_options(pairs: list[tuple[str, str]]) -> list[ft.DropdownOption]:
    """Turn (key, label) pairs into Flet dropdown options."""
    return [ft.DropdownOption(key=key, text=label) for key, label in pairs]


def dropdown(
    hint: str,
    pairs: list[tuple[str, str]],
    width: int = 300,
    bold: bool = False,
    rtl: bool = False,
    flat: bool = False,
) -> ft.Dropdown:
    """A styled Dropdown. The selected value is the option key (a string).

    rtl=True right-aligns the chosen text (Persian reads from the right).
    flat=True removes the border (the station bar draws its own).
    """
    align_options = {"text_align": ft.TextAlign.RIGHT} if rtl else {}
    # bold=True makes the chosen value bold (the station box in the design)
    value_style = ft.TextStyle(
        font_family=theme.FONT_FAMILY_BOLD if bold else theme.FONT_FAMILY,
        weight=ft.FontWeight.W_700 if bold else ft.FontWeight.W_400,
        color=theme.COLOR_TEXT,
    )
    return ft.Dropdown(
        text_style=value_style,
        **align_options,
        hint_text=hint,
        options=dropdown_options(pairs),
        width=width,
        text_size=theme.FS_BODY,
        border=_flat_border() if flat else _input_border(),
    )


def labeled_field(
    label: str, control: ft.Control, editable: ft.Control | None = None
) -> tuple[ft.Column, ft.Container]:
    """Label + input + a hidden red error box. Returns (field, error_box).

    How it works: the input's change handler is wrapped so that editing the field
    hides its error box. `editable` is the real input when `control` is a Row.
    """
    target = editable or control
    error = ft.Container(
        content=text("", theme.FS_SMALL, False, theme.COLOR_ERROR),
        bgcolor=theme.COLOR_ERROR_BG,
        border_radius=6,
        padding=ft.Padding(left=8, top=4, right=8, bottom=4),
        visible=False,
    )
    event_name = "on_select" if isinstance(target, ft.Dropdown) else "on_change"
    previous = getattr(target, event_name)

    def on_edit(e) -> None:
        if error.visible:
            error.visible = False
            error.update()
        if previous:
            previous(e)

    setattr(target, event_name, on_edit)
    field = col([text(label, theme.FS_LABEL, True), control, error], spacing=4)
    return field, error


def show_error(error: ft.Container, message: str) -> None:
    """Fill and reveal a field's error box (the caller updates the page)."""
    error.content.value = message
    error.visible = True


def clear_errors(errors: list[ft.Container]) -> None:
    """Hide all given error boxes (used at the start of a submit)."""
    for error in errors:
        error.visible = False


# ---------------------------------------------------------------- tables


def _right_cell(content: ft.Control) -> ft.Container:
    """Right-align a cell's content inside its column (Persian reads from the right)."""
    return ft.Container(content=content, alignment=ft.Alignment(1, 0))


def data_table(
    headers: list[str],
    rows: list[list[object]],
    full_width: bool = False,
    row_height: int = theme.TABLE_ROW_HEIGHT,
) -> ft.Container:
    """DataTable shown right-to-left in a rounded, bordered box.

    The first header/cell is the rightmost column. Cells can be plain values (turned
    into Text) or ready-made controls. full_width=True stretches the columns over the
    whole box; otherwise the table keeps its natural width and scrolls sideways, which
    suits tables with many columns. Rows are at least `row_height` high and grow with
    their content.
    """
    # A DataTable header lays its label out in a Row, so a right-aligned Container is not
    # enough: heading_row_alignment makes the Row itself end at the right.
    columns = [
        ft.DataColumn(
            label=_right_cell(text(h, theme.FS_SMALL, True, theme.COLOR_TEXT_MUTED)),
            heading_row_alignment=ft.MainAxisAlignment.END,
        )
        for h in reversed(headers)
    ]
    data_rows = []
    for cells in rows:
        controls = [
            c if isinstance(c, ft.Control) else text(c, theme.FS_LABEL) for c in cells
        ]
        data_rows.append(
            ft.DataRow(cells=[ft.DataCell(_right_cell(c)) for c in reversed(controls)])
        )
    table = ft.DataTable(
        columns=columns,
        rows=data_rows,
        heading_row_color=theme.COLOR_TABLE_HEAD,
        heading_row_height=theme.TABLE_HEAD_HEIGHT,
        data_row_min_height=row_height,
        data_row_max_height=float("inf"),
        column_spacing=22,
        divider_thickness=1,
    )
    if full_width:
        table.expand = True  # fills the Row, so the columns share the whole width
        inner = ft.Row([table])
    else:
        inner = ft.Row(
            [table], scroll=ft.ScrollMode.AUTO, alignment=ft.MainAxisAlignment.END
        )
    # The Container clips the table, so the header row follows the rounded corners
    return ft.Container(
        content=inner,
        border=ft.Border.all(1, theme.COLOR_CARD_BORDER),
        border_radius=theme.TABLE_RADIUS,
        clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
    )


# ---------------------------------------------------------------- feedback


def show_toast(page: ft.Page, message: str, kind: str = "success") -> None:
    """Bottom SnackBar; kind is 'success' (green) or 'error' (red)."""
    background = theme.COLOR_DONE if kind == "success" else theme.COLOR_ERROR
    page.show_dialog(
        ft.SnackBar(
            content=text(message, theme.FS_BODY, False, theme.COLOR_ON_DARK),
            bgcolor=background,
            duration=3500,
        )
    )


def banner_slot() -> ft.Container:
    """An empty, hidden place at the top of a form where a banner can appear."""
    return ft.Container(visible=False)


def show_banner(slot: ft.Container, message: str, kind: str = "success") -> None:
    """Put a green (success) or red (error) banner in the slot."""
    ok = kind == "success"
    color = theme.COLOR_SUCCESS_TEXT if ok else theme.COLOR_ERROR
    slot.content = ft.Container(
        content=text(message, theme.FS_LABEL, True, color),
        bgcolor=theme.COLOR_SUCCESS_BG if ok else theme.COLOR_ERROR_BG,
        border=ft.Border.all(1, color),
        border_radius=9,
        padding=12,
    )
    slot.visible = True


def hide_banner(slot: ft.Container) -> None:
    """Remove the banner from the slot."""
    slot.visible = False


def guard(page: ft.Page, handler):
    """Wrap an event handler: log unexpected errors and show a generic toast.

    Expected errors (ValidationError, bad input) are handled by the pages themselves;
    this is only the last line of defense for unexpected exceptions.

    The log flag is built from the file and function of the handler, for example
    "operator_page.build_operator_page.<locals>.on_submit", so the source is clear.
    """
    flag = f"{handler.__module__.rsplit('.', 1)[-1]}.{handler.__qualname__}"

    @functools.wraps(handler)
    def wrapper(e) -> None:
        try:
            handler(e)
        except Exception as error:  # noqa: BLE001 - last-resort handler
            trace.err(flag, error)
            show_toast(page, GENERIC_ERROR, "error")
            page.update()

    return wrapper
