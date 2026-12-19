"""Business logic and transactions. All SQL lives in db.py."""

import shutil
import sqlite3
from datetime import datetime
from pathlib import Path, PureWindowsPath
from typing import TypedDict

from production_tracker import db

TIME_FORMAT = "%Y-%m-%d %H:%M:%S"
# Sanity limit for one order: catches typos like an extra zero before anything is saved
MAX_ORDER_QUANTITY = 10_000
_PERSIAN_DIGITS = str.maketrans("0123456789,", "۰۱۲۳۴۵۶۷۸۹٬")
# Arabic letters that look like Persian ones; mapped so "كار" and "کار" match
_ARABIC_TO_PERSIAN = str.maketrans("يك", "یک")


def _fa_number(value: int) -> str:
    """Format a number with thousands separators in Persian digits, for messages."""
    return f"{value:,}".translate(_PERSIAN_DIGITS)


class ValidationError(Exception):
    """A broken business rule; the message is Persian and safe to show to the user."""


# Plain-dict shapes of the rows returned to the UI, so callers never depend on
# sqlite3.Row. A value of None means a nullable column or a value not recorded yet.
class Part(TypedDict):
    """One part of the catalog."""

    part_id: int
    code: str
    name: str
    drawing_pdf_path: str


class Workstation(TypedDict):
    """One workstation."""

    workstation_id: int
    name: str


class Operator(TypedDict):
    """One operator."""

    operator_id: int
    first_name: str
    last_name: str


class OpcStep(TypedDict):
    """One step of a part's process plan; parent_step_id is None for the root."""

    step_id: int
    part_id: int
    workstation_id: int
    parent_step_id: int | None
    step_no: int
    description: str


class ActiveStep(TypedDict):
    """One active job at a workstation; expected_input_qty is the parent's output."""

    order_step_id: int
    order_id: int
    code: str
    part_name: str
    quantity: int
    expected_input_qty: int
    step_no: int
    description: str


class MultiOrderedPart(TypedDict):
    """One row of report F4."""

    code: str
    name: str
    order_count: int
    total_quantity: int


class CompletedOrder(TypedDict):
    """One row of report F3 (completed orders)."""

    order_id: int
    code: str
    part_name: str
    quantity: int
    completed_at: str
    delivered_qty: int


class TraceStep(TypedDict):
    """One step of an order trace; the recorded values are None until it is done."""

    step_no: int
    workstation_name: str
    description: str
    previous_step_no: int | None
    status: str
    first_name: str | None
    last_name: str | None
    input_qty: int | None
    output_qty: int | None
    scrap_qty: int | None
    started_at: str | None
    finished_at: str | None


class InProgressStep(TypedDict):
    """One active step of an open order, with the progress of that order."""

    order_id: int
    code: str
    part_name: str
    quantity: int
    ordered_at: str
    step_no: int
    workstation_name: str
    description: str
    done_steps: int
    total_steps: int


def create_order(
    conn: sqlite3.Connection,
    part_id: int,
    quantity: int,
    ordered_at: str | None = None,
) -> int:
    """Create a production order with one order step per OPC step; return its id."""
    if type(quantity) is not int or quantity <= 0:
        raise ValidationError("تعداد سفارش باید یک عدد صحیح مثبت باشد.")
    if quantity > MAX_ORDER_QUANTITY:
        raise ValidationError(
            f"تعداد سفارش نمی‌تواند بیشتر از {_fa_number(MAX_ORDER_QUANTITY)} عدد باشد."
        )
    if db.get_part(conn, part_id) is None:
        raise ValidationError("قطعه‌ی انتخاب‌شده وجود ندارد.")
    opc_steps = db.get_opc_steps(conn, part_id)
    if not opc_steps:
        raise ValidationError("برای این قطعه روند تولید (OPC) تعریف نشده است.")
    if ordered_at is None:
        ordered_at = datetime.now().strftime(TIME_FORMAT)

    # One transaction: the order and all its steps are saved together or not at all.
    # Only the root step starts as active; every other step waits for its parent.
    with conn:
        order_id = db.insert_order(conn, part_id, quantity, ordered_at)
        for step in opc_steps:
            is_root = step["parent_step_id"] is None
            status = db.STATUS_ACTIVE if is_root else db.STATUS_LOCKED
            db.insert_order_step(conn, order_id, step["step_id"], status)
    return order_id


