"""Tests of services.get_multi_ordered_parts (report F4)."""

from production_tracker import db, services

ORDERED_AT = "2026-11-07 08:00:00"


def _part_id(conn, code):
    return next(p["part_id"] for p in db.list_parts(conn) if p["code"] == code)


def _order(conn, code, quantity):
    return services.create_order(conn, _part_id(conn, code), quantity, ORDERED_AT)


def test_part_ordered_twice_is_listed_with_count_and_total(seeded):
    _order(seeded, "P-001", 5)
    _order(seeded, "P-001", 3)

    rows = services.get_multi_ordered_parts(seeded)

    assert len(rows) == 1
    row = rows[0]
    assert (row["code"], row["name"]) == ("P-001", "بدنه‌ی ماشین پولیش")
    assert (row["order_count"], row["total_quantity"]) == (2, 8)


def test_part_ordered_once_is_not_listed(seeded):
    _order(seeded, "P-001", 5)
    _order(seeded, "P-002", 5)

    assert services.get_multi_ordered_parts(seeded) == []


def test_parts_without_orders_are_not_listed(seeded):
    assert services.get_multi_ordered_parts(seeded) == []


def test_parts_are_sorted_by_order_count_then_code(seeded):
    _order(seeded, "P-001", 1)
    _order(seeded, "P-001", 1)
    for _ in range(3):
        _order(seeded, "P-002", 1)

    rows = services.get_multi_ordered_parts(seeded)

    assert [r["code"] for r in rows] == ["P-002", "P-001"]
