"""Tests of the HTTP API (api.create_app) through FastAPI's TestClient.

Covers the status codes and the JSON of the base-definition endpoints (workstations,
operators, parts), the production flow (orders, active jobs, finishing a step), the
reports and the drawings (uploading a part's PDF, downloading a drawing), that a
ValidationError from services reaches the client as HTTP 400 with its Persian
message, and that a wrongly typed number or plan is refused with 422 before services
sees it. The API gets a `connect` function, so these tests hand it the seeded
in-memory connection (an in-memory database exists only inside the connection that
created it). Tests that touch drawings use tmp_path as the drawings folder.
"""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from production_tracker import api, seed, services

ORDERED_AT = "2026-11-07 08:00:00"
# The first step runs from 09:00 to 10:00, after the order time above.
STEP_TIMES = {
    "started_at": "2026-11-07 09:00:00",
    "finished_at": "2026-11-07 10:00:00",
}
PDF_BYTES = b"%PDF-1.4 test"
# Only the tests of the drawings endpoints use the folder, and they pass tmp_path.
UNUSED_DRAWINGS_DIR = Path("drawings-not-used-by-this-test")


class _SharedConnection:
    """The seeded connection with close() ignored, so every request can reuse it."""

    def __init__(self, conn):
        self._conn = conn

    def __getattr__(self, name):
        return getattr(self._conn, name)

    def __enter__(self):
        return self._conn.__enter__()

    def __exit__(self, *args):
        return self._conn.__exit__(*args)

    def close(self):
        pass


def _client(conn, drawings_dir=UNUSED_DRAWINGS_DIR):
    shared = _SharedConnection(conn)
    return TestClient(api.create_app(lambda: shared, drawings_dir))


def _admin_client(conn, drawings_dir=UNUSED_DRAWINGS_DIR):
    """A client that sends the admin's token; call it once per test."""
    server = _client(conn, drawings_dir)
    services.create_admin(conn, "علی", "مدیر", "admin", "pw-123")
    token = services.login(conn, "admin", "pw-123")["token"]
    server.headers["Authorization"] = f"Bearer {token}"
    return server


def _station_id(conn, name):
    return next(
        w["workstation_id"]
        for w in services.list_workstations(conn)
        if w["name"] == name
    )


def _operator_id(conn, first_name, last_name):
    return next(
        op["user_id"]
        for op in services.list_operators(conn)
        if (op["first_name"], op["last_name"]) == (first_name, last_name)
    )


def _part_id(conn, code):
    return next(p["part_id"] for p in services.list_parts(conn) if p["code"] == code)


def _first_job(conn, order_id):
    """The active job of a new order at the cutting station (its root step)."""
    rows = services.list_active_steps(conn, _station_id(conn, "برش"))
    return next(row for row in rows if row["order_id"] == order_id)


def _complete_body(conn, job, **changes):
    body = {
        "input_qty": job["expected_input_qty"],
        "output_qty": job["expected_input_qty"],
        "operator_id": services.list_operators(conn)[0]["user_id"],
        **STEP_TIMES,
    }
    return {**body, **changes}


def _plan_json(conn):
    """A one-step plan (cutting) as the JSON text of the multipart form field."""
    step = {
        "step_no": 1,
        "workstation_id": _station_id(conn, "برش"),
        "parent_step_no": None,
        "description": "برش ورق",
    }
    return json.dumps([step], ensure_ascii=False)


def _new_part_form(conn, **changes):
    return {
        "code": "P-003",
        "name": "دسته‌ی نورد",
        "steps": _plan_json(conn),
        **changes,
    }


def _pdf_file(name="roller.pdf", content=PDF_BYTES):
    return {"pdf": (name, content, "application/pdf")}


# ---------------------------------------------------------------- login


def _login(conn, password):
    services.create_admin(conn, "علی", "مدیر", "admin", "pw-123")
    body = {"username": "admin", "password": password}
    return _client(conn).post("/login", json=body)


