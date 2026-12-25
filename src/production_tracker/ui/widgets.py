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
    """Root of a page: scrolls vertically when the content is taller than the window.

    The first control is the page heading. It gets extra room above and below, so the
    heading is not squeezed against the window edge or the first panel, while its own
    lines (eyebrow, title, subtitle) keep their tight spacing.
    """
    space = theme.PAGE_HEADING_SPACE
    heading = ft.Container(
        content=controls[0],
        padding=ft.Padding(left=0, top=space, right=0, bottom=space),
    )
    return col(
        [heading, *controls[1:]], spacing=16, scroll=ft.ScrollMode.AUTO, expand=True
    )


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
    roomy: bool = False,
    **kwargs,
) -> ft.Container:
    """A white card with a title row (optional chip beside the title) and a body.

    roomy=True gives the card wider padding and gaps (used by the side form panels).
    """
    # The optional chip sits right next to the title, subtitle below both
    title_items: list[ft.Control] = [text(title, theme.FS_PANEL_TITLE, True)]
    if trailing is not None:
        title_items.append(trailing)
    title_row = rrow(title_items, spacing=10)
    header = col(
        [title_row, text(subtitle, theme.FS_SMALL, color=theme.COLOR_TEXT_MUTED)],
        spacing=2,
    )
    return ft.Container(
        content=col(
            [header, ft.Divider(height=1, color=theme.COLOR_ROW_LINE), body],
            spacing=16 if roomy else 12,
        ),
        bgcolor=theme.COLOR_CARD,
        border=ft.Border.all(1, theme.COLOR_CARD_BORDER),
        border_radius=theme.CARD_RADIUS,
        padding=23 if roomy else 18,
        **kwargs,
    )


# ---------------------------------------------------------------- badges and states


def chip_padding() -> ft.Padding:
    """Inner padding shared by every chip and badge."""
    return ft.Padding.symmetric(
        horizontal=theme.CHIP_PADDING_H, vertical=theme.CHIP_PADDING_V
    )


def status_badge(status: str) -> ft.Container:
    """Soft pill for done / active / locked: tinted background, colored text."""
    background, foreground = theme.STATUS_BADGE_COLORS[status]
    return ft.Container(
        content=text(theme.STATUS_LABELS[status], theme.FS_BADGE, True, foreground),
        bgcolor=background,
        border_radius=10,
        padding=chip_padding(),
    )


def chip(label: str) -> ft.Container:
    """Small rounded label, used for counts such as '3 کار'."""
    return ft.Container(
        content=text(label, theme.FS_SMALL, True, theme.COLOR_PRIMARY_DARK),
        bgcolor=theme.COLOR_SELECTED_BG,
        border=ft.Border.all(1, theme.COLOR_PRIMARY),
        border_radius=theme.CHIP_RADIUS,
        padding=chip_padding(),
    )


def neutral_chip(label: str) -> ft.Container:
    """Beige count label without a border (e.g. '2 سفارش' in the reports panels)."""
    return ft.Container(
        content=text(label, theme.FS_SMALL, False, theme.COLOR_TEXT_MUTED),
        bgcolor=theme.COLOR_LOCKED_BG,
        border_radius=theme.CHIP_RADIUS,
        padding=chip_padding(),
    )


def solid_chip(label: str) -> ft.Container:
    """Teal-tinted count label with dark teal text (e.g. '3 اپراتور' in a list panel)."""
    return ft.Container(
        content=text(label, theme.FS_SMALL, False, theme.COLOR_COUNT_CHIP_TEXT),
        bgcolor=theme.COLOR_COUNT_CHIP_BG,
        border_radius=theme.CHIP_RADIUS,
        padding=chip_padding(),
    )


def note_box(message: str) -> ft.Container:
    """Small explanatory note in a soft rounded box (under a table)."""
    return ft.Container(
        content=text(message, theme.FS_SMALL, False, theme.COLOR_TEXT_MUTED),
        bgcolor=theme.COLOR_APP_BG,
        border_radius=theme.TABLE_RADIUS,
        padding=ft.Padding(left=14, top=10, right=14, bottom=10),
    )