def _parse_time(value: str, label: str) -> datetime:
    """Parse a 'YYYY-MM-DD HH:MM:SS' string or raise a Persian ValidationError."""
    try:
        return datetime.strptime(value, TIME_FORMAT)
    except (TypeError, ValueError):
        raise ValidationError(f"{label} معتبر نیست.") from None


def complete_step(
    conn: sqlite3.Connection,
    order_step_id: int,
    input_qty: int,
    output_qty: int,
    started_at: str,
    finished_at: str,
    operator_id: int | None,
) -> None:
    """Record an active step as done, unlock its children and close the order if finished."""
    step = db.get_order_step(conn, order_step_id)
    if step is None:
        raise ValidationError("کار انتخاب‌شده وجود ندارد.")
    # Checked first: the expected input below only makes sense for an active step.
    if step["status"] != db.STATUS_ACTIVE:
        raise ValidationError("این کار فعال نیست یا قبلاً ثبت شده است.")
    if type(input_qty) is not int or input_qty <= 0:
        raise ValidationError("تعداد ورودی باید یک عدد صحیح مثبت باشد.")
    # Input is the parent's output; the root step has no parent and takes the order quantity.
    parent_output = step["parent_output_qty"]
    expected_input = step["order_quantity"] if parent_output is None else parent_output
    if input_qty != expected_input:
        source = "تعداد سفارش" if parent_output is None else "خروجی مرحله‌ی قبلی"
        raise ValidationError(
            f"تعداد ورودی باید برابر {source} ({_fa_number(expected_input)}) باشد."
        )
    if type(output_qty) is not int:
        raise ValidationError("تعداد خروجی باید یک عدد صحیح باشد.")
    if output_qty < 0 or output_qty > input_qty:
        raise ValidationError("تعداد خروجی باید بین صفر و تعداد ورودی باشد.")
    if operator_id is None:
        raise ValidationError("انتخاب اپراتور الزامی است.")
    if type(operator_id) is not int or not any(
        op["operator_id"] == operator_id for op in db.list_operators(conn)
    ):
        raise ValidationError("اپراتور انتخاب‌شده وجود ندارد.")
    start = _parse_time(started_at, "زمان شروع")
    finish = _parse_time(finished_at, "زمان پایان")
    if finish < start:
        raise ValidationError("زمان پایان نمی‌تواند قبل از زمان شروع باشد.")
    if finish < datetime.strptime(step["ordered_at"], TIME_FORMAT):
        raise ValidationError("زمان پایان نمی‌تواند قبل از زمان ثبت سفارش باشد.")
    parent_finished_at = step["parent_finished_at"]
    if parent_finished_at is not None and start < datetime.strptime(
        parent_finished_at, TIME_FORMAT
    ):
        raise ValidationError("زمان شروع نمی‌تواند قبل از زمان پایان مرحله‌ی قبلی باشد.")

    # The "active" check is also inside the UPDATE, so a double click changes 0 rows and
    # is rejected. Marking the step done, unlocking its children and filling the order's
    # completed_at (only when no step is left unfinished) share one transaction.
    with conn:
        changed = db.update_order_step_done(
            conn,
            order_step_id,
            input_qty,
            output_qty,
            started_at,
            finished_at,
            operator_id,
        )
        if changed == 0:
            raise ValidationError("این کار فعال نیست یا قبلاً ثبت شده است.")
        db.activate_child_steps(conn, step["order_id"], step["step_id"])
        db.update_order_completed_at(conn, step["order_id"])


def _normalize_name(value: str) -> str:
    """Key used to compare names: Persian letters, no extra spaces."""
    return " ".join(value.translate(_ARABIC_TO_PERSIAN).split())


def _clean_text(value: object) -> str:
    """Strip a typed text; anything that is not a string counts as empty."""
    return value.strip() if isinstance(value, str) else ""


def create_workstation(conn: sqlite3.Connection, name: str) -> int:
    """Create a workstation and return its id; reject empty or duplicate names."""
    clean_name = _clean_text(name)
    if not clean_name:
        raise ValidationError("نام ایستگاه نمی‌تواند خالی باشد.")
    # The UNIQUE constraint compares exact text, so the normalized check is done here.
    key = _normalize_name(clean_name)
    if any(_normalize_name(w["name"]) == key for w in db.list_workstations(conn)):
        raise ValidationError("ایستگاهی با این نام قبلاً ثبت شده است.")
    with conn:
        return db.insert_workstation(conn, clean_name)


