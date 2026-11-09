from production_tracker import config, db, seed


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
        assert (config.DRAWINGS_DIR / part["drawing_pdf_path"]).is_file()