def test_login_returns_a_token_and_the_user_without_the_hash(seeded):
    response = _login(seeded, "pw-123")

    assert response.status_code == 200
    body = response.json()
    assert set(body["user"]) == {"user_id", "first_name", "last_name", "role"}
    assert services.get_session_user(seeded, body["token"]) == body["user"]


def test_login_with_a_wrong_password_is_a_400(seeded):
    response = _login(seeded, "wrong")

    assert response.status_code == 400
    assert "رمز عبور" in response.json()["detail"]


# ---------------------------------------------------------------- me (token check)


def _token(conn):
    services.create_admin(conn, "علی", "مدیر", "admin", "pw-123")
    return services.login(conn, "admin", "pw-123")["token"]


def _bearer(token):
    return {"Authorization": f"Bearer {token}"}


def _me(conn, authorization=None):
    headers = {} if authorization is None else {"Authorization": authorization}
    return _client(conn).get("/me", headers=headers)


def test_me_returns_the_user_of_the_token_without_the_hash(seeded):
    token = _token(seeded)

    response = _me(seeded, f"Bearer {token}")

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"user_id", "first_name", "last_name", "role"}
    assert (body["first_name"], body["role"]) == ("علی", "admin")


def test_scheme_name_is_accepted_in_any_letter_case(seeded):
    token = _token(seeded)

    assert _me(seeded, f"bearer {token}").status_code == 200


def test_me_without_a_header_is_a_401_with_the_persian_message(seeded):
    response = _me(seeded)

    assert response.status_code == 401
    assert "نشست" in response.json()["detail"]
    assert response.headers["www-authenticate"] == "Bearer"


@pytest.mark.parametrize(
    "header", ["abc", "Basic abc", "Bearer", "Bearer ", "Bearer wrong-token"]
)
def test_me_with_a_malformed_or_unknown_token_is_a_401(seeded, header):
    _token(seeded)  # a real session exists, so only the header is wrong

    assert _me(seeded, header).status_code == 401


def test_me_with_an_expired_token_is_a_401(seeded):
    token = _token(seeded)
    seeded.execute("UPDATE sessions SET expires_at = '2000-01-01 00:00:00'")

    assert _me(seeded, f"Bearer {token}").status_code == 401


def test_me_with_a_revoked_token_is_a_401(seeded):
    token = _token(seeded)
    seeded.execute("UPDATE sessions SET revoked_at = '2000-01-01 00:00:00'")

    assert _me(seeded, f"Bearer {token}").status_code == 401


# ---------------------------------------------------------------- logout


def _logout(conn, authorization=None):
    headers = {} if authorization is None else {"Authorization": authorization}
    return _client(conn).post("/logout", headers=headers)


def test_logout_ends_the_session(seeded):
    token = _token(seeded)

    response = _logout(seeded, f"Bearer {token}")

    assert response.status_code == 204
    assert _me(seeded, f"Bearer {token}").status_code == 401


def test_logging_out_twice_is_still_a_204(seeded):
    token = _token(seeded)
    _logout(seeded, f"Bearer {token}")

    assert _logout(seeded, f"Bearer {token}").status_code == 204


def test_logout_with_an_unknown_token_is_a_204_and_ends_nothing(seeded):
    token = _token(seeded)

    response = _logout(seeded, "Bearer wrong-token")

    assert response.status_code == 204
    assert _me(seeded, f"Bearer {token}").status_code == 200


@pytest.mark.parametrize("header", [None, "abc", "Bearer", "Bearer "])
def test_logout_without_a_usable_token_is_a_401(seeded, header):
    _token(seeded)

    response = _logout(seeded, header)

    assert response.status_code == 401
    assert "نشست" in response.json()["detail"]


def test_logout_ends_only_the_token_it_was_given(seeded):
    first = _token(seeded)
    second = services.login(seeded, "admin", "pw-123")["token"]

    _logout(seeded, f"Bearer {first}")

    assert _me(seeded, f"Bearer {first}").status_code == 401
    assert _me(seeded, f"Bearer {second}").status_code == 200


# ---------------------------------------------------------------- workstations


def test_workstations_are_listed_as_json(seeded):
    response = _admin_client(seeded).get("/workstations")

    assert response.status_code == 200
    assert response.json() == services.list_workstations(seeded)


