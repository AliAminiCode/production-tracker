"""Tests of the unused-drawings cleanup.

Covers listing and removing PDFs in drawings/ that no part uses, and its safety rules.
"""

from pathlib import Path

from production_tracker import services


def _drawings(tmp_path):
    return tmp_path / "drawings"


def _touch(drawings, relative, content=b"%PDF"):
    """Create a file inside the drawings folder (and its subfolders)."""
    path = drawings / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return path


def test_unused_pdf_is_listed_and_used_ones_are_not(seeded, tmp_path):
    drawings = _drawings(tmp_path)
    _touch(drawings, "body_polisher.pdf")  # used by P-001
    _touch(drawings, "wheel_frame.pdf")  # used by P-002
    _touch(drawings, "old.pdf")

    assert services.list_orphan_drawings(seeded, drawings) == ["old.pdf"]


def test_comparison_ignores_letter_case(seeded, tmp_path):
    drawings = _drawings(tmp_path)
    _touch(drawings, "BODY_Polisher.PDF")

    assert services.list_orphan_drawings(seeded, drawings) == []


def test_pdf_in_a_subfolder_is_not_listed(seeded, tmp_path):
    drawings = _drawings(tmp_path)
    _touch(drawings, "body_polisher.pdf")
    _touch(drawings, "sub/old.pdf")

    assert services.list_orphan_drawings(seeded, drawings) == []


def test_non_pdf_files_are_ignored(seeded, tmp_path):
    drawings = _drawings(tmp_path)
    _touch(drawings, "body_polisher.pdf")
    _touch(drawings, "notes.txt")

    assert services.list_orphan_drawings(seeded, drawings) == []


def test_missing_drawings_folder_gives_an_empty_list(seeded, tmp_path):
    assert services.list_orphan_drawings(seeded, _drawings(tmp_path)) == []


def test_database_without_parts_lists_nothing(conn, tmp_path):
    drawings = _drawings(tmp_path)
    _touch(drawings, "old.pdf")

    assert services.list_orphan_drawings(conn, drawings) == []


def test_orphans_are_sorted(seeded, tmp_path):
    drawings = _drawings(tmp_path)
    _touch(drawings, "body_polisher.pdf")
    _touch(drawings, "b.pdf")
    _touch(drawings, "a.pdf")

    assert services.list_orphan_drawings(seeded, drawings) == ["a.pdf", "b.pdf"]


# ---------------------------------------------------------------- wrong folder


def test_folder_without_any_registered_drawing_lists_nothing(seeded, tmp_path):
    drawings = _drawings(tmp_path)
    _touch(drawings, "old.pdf")
    _touch(drawings, "other.pdf")

    assert services.list_orphan_drawings(seeded, drawings) == []


def test_one_registered_drawing_is_enough_to_list_the_unused_ones(seeded, tmp_path):
    drawings = _drawings(tmp_path)
    _touch(drawings, "wheel_frame.pdf")  # only P-002's drawing is here
    _touch(drawings, "old.pdf")

    assert services.list_orphan_drawings(seeded, drawings) == ["old.pdf"]


def test_registered_drawing_in_a_subfolder_does_not_count(seeded, tmp_path):
    drawings = _drawings(tmp_path)
    _touch(drawings, "sub/body_polisher.pdf")
    _touch(drawings, "old.pdf")

    assert services.list_orphan_drawings(seeded, drawings) == []


def test_remove_in_a_folder_without_registered_drawings_deletes_nothing(
    seeded, tmp_path
):
    drawings = _drawings(tmp_path)
    _touch(drawings, "mine.pdf")

    assert services.remove_orphan_drawings(seeded, drawings) == (0, [])
    assert (drawings / "mine.pdf").exists()


# ---------------------------------------------------------------- removing


def test_remove_deletes_only_unused_files(seeded, tmp_path):
    drawings = _drawings(tmp_path)
    _touch(drawings, "body_polisher.pdf")
    _touch(drawings, "old.pdf")
    _touch(drawings, "notes.txt")

    result = services.remove_orphan_drawings(seeded, drawings)

    assert result == (1, [])
    assert sorted(p.name for p in drawings.iterdir()) == [
        "body_polisher.pdf",
        "notes.txt",
    ]


def test_remove_leaves_files_in_subfolders_alone(seeded, tmp_path):
    drawings = _drawings(tmp_path)
    _touch(drawings, "body_polisher.pdf")
    _touch(drawings, "sub/mine.pdf")

    assert services.remove_orphan_drawings(seeded, drawings) == (0, [])
    assert (drawings / "sub" / "mine.pdf").exists()


def test_remove_with_nothing_unused_changes_nothing(seeded, tmp_path):
    drawings = _drawings(tmp_path)
    _touch(drawings, "body_polisher.pdf")

    assert services.remove_orphan_drawings(seeded, drawings) == (0, [])
    assert (drawings / "body_polisher.pdf").exists()


def test_a_locked_file_is_reported_and_the_others_are_still_removed(
    seeded, tmp_path, monkeypatch
):
    drawings = _drawings(tmp_path)
    _touch(drawings, "body_polisher.pdf")
    _touch(drawings, "locked.pdf")
    _touch(drawings, "free.pdf")
    original = Path.unlink

    def fake_unlink(self, *args, **kwargs):
        if self.name == "locked.pdf":
            raise PermissionError("file is in use")
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", fake_unlink)

    result = services.remove_orphan_drawings(seeded, drawings)

    assert result == (1, ["locked.pdf"])
    assert (drawings / "locked.pdf").exists()
    assert not (drawings / "free.pdf").exists()