def update_workstation(
    conn: sqlite3.Connection, workstation_id: int, name: str
) -> None:
    """Rename a workstation; reject an unknown id, an empty or a duplicate name."""
    clean_name = _clean_text(name)
    if not clean_name:
        raise ValidationError("نام ایستگاه نمی‌تواند خالی باشد.")
    stations = db.list_workstations(conn)
    if not any(w["workstation_id"] == workstation_id for w in stations):
        raise ValidationError("ایستگاه انتخاب‌شده وجود ندارد.")
    # The station itself is skipped, so saving its own name again is not a duplicate.
    key = _normalize_name(clean_name)
    if any(
        w["workstation_id"] != workstation_id and _normalize_name(w["name"]) == key
        for w in stations
    ):
        raise ValidationError("ایستگاهی با این نام قبلاً ثبت شده است.")
    with conn:
        db.update_workstation(conn, workstation_id, clean_name)


def create_operator(conn: sqlite3.Connection, first_name: str, last_name: str) -> int:
    """Create an operator and return its id; reject empty or duplicate full names."""
    clean_first = _clean_text(first_name)
    clean_last = _clean_text(last_name)
    if not clean_first:
        raise ValidationError("نام اپراتور نمی‌تواند خالی باشد.")
    if not clean_last:
        raise ValidationError("نام خانوادگی اپراتور نمی‌تواند خالی باشد.")
    # The UNIQUE pair compares exact text, so the normalized check is done here.
    key = (_normalize_name(clean_first), _normalize_name(clean_last))
    existing = {
        (_normalize_name(op["first_name"]), _normalize_name(op["last_name"]))
        for op in db.list_operators(conn)
    }
    if key in existing:
        raise ValidationError("اپراتوری با این نام و نام خانوادگی قبلاً ثبت شده است.")
    with conn:
        return db.insert_operator(conn, clean_first, clean_last)


def update_operator(
    conn: sqlite3.Connection, operator_id: int, first_name: str, last_name: str
) -> None:
    """Rename an operator; reject an unknown id, empty names or a duplicate full name."""
    clean_first = _clean_text(first_name)
    clean_last = _clean_text(last_name)
    if not clean_first:
        raise ValidationError("نام اپراتور نمی‌تواند خالی باشد.")
    if not clean_last:
        raise ValidationError("نام خانوادگی اپراتور نمی‌تواند خالی باشد.")
    operators = db.list_operators(conn)
    if not any(op["operator_id"] == operator_id for op in operators):
        raise ValidationError("اپراتور انتخاب‌شده وجود ندارد.")
    # The operator itself is skipped, so saving its own name again is not a duplicate.
    key = (_normalize_name(clean_first), _normalize_name(clean_last))
    if any(
        op["operator_id"] != operator_id
        and (_normalize_name(op["first_name"]), _normalize_name(op["last_name"])) == key
        for op in operators
    ):
        raise ValidationError("اپراتوری با این نام و نام خانوادگی قبلاً ثبت شده است.")
    with conn:
        db.update_operator(conn, operator_id, clean_first, clean_last)


def _path_key(path: str) -> str:
    """Key used to compare drawing paths: Windows treats them case-insensitively."""
    return PureWindowsPath(path).as_posix().casefold()


def _check_pdf_suffix(path: str) -> None:
    """Raise a Persian ValidationError unless path ends in .pdf (any letter case)."""
    # Windows ignores the case of an extension, so ".PDF" is accepted too.
    suffix = PureWindowsPath(path).suffix
    if not suffix:
        raise ValidationError("فایل نقشه باید پسوند داشته باشد (مثلاً drawing.pdf).")
    if suffix.casefold() != ".pdf":
        raise ValidationError(f"فایل نقشه باید PDF باشد؛ پسوند «{suffix}» مجاز نیست.")


def _check_part_conflicts(others: list, code: str, path: str) -> None:
    """Reject a code or drawing file used by another part, and name that part."""
    # Only the code is UNIQUE in the schema; part names may repeat.
    for part in others:
        if part["code"] == code:
            raise ValidationError(
                f"کد «{code}» قبلاً برای قطعه‌ی «{part['name']}» ثبت شده است."
            )
    # One drawing file belongs to one part; compare like Windows does.
    path_key = _path_key(path)
    for part in others:
        if _path_key(part["drawing_pdf_path"]) == path_key:
            raise ValidationError(
                f"فایل نقشه‌ی «{part['drawing_pdf_path']}» قبلاً برای قطعه‌ی "
                f"«{part['name']}» (کد {part['code']}) ثبت شده است."
            )


