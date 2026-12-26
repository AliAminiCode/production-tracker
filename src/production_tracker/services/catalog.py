"""Definition data: workstations, operators, parts and their process plans."""

import sqlite3
from pathlib import Path

from production_tracker import db
from production_tracker.services.common import (
    ValidationError,
    _clean_text,
    _fa_number,
    _normalize_name,
)
from production_tracker.services.drawings import (
    _check_source_pdf,
    _copy_drawing,
    _drawing_target,
    _path_key,
)
from production_tracker.services.passwords import hash_password
from production_tracker.services.shapes import (
    OpcStep,
    Operator,
    Part,
    Workstation,
)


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


def _check_workstation_ids(conn: sqlite3.Connection, workstation_ids: list) -> None:
    """Reject anything but a list of existing workstation ids without repeats."""
    if type(workstation_ids) is not list:
        raise ValidationError("فهرست ایستگاه‌ها معتبر نیست.")
    known = {ws["workstation_id"] for ws in db.list_workstations(conn)}
    if any(type(i) is not int or i not in known for i in workstation_ids):
        raise ValidationError("ایستگاه انتخاب‌شده وجود ندارد.")
    if len(set(workstation_ids)) != len(workstation_ids):
        raise ValidationError("هر ایستگاه فقط یک بار می‌تواند در فهرست باشد.")


def create_operator(
    conn: sqlite3.Connection,
    first_name: str,
    last_name: str,
    username: str | None = None,
    password: str | None = None,
    workstation_ids: list[int] | None = None,
) -> int:
    """Create an operator and return its id; reject empty or duplicate full names.

    With username and password the operator also gets a login. workstation_ids are
    the allowed workstations. Everything is saved in one transaction.
    """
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
        for op in db.list_user_names(conn)
    }
    if key in existing:
        raise ValidationError("اپراتوری با این نام و نام خانوادگی قبلاً ثبت شده است.")
    login = password_hash = None
    if username is not None or password is not None:
        login = _clean_text(username)
        if not login:
            raise ValidationError("نام کاربری الزامی است.")
        if db.username_exists(conn, login):
            raise ValidationError("این نام کاربری قبلاً ثبت شده است.")
        password_hash = hash_password(password)  # rejects an empty password
    stations = [] if workstation_ids is None else workstation_ids
    _check_workstation_ids(conn, stations)
    # One transaction: a failed station insert must not leave half an operator
    with conn:
        operator_id = db.insert_operator(
            conn, clean_first, clean_last, login, password_hash
        )
        for workstation_id in stations:
            db.insert_user_workstation(conn, operator_id, workstation_id)
    return operator_id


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
    if not any(op["user_id"] == operator_id for op in operators):
        raise ValidationError("اپراتور انتخاب‌شده وجود ندارد.")
    # The operator itself is skipped, so saving its own name again is not a duplicate.
    key = (_normalize_name(clean_first), _normalize_name(clean_last))
    if any(
        op["user_id"] != operator_id
        and (_normalize_name(op["first_name"]), _normalize_name(op["last_name"])) == key
        for op in db.list_user_names(conn)
    ):
        raise ValidationError("اپراتوری با این نام و نام خانوادگی قبلاً ثبت شده است.")
    with conn:
        db.update_operator(conn, operator_id, clean_first, clean_last)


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
