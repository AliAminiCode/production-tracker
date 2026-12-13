"""Tests of services.get_drawing_path (the PDF button), with tmp_path as the drawings folder."""

import pytest

from production_tracker import db, services

ORDERED_AT = "2026-11-07 08:00:00"


def _part_id(conn, code):
    return next(p["part_id"] for p in db.list_parts(conn) if p["code"] == code)


def _root_order_step_id(conn, code):
    order_id = services.create_order(conn, _part_id(conn, code), 5, ORDERED_AT)
    return conn.execute(
        "SELECT order_step_id FROM order_steps WHERE order_id = ? AND status = ?",
        (order_id, db.STATUS_ACTIVE),
    ).fetchone()[0]


def test_returns_full_path_of_the_existing_drawing(seeded, tmp_path):
    (tmp_path / "body_polisher.pdf").write_bytes(b"%PDF-1.4")
    step_id = _root_order_step_id(seeded, "P-001")

    path = services.get_drawing_path(seeded, tmp_path, step_id)

    assert path == tmp_path / "body_polisher.pdf"


def test_each_part_gets_its_own_drawing(seeded, tmp_path):
    (tmp_path / "body_polisher.pdf").write_bytes(b"%PDF-1.4")
    (tmp_path / "wheel_frame.pdf").write_bytes(b"%PDF-1.4")
    step_id = _root_order_step_id(seeded, "P-002")

    path = services.get_drawing_path(seeded, tmp_path, step_id)

    assert path.name == "wheel_frame.pdf"


def test_missing_drawing_file_is_rejected(seeded, tmp_path):
    step_id = _root_order_step_id(seeded, "P-001")

    with pytest.raises(services.ValidationError):
        services.get_drawing_path(seeded, tmp_path, step_id)


def test_unknown_order_step_is_rejected(seeded, tmp_path):
    with pytest.raises(services.ValidationError):
        services.get_drawing_path(seeded, tmp_path, 999)