def _check_new_part(
    conn: sqlite3.Connection, code: str, name: str, stored_path: str
) -> tuple[str, str]:
    """Clean and check the code and name of a new part; return (code, name).

    stored_path is built by the app from a real PDF file, so it is never empty and
    only its conflicts with other parts are checked.
    """
    clean_code = _clean_text(code)
    clean_name = _clean_text(name)
    if not clean_code:
        raise ValidationError("کد قطعه نمی‌تواند خالی باشد.")
    if not clean_name:
        raise ValidationError("نام قطعه نمی‌تواند خالی باشد.")
    _check_part_conflicts(db.list_parts(conn), clean_code, stored_path)
    return clean_code, clean_name


def update_part(
    conn: sqlite3.Connection,
    drawings_dir: Path,
    part_id: int,
    code: str,
    name: str,
    source_pdf: str | None = None,
) -> None:
    """Edit a part; reject an unknown id, empty fields or a duplicate code or file.

    The drawing is not typed: without source_pdf the part keeps its drawing. With
    source_pdf (a real PDF chosen by the user) the file is copied into drawings_dir
    under its own name and the part points to it. The old file stays where it is and
    nothing is ever renamed or overwritten.
    """
    clean_code = _clean_text(code)
    clean_name = _clean_text(name)
    if not clean_code:
        raise ValidationError("کد قطعه نمی‌تواند خالی باشد.")
    if not clean_name:
        raise ValidationError("نام قطعه نمی‌تواند خالی باشد.")
    parts = db.list_parts(conn)
    current = next((part for part in parts if part["part_id"] == part_id), None)
    if current is None:
        raise ValidationError("قطعه‌ی انتخاب‌شده وجود ندارد.")

    source = None
    needs_copy = False
    stored_path = current["drawing_pdf_path"]
    if _clean_text(source_pdf):
        source = _check_source_pdf(source_pdf)
        stored_path, needs_copy = _drawing_target(drawings_dir, source)
    # The part itself is skipped, so saving its own code or file again is allowed.
    others = [part for part in parts if part["part_id"] != part_id]
    _check_part_conflicts(others, clean_code, stored_path)

    # One transaction: the copy comes last, so a failed copy rolls the update back.
    with conn:
        db.update_part(conn, part_id, clean_code, clean_name, stored_path)
        if needs_copy:
            _copy_drawing(drawings_dir, source, stored_path)


def _validate_opc_tree(steps: list[dict]) -> None:
    """Check the shape of a new process plan; raise a Persian ValidationError."""
    if not steps:
        raise ValidationError("روند تولید باید حداقل یک مرحله داشته باشد.")
    step_nos: set[int] = set()
    for step in steps:
        step_no = step.get("step_no")
        if type(step_no) is not int or step_no <= 0:
            raise ValidationError("شماره‌ی مرحله باید یک عدد صحیح مثبت باشد.")
        if step_no in step_nos:
            raise ValidationError(f"شماره‌ی مرحله‌ی {_fa_number(step_no)} تکراری است.")
        step_nos.add(step_no)
        if not _clean_text(step.get("description")):
            raise ValidationError(
                f"شرح مرحله‌ی {_fa_number(step_no)} نمی‌تواند خالی باشد."
            )

    roots = [step["step_no"] for step in steps if step.get("parent_step_no") is None]
    if len(roots) != 1:
        raise ValidationError(
            "روند تولید باید دقیقاً یک مرحله‌ی ریشه (بدون مرحله‌ی قبلی) داشته باشد."
        )

    children: dict[int, list[int]] = {}
    for step in steps:
        parent_no = step.get("parent_step_no")
        if parent_no is None:
            continue
        if parent_no not in step_nos:
            raise ValidationError(
                f"مرحله‌ی قبلیِ مرحله‌ی {_fa_number(step['step_no'])} وجود ندارد."
            )
        children.setdefault(parent_no, []).append(step["step_no"])

    # With one root and existing parents, a step the walk cannot reach sits in a cycle.
    reached: set[int] = set()
    stack = [roots[0]]
    while stack:
        step_no = stack.pop()
        reached.add(step_no)
        stack.extend(children.get(step_no, []))
    if len(reached) != len(steps):
        raise ValidationError("مرحله‌ها یک درخت نمی‌سازند (حلقه در روند وجود دارد).")