def test_workstation_is_created_and_its_id_returned(seeded):
    response = _client(seeded).post(
        "/workstations", json={"name": "لیزر"}, headers=_bearer(_token(seeded))
    )

    assert response.status_code == 201
    station_id = response.json()["workstation_id"]
    names = {w["workstation_id"]: w["name"] for w in services.list_workstations(seeded)}
    assert names[station_id] == "لیزر"


def test_duplicate_workstation_is_a_400_with_its_persian_message(seeded):
    response = _client(seeded).post(
        "/workstations", json={"name": "برش"}, headers=_bearer(_token(seeded))
    )

    assert response.status_code == 400
    assert "قبلاً ثبت شده" in response.json()["detail"]


def test_workstation_is_renamed(seeded):
    station_id = _station_id(seeded, "برش")

    response = _client(seeded).put(
        f"/workstations/{station_id}",
        json={"name": "برش لیزری"},
        headers=_bearer(_token(seeded)),
    )

    assert response.status_code == 204
    assert _station_id(seeded, "برش لیزری") == station_id


def test_renaming_an_unknown_workstation_is_a_400(seeded):
    response = _client(seeded).put(
        "/workstations/999", json={"name": "لیزر"}, headers=_bearer(_token(seeded))
    )

    assert response.status_code == 400


# ---------------------------------------------------------------- operators


def test_operators_are_listed_as_json(seeded):
    response = _admin_client(seeded).get("/operators")

    assert response.status_code == 200
    assert response.json() == services.list_operators(seeded)


def test_operator_is_created_and_its_id_returned(seeded):
    response = _admin_client(seeded).post(
        "/operators", json={"first_name": "یاسر", "last_name": "کاظمی"}
    )

    assert response.status_code == 201
    assert response.json()["operator_id"] == _operator_id(seeded, "یاسر", "کاظمی")


def test_duplicate_operator_is_a_400(seeded):
    response = _admin_client(seeded).post(
        "/operators", json={"first_name": "رضا", "last_name": "احمدی"}
    )

    assert response.status_code == 400


def test_operator_is_renamed(seeded):
    operator_id = _operator_id(seeded, "رضا", "احمدی")

    response = _admin_client(seeded).put(
        f"/operators/{operator_id}",
        json={"first_name": "رضا", "last_name": "کاظمی"},
    )

    assert response.status_code == 204
    assert _operator_id(seeded, "رضا", "کاظمی") == operator_id


def test_operator_logs_in_with_the_login_the_admin_set(seeded):
    server = _admin_client(seeded)
    body = {"username": "reza", "password": "pw-456"}

    response = server.put("/operators/1/login", json=body)

    assert response.status_code == 204
    assert server.post("/login", json=body).json()["user"]["user_id"] == 1


def test_login_for_an_unknown_operator_is_a_400(seeded):
    body = {"username": "reza", "password": "pw-456"}

    response = _admin_client(seeded).put("/operators/999/login", json=body)

    assert response.status_code == 400
    assert "وجود ندارد" in response.json()["detail"]


def test_admin_sets_the_workstations_of_an_operator(seeded):
    station_id = _station_id(seeded, "برش")

    response = _admin_client(seeded).put(
        "/operators/1/workstations", json={"workstation_ids": [station_id]}
    )

    assert response.status_code == 204
    rows = seeded.execute("SELECT * FROM user_workstations").fetchall()
    assert [tuple(row) for row in rows] == [(1, station_id)]


def test_admin_reads_the_workstations_of_an_operator(seeded):
    station_id = _station_id(seeded, "برش")
    services.set_operator_workstations(seeded, 1, [station_id])

    response = _admin_client(seeded).get("/operators/1/workstations")

    assert response.status_code == 200
    assert response.json() == [{"workstation_id": station_id, "name": "برش"}]


def test_unknown_workstation_for_an_operator_is_a_400(seeded):
    response = _admin_client(seeded).put(
        "/operators/1/workstations", json={"workstation_ids": [999]}
    )

    assert response.status_code == 400
    assert "وجود ندارد" in response.json()["detail"]