def info_note(
    message: str, background: str | None = None, padding_v: int | None = None
) -> ft.Container:
    """A bordered note box with a small info icon on the right, level with the first line."""
    note = note_box(message)
    note.border = ft.Border.all(1, theme.COLOR_CARD_BORDER)
    if background is not None:
        note.bgcolor = background
    if padding_v is not None:
        note.padding = ft.Padding(left=14, top=padding_v, right=14, bottom=padding_v)
    note.content = rrow(
        [
            ft.Icon(
                ft.Icons.INFO_OUTLINE,
                size=theme.INFO_ICON_SIZE,
                color=theme.COLOR_TEXT_MUTED,
            ),
            ft.Container(content=note.content, expand=True),
        ],
        spacing=10,
        vertical_alignment=ft.CrossAxisAlignment.START,
    )
    return note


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


def secondary_button(
    label: str, on_click, height: int = theme.FIELD_HEIGHT, icon: str | None = None
):
    """Outlined teal button (height 44, same as the fields).

    With `icon` the icon sits on the right of the label (the page reads right to left).
    """
    caption = text(label, theme.FS_BODY, True, theme.COLOR_PRIMARY)
    content = caption
    if icon is not None:
        content = rrow(
            [ft.Icon(icon, size=theme.ICON_SIZE, color=theme.COLOR_PRIMARY), caption],
            spacing=8,
            tight=True,
        )
    return ft.OutlinedButton(
        content=content,
        on_click=on_click,
        height=height,
        style=ft.ButtonStyle(
            side=ft.BorderSide(1.5, theme.COLOR_PRIMARY),
            shape=ft.RoundedRectangleBorder(radius=theme.FIELD_RADIUS),
        ),
    )


def white_button(button: ft.OutlinedButton) -> ft.OutlinedButton:
    """Give an outlined button a white background (for use on the grey page)."""
    button.style.bgcolor = theme.COLOR_CARD
    return button


def row_button(label: str, on_click, icon: str | None = None) -> ft.OutlinedButton:
    """Small outlined button for the actions column of a table row (height 34).

    With `icon` the icon sits on the right of the label (the page reads right to left).
    """
    caption = text(label, theme.FS_LABEL, True, theme.COLOR_PRIMARY)
    content = caption
    if icon is not None:
        content = rrow(
            [
                ft.Icon(icon, size=theme.ICON_SIZE_SMALL, color=theme.COLOR_PRIMARY),
                caption,
            ],
            spacing=6,
            tight=True,
        )
    return ft.OutlinedButton(
        content=content,
        on_click=on_click,
        height=theme.BUTTON_SMALL_HEIGHT,
        style=ft.ButtonStyle(
            side=ft.BorderSide(1, theme.COLOR_PRIMARY_SOFT),
            padding=ft.Padding(left=14, top=0, right=14, bottom=0),
            shape=ft.RoundedRectangleBorder(radius=theme.FIELD_RADIUS),
        ),
    )


def edit_button(on_click) -> ft.OutlinedButton:
    """The "ویرایش" row button of every definition table: pencil icon + caption."""
    return row_button("ویرایش", on_click, ft.Icons.EDIT_OUTLINED)


# ---------------------------------------------------------------- dialogs