def _parents_first(steps: list[dict]) -> list[dict]:
    """Order validated steps so every parent comes before its children."""
    children: dict[int | None, list[dict]] = {}
    for step in steps:
        children.setdefault(step.get("parent_step_no"), []).append(step)
    ordered = sorted(children[None], key=lambda row: row["step_no"])
    position = 0
    while position < len(ordered):
        kids = children.get(ordered[position]["step_no"], [])
        ordered.extend(sorted(kids, key=lambda row: row["step_no"]))
        position += 1
    return ordered


def _check_plan_stations(conn: sqlite3.Connection, steps: list[dict]) -> None:
    """Raise a Persian ValidationError if a step names an unknown workstation."""
    known_stations = {ws["workstation_id"] for ws in db.list_workstations(conn)}
    for step in steps:
        if step.get("workstation_id") not in known_stations:
            raise ValidationError(
                f"ایستگاه مرحله‌ی {_fa_number(step['step_no'])} وجود ندارد."
            )


def _insert_plan_steps(
    conn: sqlite3.Connection, part_id: int, steps: list[dict]
) -> None:
    """Write the steps of a checked plan. The caller owns the transaction."""
    # A parent is inserted first so its id is known for the children.
    step_ids: dict[int, int] = {}
    for step in _parents_first(steps):
        parent_no = step.get("parent_step_no")
        step_ids[step["step_no"]] = db.insert_opc_step(
            conn,
            part_id,
            step["workstation_id"],
            None if parent_no is None else step_ids[parent_no],
            step["step_no"],
            _clean_text(step["description"]),
        )


def _check_source_pdf(source_pdf: str) -> Path:
    """Return the chosen file as a Path; it must be an existing .pdf file."""
    clean = _clean_text(source_pdf)
    if not clean:
        raise ValidationError("فایل نقشه را انتخاب کنید.")
    _check_pdf_suffix(clean)
    source = Path(clean)
    if not source.is_file():
        raise ValidationError("فایل نقشه‌ی انتخاب‌شده پیدا نشد.")
    return source


def _drawing_target(drawings_dir: Path, source: Path) -> tuple[str, bool]:
    """Return (file name stored in the database, whether the file must be copied).

    drawings/ is flat: the stored path is always a plain file name. A file directly
    inside drawings/ is used where it is. Any other file, including one in a
    subfolder of drawings/, is copied to drawings/ under its own name, and an
    existing file with that name is never overwritten.
    """
    try:
        inside = source.resolve().relative_to(drawings_dir.resolve())
    except ValueError:
        pass
    else:
        if len(inside.parts) == 1:
            return inside.name, False
    if (drawings_dir / source.name).exists():
        raise ValidationError(
            f"در پوشه‌ی نقشه‌ها از قبل فایلی به نام «{source.name}» هست؛ "
            "نام فایل را عوض کنید."
        )
    return source.name, True


def _copy_drawing(drawings_dir: Path, source: Path, stored_path: str) -> None:
    """Copy the chosen PDF into drawings/; a failed copy leaves no partial file."""
    target = drawings_dir / stored_path
    try:
        drawings_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    except OSError:
        target.unlink(missing_ok=True)
        raise ValidationError("کپی فایل نقشه در پوشه‌ی نقشه‌ها ممکن نشد.") from None


def create_part_with_plan(
    conn: sqlite3.Connection,
    drawings_dir: Path,
    code: str,
    name: str,
    source_pdf: str,
    steps: list[dict],
) -> int:
    """Create a part, its process plan and its drawing; return the part id.

    source_pdf is a real PDF file chosen by the user. It is copied to drawings_dir
    and only its file name is stored.
    """
    source = _check_source_pdf(source_pdf)
    stored_path, needs_copy = _drawing_target(drawings_dir, source)
    clean_code, clean_name = _check_new_part(conn, code, name, stored_path)
    _validate_opc_tree(steps)
    _check_plan_stations(conn, steps)

    # One transaction: the copy comes last, so if the plan or the copy fails the part
    # is not saved; if an earlier insert fails nothing was copied.
    with conn:
        part_id = db.insert_part(conn, clean_code, clean_name, stored_path)
        _insert_plan_steps(conn, part_id, steps)
        if needs_copy:
            _copy_drawing(drawings_dir, source, stored_path)
    return part_id