# ---------------------------------------------------------------- parts


def test_parts_are_listed_as_json(seeded):
    response = _admin_client(seeded).get("/parts")

    assert response.status_code == 200
    assert response.json() == services.list_parts(seeded)


def test_opc_steps_of_a_part_are_listed(seeded):
    part_id = services.list_parts(seeded)[1]["part_id"]

    response = _admin_client(seeded).get(f"/parts/{part_id}/opc-steps")

    assert response.status_code == 200
    assert response.json() == services.list_opc_steps(seeded, part_id)


# ---------------------------------------------------------------- admin only

ADMIN_ENDPOINTS = [
    ("post", "/workstations"),
    ("put", "/workstations/1"),
    ("post", "/operators"),
    ("put", "/operators/1"),
    ("put", "/operators/1/login"),
    ("delete", "/operators/1/login"),
    ("get", "/operators/logins"),
    ("get", "/operators/1/workstations"),
    ("put", "/operators/1/workstations"),
    ("post", "/parts"),
    ("put", "/parts/1"),
    ("post", "/orders"),
    ("get", "/reports/completed-orders"),
    ("get", "/reports/multi-ordered-parts"),
    ("get", "/reports/in-progress-steps"),
    ("get", "/orders/1/trace"),
]


def _definitions(conn):
    return (
        services.list_workstations(conn),
        services.list_operators(conn),
        services.list_parts(conn),
        services.get_in_progress_steps(conn),
    )


@pytest.mark.parametrize(("method", "url"), ADMIN_ENDPOINTS)
def test_admin_endpoint_without_a_token_is_a_401(seeded, method, url):
    before = _definitions(seeded)

    response = _client(seeded).request(method, url)

    assert response.status_code == 401
    assert _definitions(seeded) == before


@pytest.mark.parametrize("role", ["operator", "customer"])
@pytest.mark.parametrize(("method", "url"), ADMIN_ENDPOINTS)
def test_admin_endpoint_as_a_non_admin_is_a_403(seeded, role, method, url):
    seeded.execute("UPDATE users SET role = ? WHERE user_id = 1", (role,))
    token = services.create_session(seeded, 1)
    before = _definitions(seeded)

    response = _client(seeded).request(method, url, headers=_bearer(token))

    assert response.status_code == 403
    assert "دسترسی" in response.json()["detail"]
    assert _definitions(seeded) == before


# ---------------------------------------------------------------- logged in only

LOGGED_IN_ENDPOINTS = [
    "/workstations",
    "/operators",
    "/parts",
    "/parts/1/opc-steps",
    "/parts/1/drawing",
]


@pytest.mark.parametrize("url", LOGGED_IN_ENDPOINTS)
def test_reading_definitions_without_a_token_is_a_401(seeded, url):
    response = _client(seeded).get(url)

    assert response.status_code == 401


@pytest.mark.parametrize("role", ["operator", "customer"])
@pytest.mark.parametrize("url", LOGGED_IN_ENDPOINTS)
def test_any_logged_in_role_may_read_definitions(seeded, tmp_path, role, url):
    (tmp_path / "body_polisher.pdf").write_bytes(PDF_BYTES)
    seeded.execute("UPDATE users SET role = ? WHERE user_id = 1", (role,))
    token = services.create_session(seeded, 1)

    response = _client(seeded, tmp_path).get(url, headers=_bearer(token))

    assert response.status_code == 200


# ---------------------------------------------------------------- orders


def test_order_is_created_and_waits_at_the_first_station(seeded):
    body = {"part_id": _part_id(seeded, "P-001"), "quantity": 5}

    response = _admin_client(seeded).post("/orders", json=body)

    assert response.status_code == 201
    order_id = response.json()["order_id"]
    assert _first_job(seeded, order_id)["quantity"] == 5


def test_order_time_can_be_given(seeded):
    body = {
        "part_id": _part_id(seeded, "P-001"),
        "quantity": 5,
        "ordered_at": ORDERED_AT,
    }

    order_id = _admin_client(seeded).post("/orders", json=body).json()["order_id"]

    row = seeded.execute(
        "SELECT ordered_at FROM production_orders WHERE order_id = ?", (order_id,)
    ).fetchone()
    assert row["ordered_at"] == ORDERED_AT