def card_dialog(
    title: ft.Control,
    body: ft.Control,
    actions: list[ft.Control],
    bottom_padding: int | None = None,
) -> ft.AlertDialog:
    """A popup: title and body on white, then a soft footer holding the buttons."""
    pad = theme.DIALOG_PADDING
    top = ft.Container(
        content=col([title, body], spacing=20, tight=True),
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
    return ft.AlertDialog(
        modal=True,
        bgcolor=theme.COLOR_CARD,
        shape=ft.RoundedRectangleBorder(radius=theme.DIALOG_RADIUS),
        clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
        content_padding=ft.Padding.all(0),
        # Flet always builds an (empty) actions area; its default padding
        # left a white strip under the footer
        actions_padding=ft.Padding.all(0),
        content=ft.Container(
            content=col(
                [top, ft.Divider(height=1, color=theme.COLOR_ROW_LINE), footer],
                spacing=0,
                tight=True,
            ),
            width=theme.DIALOG_WIDTH,
        ),
    )


def dialog_title(icon: str, title: str, subtitle: str | None = None) -> ft.Control:
    """Title of a destructive dialog: a red icon badge on the right, then the text."""
    badge = ft.Container(
        content=ft.Icon(icon, size=24, color=theme.COLOR_ERROR),
        width=theme.DIALOG_ICON_BOX,
        height=theme.DIALOG_ICON_BOX,
        bgcolor=theme.COLOR_ERROR_BG,
        border_radius=theme.DIALOG_ICON_BOX / 2,
        alignment=ft.Alignment(0, 0),
    )
    lines = [text(title, theme.FS_SECTION_TITLE, True)]
    if subtitle is not None:
        lines.append(text(subtitle, theme.FS_LABEL, color=theme.COLOR_TEXT_MUTED))
    return rrow([badge, col(lines, spacing=2, expand=True)], spacing=14)


def dialog_cancel_button(
    on_click, autofocus: bool = False, neutral: bool = False
) -> ft.OutlinedButton:
    """The cancel button of a popup; neutral=True draws it grey instead of teal."""
    button = secondary_button("انصراف", on_click, theme.FIELD_HEIGHT)
    button.style.shape = ft.RoundedRectangleBorder(radius=theme.DIALOG_FIELD_RADIUS)
    button.style.bgcolor = theme.COLOR_CARD
    button.style.side = ft.BorderSide(
        theme.DIALOG_CANCEL_BORDER,
        theme.COLOR_FIELD_BORDER if neutral else theme.COLOR_PRIMARY,
    )
    if neutral:
        button.content.color = theme.COLOR_TEXT
    # The default focus tint would make the autofocused button look grey
    button.style.overlay_color = {ft.ControlState.FOCUSED: ft.Colors.TRANSPARENT}
    button.autofocus = autofocus
    return button


def dialog_danger_button(label: str, on_click) -> ft.Button:
    """The red confirm button of a destructive popup."""
    button = primary_button(label, on_click, theme.FIELD_HEIGHT)
    pad = theme.DIALOG_PRIMARY_PADDING
    button.style.bgcolor = theme.COLOR_ERROR
    button.style.shape = ft.RoundedRectangleBorder(radius=theme.DIALOG_FIELD_RADIUS)
    button.style.padding = ft.Padding(left=pad, top=0, right=pad, bottom=0)
    return button


# ---------------------------------------------------------------- inputs


def _input_border(color: str = theme.COLOR_FIELD_BORDER) -> dict:
    """Border of TextField/Dropdown: `color` normally, thicker teal while focused.

    Flet 1.x takes a dict keyed by control state instead of the old
    border_color / focused_border_color / border_radius properties.
    """
    return {
        ft.ControlState.DEFAULT: ft.OutlineInputBorder(
            border_radius=theme.FIELD_RADIUS,
            side=ft.BorderSide(1, color),
        ),
        ft.ControlState.FOCUSED: ft.OutlineInputBorder(
            border_radius=theme.FIELD_RADIUS,
            side=ft.BorderSide(2, theme.COLOR_PRIMARY),
        ),
    }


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
        content_padding=ft.Padding.symmetric(
            horizontal=theme.FIELD_PADDING_H, vertical=0
        ),
        **kwargs,
    )


def password_input(page: ft.Page) -> ft.TextField:
    """A password field with an eye on its left that shows or hides the text."""
    box = text_input(ltr=True, password=True)

    def on_toggle(e) -> None:
        set_password_hidden(box, not box.password)
        page.update()

    # can_reveal_password puts the eye on the right; prefix_icon puts ours on the left.
    # A Container without ink is clickable but takes no focus, so Tab goes from the
    # previous field straight into this one (an IconButton would be a Tab stop).
    box.prefix_icon = ft.Container(
        content=ft.Icon(
            ft.Icons.VISIBILITY, size=theme.ICON_SIZE, color=theme.COLOR_TEXT_MUTED
        ),
        width=40,
        height=40,
        alignment=ft.Alignment(0, 0),
        on_click=guard(page, on_toggle),
    )
    return box


def set_password_hidden(box: ft.TextField, hidden: bool) -> None:
    """Hide or show the text of a password_input and match its eye."""
    box.password = hidden
    eye = box.prefix_icon.content
    eye.icon = ft.Icons.VISIBILITY if hidden else ft.Icons.VISIBILITY_OFF


