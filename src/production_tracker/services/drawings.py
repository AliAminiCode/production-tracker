"""Drawing files: checking and copying a PDF, the unused-drawings cleanup, the PDF path.

drawings/ is flat and owned by the app: the database stores only a file name.
"""

import shutil
import sqlite3
from pathlib import Path, PureWindowsPath

from production_tracker import db
from production_tracker.services.common import ValidationError, _clean_text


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


def _existing_drawing(drawings_dir: Path, file_name: str) -> Path:
    """Return the full path of a stored drawing, or raise a Persian error if missing."""
    pdf_path = drawings_dir / file_name
    if not pdf_path.is_file():
        raise ValidationError("فایل نقشه‌ی این قطعه پیدا نشد.")
    return pdf_path


def get_drawing_path(
    conn: sqlite3.Connection, drawings_dir: Path, order_step_id: int
) -> Path:
    """Return the full path of the part drawing for a job, or raise a Persian error."""
    relative_path = db.get_drawing_pdf_path(conn, order_step_id)
    if relative_path is None:
        raise ValidationError("کار انتخاب‌شده وجود ندارد.")
    return _existing_drawing(drawings_dir, relative_path)


def get_part_drawing_path(
    conn: sqlite3.Connection, drawings_dir: Path, part_id: int
) -> Path:
    """Return the full path of a part's saved drawing, or raise a Persian error."""
    part = db.get_part(conn, part_id)
    if part is None:
        raise ValidationError("قطعه‌ی انتخاب‌شده وجود ندارد.")
    return _existing_drawing(drawings_dir, part["drawing_pdf_path"])