def list_orphan_drawings(conn: sqlite3.Connection, drawings_dir: Path) -> list[str]:
    """Return the PDF names directly in drawings_dir that no part uses."""
    parts = db.list_parts(conn)
    # An empty or damaged database must never make every file look unused.
    if not parts or not drawings_dir.is_dir():
        return []
    used = {_path_key(part["drawing_pdf_path"]) for part in parts}
    # Only the top level is scanned: drawings/ is flat, subfolders are never touched.
    pdf_names = [
        path.name
        for path in drawings_dir.iterdir()
        if path.is_file() and path.suffix.casefold() == ".pdf"
    ]
    # A folder that holds none of the registered drawings is probably the wrong one
    # (for example a folder chosen by mistake in config.toml): nothing is unused here.
    if not used & {_path_key(name) for name in pdf_names}:
        return []
    return sorted(name for name in pdf_names if _path_key(name) not in used)


def remove_orphan_drawings(
    conn: sqlite3.Connection, drawings_dir: Path
) -> tuple[int, list[str]]:
    """Delete unused PDFs; return (removed count, files that could not be removed)."""
    removed = 0
    failed: list[str] = []
    for name in list_orphan_drawings(conn, drawings_dir):
        try:
            (drawings_dir / name).unlink()
        except OSError:
            # Windows refuses to delete a file that is open; it stays for the next run.
            failed.append(name)
        else:
            removed += 1
    return removed, failed


def list_parts(conn: sqlite3.Connection) -> list[Part]:
    """Parts for the order form."""
    return [Part(**row) for row in db.list_parts(conn)]


def list_opc_steps(conn: sqlite3.Connection, part_id: int) -> list[OpcStep]:
    """Process-plan steps of one part, for the preview on the order page."""
    return [OpcStep(**row) for row in db.get_opc_steps(conn, part_id)]


def list_workstations(conn: sqlite3.Connection) -> list[Workstation]:
    """Workstations for the operator page."""
    return [Workstation(**row) for row in db.list_workstations(conn)]


def list_operators(conn: sqlite3.Connection) -> list[Operator]:
    """Operators for the step form."""
    return [Operator(**row) for row in db.list_operators(conn)]


def list_active_steps(
    conn: sqlite3.Connection, workstation_id: int
) -> list[ActiveStep]:
    """Active jobs waiting at one workstation."""
    return [ActiveStep(**row) for row in db.list_active_steps(conn, workstation_id)]


def get_drawing_path(
    conn: sqlite3.Connection, drawings_dir: Path, order_step_id: int
) -> Path:
    """Return the full path of the part drawing for a job, or raise a Persian error."""
    relative_path = db.get_drawing_pdf_path(conn, order_step_id)
    if relative_path is None:
        raise ValidationError("کار انتخاب‌شده وجود ندارد.")
    pdf_path = drawings_dir / relative_path
    if not pdf_path.is_file():
        raise ValidationError("فایل نقشه‌ی این قطعه پیدا نشد.")
    return pdf_path


def get_multi_ordered_parts(conn: sqlite3.Connection) -> list[MultiOrderedPart]:
    """Report F4: parts that have been ordered more than once."""
    return [MultiOrderedPart(**row) for row in db.list_multi_ordered_parts(conn)]


def get_completed_orders(conn: sqlite3.Connection) -> list[CompletedOrder]:
    """Report F3: completed orders with the delivered quantity."""
    return [CompletedOrder(**row) for row in db.list_completed_orders(conn)]


def get_order_trace(conn: sqlite3.Connection, order_id: int) -> list[TraceStep]:
    """Report F3 detail: the steps of one order with scrap, or a Persian error."""
    rows = db.list_order_trace(conn, order_id)
    if not rows:
        raise ValidationError("سفارش انتخاب‌شده وجود ندارد.")
    return [TraceStep(**row) for row in rows]


def get_in_progress_steps(conn: sqlite3.Connection) -> list[InProgressStep]:
    """In-progress tab of the reports page: the active steps of open orders."""
    return [InProgressStep(**row) for row in db.list_in_progress_steps(conn)]