def dropdown_options(pairs: list[tuple[str, str]]) -> list[ft.DropdownOption]:
    """Turn (key, label) pairs into Flet dropdown options."""
    return [ft.DropdownOption(key=key, text=label) for key, label in pairs]


def dropdown(
    hint: str,
    pairs: list[tuple[str, str]],
    width: int = 300,
    bold: bool = False,
    rtl: bool = False,
    border_color: str = theme.COLOR_FIELD_BORDER,
    text_size: int = theme.FS_BODY,
    content_padding: ft.Padding | None = None,
) -> ft.Dropdown:
    """A styled Dropdown. The selected value is the option key (a string).

    rtl=True right-aligns the chosen text (Persian reads from the right).
    border_color sets the resting border color (grey by default); text_size is the
    font size of the chosen value and of the options; content_padding sets the space
    inside the field (smaller vertical padding makes it lower).

    Every dropdown is a right-to-left control, so Flutter puts the chevron on the
    left edge of the field (the usual place for it in a Persian layout).
    """
    align_options = {"text_align": ft.TextAlign.RIGHT} if rtl else {}
    # bold=True makes the chosen value bold (the station box in the design)
    value_style = ft.TextStyle(
        size=text_size,
        font_family=theme.FONT_FAMILY_BOLD if bold else theme.FONT_FAMILY,
        weight=ft.FontWeight.W_700 if bold else ft.FontWeight.W_400,
        color=theme.COLOR_TEXT,
    )
    padding_options = (
        {} if content_padding is None else {"content_padding": content_padding}
    )
    return ft.Dropdown(
        text_style=value_style,
        **align_options,
        **padding_options,
        hint_text=hint,
        options=dropdown_options(pairs),
        width=width,
        text_size=text_size,
        border=_input_border(border_color),
        rtl=True,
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
        border_radius=theme.SMALL_RADIUS,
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


def _cell(content: ft.Control, left: bool = False) -> ft.Container:
    """Align a cell's content inside its column (right for Persian, left if asked)."""
    return ft.Container(content=content, alignment=ft.Alignment(-1 if left else 1, 0))


def data_table(
    headers: list[str],
    rows: list[list[object]],
    full_width: bool = False,
    row_height: int = theme.TABLE_ROW_HEIGHT,
    last_column_left: bool = False,
) -> ft.Container:
    """DataTable shown right-to-left in a rounded, bordered box.

    The first header/cell is the rightmost column. Cells can be plain values (turned
    into Text) or ready-made controls. full_width=True stretches the columns over the
    whole box; otherwise the table keeps its natural width and scrolls sideways, which
    suits tables with many columns. Rows are at least `row_height` high and grow with
    their content. last_column_left=True puts the content of the leftmost column (the
    last header) at the left edge, which is where action buttons belong.
    """
    # A DataTable header lays its label out in a Row, so a right-aligned Container is not
    # enough: heading_row_alignment makes the Row itself end at the right.
    columns = [
        ft.DataColumn(
            label=_cell(
                text(h, theme.FS_SMALL, True, theme.COLOR_TEXT_MUTED),
                left=last_column_left and index == 0,
            ),
            heading_row_alignment=(
                ft.MainAxisAlignment.START
                if last_column_left and index == 0
                else ft.MainAxisAlignment.END
            ),
        )
        for index, h in enumerate(reversed(headers))
    ]
    data_rows = []
    for cells in rows:
        controls = [
            c if isinstance(c, ft.Control) else text(c, theme.FS_LABEL) for c in cells
        ]
        data_rows.append(
            ft.DataRow(
                cells=[
                    ft.DataCell(_cell(c, left=last_column_left and index == 0))
                    for index, c in enumerate(reversed(controls))
                ]
            )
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
    """Bottom SnackBar: 'success' (green), 'error' (red) or 'info' (dark, neutral).

    'info' is for news that is nobody's mistake.
    """
    background = {
        "success": theme.COLOR_DONE,
        "error": theme.COLOR_ERROR,
        "info": theme.COLOR_SIDEBAR_BG,
    }[kind]
    page.show_dialog(
        ft.SnackBar(
            content=text(message, theme.FS_BODY, False, theme.COLOR_ON_DARK),
            bgcolor=background,
            duration=theme.TOAST_DURATION_MS,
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