def test_order_for_an_unknown_part_is_a_400(seeded):
    response = _admin_client(seeded).post(
        "/orders", json={"part_id": 999, "quantity": 5}
    )

    assert response.status_code == 400


def test_order_quantity_above_the_limit_is_a_400(seeded):
    body = {
        "part_id": _part_id(seeded, "P-001"),
        "quantity": services.MAX_ORDER_QUANTITY + 1,
    }

    response = _admin_client(seeded).post("/orders", json=body)

    assert response.status_code == 400


def test_order_quantity_as_text_is_refused_with_422(seeded):
    body = {"part_id": _part_id(seeded, "P-001"), "quantity": "5"}

    response = _admin_client(seeded).post("/orders", json=body)

    assert response.status_code == 422
    assert services.list_active_steps(seeded, _station_id(seeded, "برش")) == []


# ---------------------------------------------------------------- active steps


def test_active_steps_of_a_station_are_listed(seeded):
    services.create_order(seeded, _part_id(seeded, "P-001"), 5, ORDERED_AT)
    station_id = _station_id(seeded, "برش")

    response = _admin_client(seeded).get(f"/workstations/{station_id}/active-steps")

    assert response.status_code == 200
    assert response.json() == services.list_active_steps(seeded, station_id)
    assert len(response.json()) == 1


# ---------------------------------------------------------------- complete step


def test_finishing_a_step_unlocks_the_next_station(seeded):
    order_id = services.create_order(seeded, _part_id(seeded, "P-001"), 5, ORDERED_AT)
    job = _first_job(seeded, order_id)

    response = _admin_client(seeded).post(
        f"/order-steps/{job['order_step_id']}/complete",
        json=_complete_body(seeded, job, output_qty=4),
    )

    assert response.status_code == 204
    cnc = services.list_active_steps(seeded, _station_id(seeded, "فرزکاری CNC"))
    assert [(r["order_id"], r["expected_input_qty"]) for r in cnc] == [(order_id, 4)]


def test_wrong_input_quantity_is_a_400_and_the_step_stays_active(seeded):
    order_id = services.create_order(seeded, _part_id(seeded, "P-001"), 5, ORDERED_AT)
    job = _first_job(seeded, order_id)

    response = _admin_client(seeded).post(
        f"/order-steps/{job['order_step_id']}/complete",
        json=_complete_body(seeded, job, input_qty=4),
    )

    assert response.status_code == 400
    assert _first_job(seeded, order_id)["order_step_id"] == job["order_step_id"]


def test_missing_operator_is_a_400_with_the_persian_message(seeded):
    order_id = services.create_order(seeded, _part_id(seeded, "P-001"), 5, ORDERED_AT)
    job = _first_job(seeded, order_id)

    response = _admin_client(seeded).post(
        f"/order-steps/{job['order_step_id']}/complete",
        json=_complete_body(seeded, job, operator_id=None),
    )

    assert response.status_code == 400
    assert "اپراتور" in response.json()["detail"]


def test_finishing_an_unknown_step_is_a_400(seeded):
    job = {"expected_input_qty": 5}

    response = _admin_client(seeded).post(
        "/order-steps/999/complete", json=_complete_body(seeded, job)
    )

    assert response.status_code == 400


def test_quantity_as_text_or_boolean_is_refused_with_422(seeded):
    order_id = services.create_order(seeded, _part_id(seeded, "P-001"), 5, ORDERED_AT)
    job = _first_job(seeded, order_id)
    url = f"/order-steps/{job['order_step_id']}/complete"

    client = _admin_client(seeded)

    as_text = client.post(url, json=_complete_body(seeded, job, output_qty="4"))
    as_bool = client.post(url, json=_complete_body(seeded, job, output_qty=True))

    assert (as_text.status_code, as_bool.status_code) == (422, 422)
    assert _first_job(seeded, order_id)["order_step_id"] == job["order_step_id"]


