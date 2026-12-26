"""Tests of the sample data from seed.py: definitions and sample orders."""

from pathlib import Path

import pytest

from production_tracker import db, seed, services

# The sample drawings that git ships. Found from this file, not from config.toml,
# so the test does not depend on PRODUCTION_TRACKER_CONFIG or on the config paths.
SAMPLE_DRAWINGS_DIR = Path(__file__).resolve().parents[1] / "drawings"


def test_populate_definitions_creates_expected_rows(conn):
    seed.populate_definitions(conn)

    assert len(db.list_workstations(conn)) == 5
    assert len(db.list_operators(conn)) == 3
    assert len(db.list_parts(conn)) == 2


def test_second_part_has_two_parallel_branches(conn):
    seed.populate_definitions(conn)
    parts = {p["code"]: p["part_id"] for p in db.list_parts(conn)}

    chain = db.get_opc_steps(conn, parts["P-001"])
    tree = db.get_opc_steps(conn, parts["P-002"])

    assert len(chain) == 4
    assert len(tree) == 4
    cnc_step_id = tree[1]["step_id"]
    assert [s["parent_step_id"] for s in tree].count(cnc_step_id) == 2


def test_sample_drawing_files_exist(conn):
    seed.populate_definitions(conn)

    for part in db.list_parts(conn):
        assert (SAMPLE_DRAWINGS_DIR / part["drawing_pdf_path"]).is_file()


def _station_id(conn, name):
    return next(
        w["workstation_id"] for w in db.list_workstations(conn) if w["name"] == name
    )


def test_sample_orders_include_one_completed_order_with_scrap(seeded):
    seed.populate_sample_orders(seeded)

    completed = services.get_completed_orders(seeded)

    assert len(completed) == 1
    assert completed[0]["code"] == "P-001"
    assert completed[0]["delivered_qty"] == 18
    trace = services.get_order_trace(seeded, completed[0]["order_id"])
    assert [r["scrap_qty"] for r in trace] == [0, 1, 0, 1]


def test_sample_orders_leave_the_other_two_waiting_at_the_right_stations(seeded):
    seed.populate_sample_orders(seeded)

    at_cnc = services.list_active_steps(seeded, _station_id(seeded, "فرزکاری CNC"))
    at_cut = services.list_active_steps(seeded, _station_id(seeded, "برش"))

    assert [r["code"] for r in at_cnc] == ["P-001"]
    assert [r["code"] for r in at_cut] == ["P-002"]


def test_sample_orders_make_the_multi_ordered_report_non_empty(seeded):
    seed.populate_sample_orders(seeded)

    rows = services.get_multi_ordered_parts(seeded)

    assert [(r["code"], r["order_count"], r["total_quantity"]) for r in rows] == [
        ("P-001", 2, 30)
    ]


# ---------------------------------------------------------------- choosing groups


@pytest.mark.parametrize("groups", seed.CHOICES.values())
def test_every_choice_includes_what_it_needs(groups):
    if "parts" in groups:
        assert "workstations" in groups
    if "orders" in groups:
        assert {"workstations", "operators", "parts"} <= set(groups)


def _run_main(monkeypatch, tmp_path, *answers):
    """Run the seed in tmp_path with the typed answers and return the row counts."""
    path = tmp_path / "seed.db"
    typed = iter(answers)
    monkeypatch.setattr(seed.config, "DB_PATH", path)
    monkeypatch.setattr(seed, "setup_logging", lambda: None)
    monkeypatch.setattr("builtins.input", lambda prompt: next(typed))
    seed.main()
    connection = db.connect(path)
    try:
        return tuple(
            connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            for table in ("workstations", "users", "parts", "production_orders")
        )
    finally:
        connection.close()


@pytest.mark.parametrize(
    ("answer", "counts"),
    [
        ("", (5, 3, 2, 3)),
        ("0", (0, 0, 0, 0)),
        ("1", (5, 0, 0, 0)),
        ("2", (0, 3, 0, 0)),
        ("3", (5, 3, 0, 0)),
        ("4", (5, 0, 2, 0)),
        ("5", (5, 3, 2, 0)),
        (" 6 ", (5, 3, 2, 3)),
    ],
)
def test_each_choice_adds_its_data(monkeypatch, tmp_path, answer, counts):
    assert _run_main(monkeypatch, tmp_path, answer, "3") == counts


@pytest.mark.parametrize("wrong", ["7", "1 2", "orders"])
def test_wrong_answer_is_asked_again(monkeypatch, tmp_path, wrong):
    assert _run_main(monkeypatch, tmp_path, wrong, "2", "3") == (0, 3, 0, 0)


def test_refusing_to_delete_keeps_the_old_database(monkeypatch, tmp_path):
    _run_main(monkeypatch, tmp_path, "2", "3")

    assert _run_main(monkeypatch, tmp_path, "n") == (0, 3, 0, 0)


def test_confirmed_delete_builds_a_new_database(monkeypatch, tmp_path):
    _run_main(monkeypatch, tmp_path, "2", "3")

    assert _run_main(monkeypatch, tmp_path, "y", "1") == (5, 0, 0, 0)


# ---------------------------------------------------------------- operator logins


def _logins(tmp_path):
    """Username -> names of the allowed workstations, checking the password works."""
    passwords = {row[2]: row[3] for row in seed.SAMPLE_OPERATORS}
    connection = db.connect(tmp_path / "seed.db")
    try:
        result = {}
        for row in services.list_operator_logins(connection):
            services.authenticate(
                connection, row["username"], passwords[row["username"]]
            )
            stations = services.list_operator_workstations(connection, row["user_id"])
            result[row["username"]] = {s["name"] for s in stations}
        return result
    finally:
        connection.close()


@pytest.mark.parametrize(
    ("answers", "usernames"),
    [
        (("1", "y"), {"reza", "maryam", "hossein"}),
        (("2", "y"), {"reza", "maryam"}),
        (("", "y"), {"reza", "maryam"}),
        (("3",), set()),
    ],
)
def test_chosen_operators_get_a_login_and_workstations(
    monkeypatch, tmp_path, answers, usernames
):
    _run_main(monkeypatch, tmp_path, "6", *answers)

    logins = _logins(tmp_path)
    assert set(logins) == usernames
    assert all(logins.values())


def test_a_login_brings_the_workstations_along(monkeypatch, tmp_path):
    counts = _run_main(monkeypatch, tmp_path, "2", "1", "y")

    assert counts == (5, 3, 0, 0)
    assert _logins(tmp_path)["hossein"] == {"مونتاژ"}


def test_wrong_account_answers_are_asked_again(monkeypatch, tmp_path):
    _run_main(monkeypatch, tmp_path, "3", "9", "2", "y")

    assert set(_logins(tmp_path)) == {"reza", "maryam"}


def test_refusing_the_table_keeps_the_old_database(monkeypatch, tmp_path):
    _run_main(monkeypatch, tmp_path, "2", "3")

    counts = _run_main(monkeypatch, tmp_path, "y", "6", "1", "n")

    assert counts == (0, 3, 0, 0)


def test_table_lists_only_the_chosen_operators():
    table = seed.accounts_table(seed.SAMPLE_OPERATORS[:1])

    assert "reza123" in table
    assert "cutting, CNC milling" in table
    assert "maryam" not in table