# ---------------------------------------------------------------- reports


def test_reports_are_empty_lists_without_orders(seeded):
    client = _admin_client(seeded)

    assert client.get("/reports/completed-orders").json() == []
    assert client.get("/reports/multi-ordered-parts").json() == []
    assert client.get("/reports/in-progress-steps").json() == []


def test_completed_orders_are_listed_with_the_delivered_quantity(seeded):
    seed.populate_sample_orders(seeded)

    response = _admin_client(seeded).get("/reports/completed-orders")

    assert response.status_code == 200
    assert response.json() == services.get_completed_orders(seeded)
    assert [row["delivered_qty"] for row in response.json()] == [18]


def test_multi_ordered_parts_are_listed(seeded):
    seed.populate_sample_orders(seeded)

    response = _admin_client(seeded).get("/reports/multi-ordered-parts")

    assert response.status_code == 200
    rows = response.json()
    assert [(r["code"], r["order_count"], r["total_quantity"]) for r in rows] == [
        ("P-001", 2, 30)
    ]


def test_in_progress_steps_are_listed(seeded):
    seed.populate_sample_orders(seeded)

    response = _admin_client(seeded).get("/reports/in-progress-steps")

    assert response.status_code == 200
    assert response.json() == services.get_in_progress_steps(seeded)
    assert len(response.json()) == 2


def test_order_trace_lists_every_step_of_the_order(seeded):
    seed.populate_sample_orders(seeded)
    order_id = services.get_completed_orders(seeded)[0]["order_id"]

    response = _admin_client(seeded).get(f"/orders/{order_id}/trace")

    assert response.status_code == 200
    assert response.json() == services.get_order_trace(seeded, order_id)
    assert [row["scrap_qty"] for row in response.json()] == [0, 1, 0, 1]


def test_trace_of_an_unknown_order_is_a_400(seeded):
    response = _admin_client(seeded).get("/orders/999/trace")

    assert response.status_code == 400
    assert "وجود ندارد" in response.json()["detail"]


# ---------------------------------------------------------------- drawings: upload


def test_part_is_created_with_its_plan_and_the_pdf_is_copied(seeded, tmp_path):
    response = _admin_client(seeded, tmp_path).post(
        "/parts", data=_new_part_form(seeded), files=_pdf_file()
    )

    assert response.status_code == 201
    part_id = response.json()["part_id"]
    saved = next(p for p in services.list_parts(seeded) if p["part_id"] == part_id)
    assert (saved["code"], saved["drawing_pdf_path"]) == ("P-003", "roller.pdf")
    assert (tmp_path / "roller.pdf").read_bytes() == PDF_BYTES
    assert len(services.list_opc_steps(seeded, part_id)) == 1


def test_a_path_in_the_uploaded_file_name_is_reduced_to_the_name(seeded, tmp_path):
    response = _admin_client(seeded, tmp_path).post(
        "/parts", data=_new_part_form(seeded), files=_pdf_file("some/folder/roller.pdf")
    )

    assert response.status_code == 201
    assert [path.name for path in tmp_path.iterdir()] == ["roller.pdf"]


def test_plan_that_is_not_json_is_refused_with_422(seeded, tmp_path):
    parts_before = services.list_parts(seeded)

    response = _admin_client(seeded, tmp_path).post(
        "/parts", data=_new_part_form(seeded, steps="not json"), files=_pdf_file()
    )

    assert response.status_code == 422
    assert services.list_parts(seeded) == parts_before
    assert list(tmp_path.iterdir()) == []


def test_plan_step_number_as_text_is_refused_with_422(seeded, tmp_path):
    steps = json.dumps(
        [
            {
                "step_no": "1",
                "workstation_id": _station_id(seeded, "برش"),
                "parent_step_no": None,
                "description": "برش ورق",
            }
        ]
    )

    response = _admin_client(seeded, tmp_path).post(
        "/parts", data=_new_part_form(seeded, steps=steps), files=_pdf_file()
    )

    assert response.status_code == 422
    assert list(tmp_path.iterdir()) == []


def test_a_file_that_is_not_a_pdf_is_a_400_and_nothing_is_saved(seeded, tmp_path):
    parts_before = services.list_parts(seeded)

    response = _admin_client(seeded, tmp_path).post(
        "/parts", data=_new_part_form(seeded), files=_pdf_file("roller.txt")
    )

    assert response.status_code == 400
    assert services.list_parts(seeded) == parts_before
    assert list(tmp_path.iterdir()) == []


def test_a_drawing_name_already_in_the_folder_is_a_400_and_is_not_overwritten(
    seeded, tmp_path
):
    (tmp_path / "roller.pdf").write_bytes(b"old")
    parts_before = services.list_parts(seeded)

    response = _admin_client(seeded, tmp_path).post(
        "/parts", data=_new_part_form(seeded), files=_pdf_file()
    )

    assert response.status_code == 400
    assert services.list_parts(seeded) == parts_before
    assert (tmp_path / "roller.pdf").read_bytes() == b"old"


def test_part_is_edited_without_a_new_file_and_keeps_its_drawing(seeded, tmp_path):
    part_id = _part_id(seeded, "P-001")

    response = _admin_client(seeded, tmp_path).put(
        f"/parts/{part_id}", data={"code": "P-001", "name": "نام تازه"}
    )

    assert response.status_code == 204
    saved = next(p for p in services.list_parts(seeded) if p["part_id"] == part_id)
    assert (saved["name"], saved["drawing_pdf_path"]) == (
        "نام تازه",
        "body_polisher.pdf",
    )
    assert list(tmp_path.iterdir()) == []


def test_part_drawing_is_replaced_by_a_new_file(seeded, tmp_path):
    part_id = _part_id(seeded, "P-001")

    response = _admin_client(seeded, tmp_path).put(
        f"/parts/{part_id}",
        data={"code": "P-001", "name": "بدنه"},
        files=_pdf_file("replacement.pdf"),
    )

    assert response.status_code == 204
    saved = next(p for p in services.list_parts(seeded) if p["part_id"] == part_id)
    assert saved["drawing_pdf_path"] == "replacement.pdf"
    assert (tmp_path / "replacement.pdf").read_bytes() == PDF_BYTES


def test_editing_an_unknown_part_is_a_400(seeded, tmp_path):
    response = _admin_client(seeded, tmp_path).put(
        "/parts/999", data={"code": "P-999", "name": "نام"}
    )

    assert response.status_code == 400


# ---------------------------------------------------------------- drawings: download


def test_saved_drawing_of_a_part_is_downloaded(seeded, tmp_path):
    (tmp_path / "body_polisher.pdf").write_bytes(PDF_BYTES)
    part_id = _part_id(seeded, "P-001")

    response = _admin_client(seeded, tmp_path).get(f"/parts/{part_id}/drawing")

    assert response.status_code == 200
    assert response.content == PDF_BYTES
    assert response.headers["content-type"] == "application/pdf"


def test_missing_drawing_file_of_a_part_is_a_400(seeded, tmp_path):
    part_id = _part_id(seeded, "P-001")

    response = _admin_client(seeded, tmp_path).get(f"/parts/{part_id}/drawing")

    assert response.status_code == 400
    assert "پیدا نشد" in response.json()["detail"]


def test_drawing_of_an_unknown_part_is_a_400(seeded, tmp_path):
    response = _admin_client(seeded, tmp_path).get("/parts/999/drawing")

    assert response.status_code == 400


def test_drawing_of_a_job_is_downloaded(seeded, tmp_path):
    (tmp_path / "body_polisher.pdf").write_bytes(PDF_BYTES)
    order_id = services.create_order(seeded, _part_id(seeded, "P-001"), 5, ORDERED_AT)
    job = _first_job(seeded, order_id)

    response = _admin_client(seeded, tmp_path).get(
        f"/order-steps/{job['order_step_id']}/drawing"
    )

    assert response.status_code == 200
    assert response.content == PDF_BYTES


def test_drawing_of_an_unknown_job_is_a_400(seeded, tmp_path):
    response = _admin_client(seeded, tmp_path).get("/order-steps/999/drawing")

    assert response.status_code == 400


# ---------------------------------------------------------------- errors


def test_validation_error_becomes_a_400_with_its_persian_message(seeded, monkeypatch):
    def failing(conn, user):
        raise services.ValidationError("پیام آزمایشی")

    monkeypatch.setattr(services, "list_allowed_workstations", failing)

    response = _admin_client(seeded).get("/workstations")

    assert response.status_code == 400
    assert response.json() == {"detail": "پیام آزمایشی"}


# ---------------------------------------------------------------- station access


def _operator_client(conn, *stations, drawings_dir=UNUSED_DRAWINGS_DIR):
    """A client logged in as operator 1, allowed at the named stations."""
    ids = [_station_id(conn, name) for name in stations]
    services.set_operator_workstations(conn, 1, ids)
    server = _client(conn, drawings_dir)
    server.headers.update(_bearer(services.create_session(conn, 1)))
    return server


def _new_job(conn):
    order_id = services.create_order(conn, _part_id(conn, "P-001"), 5, ORDERED_AT)
    return _first_job(conn, order_id)


@pytest.mark.parametrize(
    ("method", "url"),
    [
        ("get", "/workstations/1/active-steps"),
        ("get", "/order-steps/1/drawing"),
        ("post", "/order-steps/1/complete"),
    ],
)
def test_job_endpoint_without_a_token_is_a_401(seeded, method, url):
    assert _client(seeded).request(method, url).status_code == 401


def test_operator_sees_and_finishes_jobs_of_an_allowed_station(seeded, tmp_path):
    (tmp_path / "body_polisher.pdf").write_bytes(PDF_BYTES)
    job = _new_job(seeded)
    server = _operator_client(seeded, "برش", drawings_dir=tmp_path)
    url = f"/order-steps/{job['order_step_id']}"

    jobs = server.get(f"/workstations/{_station_id(seeded, 'برش')}/active-steps")
    drawing = server.get(f"{url}/drawing")
    done = server.post(
        f"{url}/complete", json=_complete_body(seeded, job, operator_id=1)
    )

    assert (jobs.status_code, drawing.status_code, done.status_code) == (200, 200, 204)


def test_operator_is_refused_at_another_station(seeded):
    job = _new_job(seeded)
    server = _operator_client(seeded, "پولیش")
    url = f"/order-steps/{job['order_step_id']}"

    responses = [
        server.get(f"/workstations/{_station_id(seeded, 'برش')}/active-steps"),
        server.get(f"{url}/drawing"),
        server.post(f"{url}/complete", json=_complete_body(seeded, job, operator_id=1)),
    ]

    assert [r.status_code for r in responses] == [403, 403, 403]
    assert _new_job_is_active(seeded, job)


def _new_job_is_active(conn, job):
    return _first_job(conn, job["order_id"])["order_step_id"] == job["order_step_id"]


def test_operator_cannot_record_in_another_name(seeded):
    job = _new_job(seeded)
    server = _operator_client(seeded, "برش")

    response = server.post(
        f"/order-steps/{job['order_step_id']}/complete",
        json=_complete_body(seeded, job, operator_id=2),
    )

    assert response.status_code == 403
    assert "نام خودتان" in response.json()["detail"]
    assert _new_job_is_active(seeded, job)


def test_admin_records_for_an_operator_without_that_station(seeded):
    job = _new_job(seeded)

    response = _admin_client(seeded).post(
        f"/order-steps/{job['order_step_id']}/complete",
        json=_complete_body(seeded, job, operator_id=2),
    )

    assert response.status_code == 204


def test_customer_has_no_station_access(seeded):
    server = _operator_client(seeded, "برش")
    seeded.execute("UPDATE users SET role = 'customer' WHERE user_id = 1")

    response = server.get(f"/workstations/{_station_id(seeded, 'برش')}/active-steps")

    assert response.status_code == 403


def test_operator_lists_only_the_allowed_workstations(seeded):
    server = _operator_client(seeded, "برش")

    response = server.get("/workstations")

    assert [w["name"] for w in response.json()] == ["برش"]
