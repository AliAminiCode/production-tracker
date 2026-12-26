"""Tests of HttpClient: it mirrors LocalClient over HTTP.

Covers the method signatures, that every read equals LocalClient's answer on the
same database, that writes reach the database through the API, that drawings are
downloaded and uploaded under their original file names, that HTTP 400, 401
and 403 become ValidationError or its subclasses, that logout forgets the token and
that any other error status is not hidden. The API runs in
memory through FastAPI's TestClient, which is itself an httpx2 client, so no server
and no network are needed. The server's drawings folder is tmp_path/"drawings";
files a user "picks" are made in tmp_path/"incoming".
"""

import inspect

import httpx2
import pytest
from fastapi.testclient import TestClient

from production_tracker import api, client, http_client, seed, services
from production_tracker.http_client import HttpClient

ORDERED_AT = "2026-11-07 08:00:00"
# The first step runs from 09:00 to 10:00, after the order time above.
STEP_START = "2026-11-07 09:00:00"
STEP_END = "2026-11-07 10:00:00"
PDF_BYTES = b"%PDF-1.4 test"
# Only HttpClient has them: LocalClient has no accounts, token or downloads
HTTP_ONLY = {
    "close",
    "login",
    "logout",
    "list_operator_logins",
    "list_operator_workstations",
    "remove_operator_login",
    "set_operator_login",
    "set_operator_workstations",
}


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


def _drawings(tmp_path):
    folder = tmp_path / "drawings"
    folder.mkdir(exist_ok=True)
    return folder


def _clients(conn, tmp_path):
    """The same database behind an HttpClient (through the API) and a LocalClient."""
    shared = _SharedConnection(conn)
    drawings = _drawings(tmp_path)
    http = TestClient(api.create_app(lambda: shared, drawings))
    return HttpClient(http), client.LocalClient(conn, drawings)


def _public_methods(cls):
    return [
        name
        for name, _ in inspect.getmembers(cls, inspect.isfunction)
        if not name.startswith("_") and name not in HTTP_ONLY
    ]


def _parameters(function):
    return [name for name in inspect.signature(function).parameters if name != "self"]


@pytest.mark.parametrize("name", _public_methods(HttpClient))
def test_method_has_the_parameters_of_the_local_client_method(name):
    http_method = getattr(HttpClient, name)

    assert _parameters(http_method) == _parameters(getattr(client.LocalClient, name))


def test_every_local_client_method_exists_on_the_http_client():
    assert _public_methods(client.LocalClient) == [
        name for name in _public_methods(HttpClient)
    ]


def test_validation_error_is_the_error_the_local_client_raises():
    assert http_client.ValidationError is client.ValidationError


# ---------------------------------------------------------------- login


def _server_with_admin(conn, tmp_path):
    """An HttpClient and the TestClient under it, so a test can see what it sends."""
    services.create_admin(conn, "علی", "مدیر", "admin", "pw-123")
    shared = _SharedConnection(conn)
    server = TestClient(api.create_app(lambda: shared, _drawings(tmp_path)))
    return HttpClient(server), server


def test_after_login_every_request_carries_the_token(seeded, tmp_path):
    http, server = _server_with_admin(seeded, tmp_path)

    user = http.login("admin", "pw-123")

    # /me answers only to a valid token, so its answer proves the header was sent
    assert server.get("/me").json() == user


def test_wrong_password_is_a_validation_error_and_no_token_is_kept(seeded, tmp_path):
    http, server = _server_with_admin(seeded, tmp_path)

    with pytest.raises(client.ValidationError, match="رمز عبور"):
        http.login("admin", "wrong")

    assert "Authorization" not in server.headers


# ---------------------------------------------------------------- session and access


def test_request_without_login_is_a_session_error(seeded, tmp_path):
    http, _server = _server_with_admin(seeded, tmp_path)

    with pytest.raises(http_client.SessionError, match="نشست"):
        http.list_workstations()


def test_refused_role_is_a_permission_error(seeded, tmp_path):
    http, _server = _server_with_admin(seeded, tmp_path)
    services.set_operator_login(seeded, 1, "reza", "pw-456")
    http.login("reza", "pw-456")

    with pytest.raises(http_client.PermissionDeniedError, match="دسترسی"):
        http.create_workstation("لیزر")


def test_logout_ends_the_session_and_forgets_the_token(seeded, tmp_path):
    http, server = _server_with_admin(seeded, tmp_path)
    http.login("admin", "pw-123")
    token = server.headers["Authorization"].removeprefix("Bearer ")

    http.logout()

    assert "Authorization" not in server.headers
    with pytest.raises(services.ValidationError):
        services.get_session_user(seeded, token)


def test_logout_without_login_is_harmless(seeded, tmp_path):
    http, _server = _server_with_admin(seeded, tmp_path)

    http.logout()


def test_token_is_forgotten_even_if_the_server_fails():
    def server_error(request):
        return httpx2.Response(500)

    server = httpx2.Client(
        transport=httpx2.MockTransport(server_error), base_url="http://server"
    )
    server.headers["Authorization"] = "Bearer abc"

    with pytest.raises(httpx2.HTTPStatusError):
        HttpClient(server).logout()

    assert "Authorization" not in server.headers


def _login_admin(conn, http):
    services.create_admin(conn, "علی", "مدیر", "admin", "pw-123")
    http.login("admin", "pw-123")


# ---------------------------------------------------------------- operator login


def test_operator_logs_in_with_the_login_set_through_the_api(seeded, tmp_path):
    http, _server = _server_with_admin(seeded, tmp_path)
    http.login("admin", "pw-123")

    http.set_operator_login(1, "reza", "pw-456")

    assert services.authenticate(seeded, "reza", "pw-456")["user_id"] == 1


def test_taken_username_is_a_validation_error(seeded, tmp_path):
    http, _server = _server_with_admin(seeded, tmp_path)
    http.login("admin", "pw-123")

    with pytest.raises(client.ValidationError, match="قبلاً ثبت شده"):
        http.set_operator_login(1, "admin", "pw-456")


def test_operator_is_created_with_a_login_then_loses_it(seeded, tmp_path):
    http, _server = _server_with_admin(seeded, tmp_path)
    http.login("admin", "pw-123")

    operator_id = http.create_operator("یاسر", "کاظمی", "yaser", "pw-456")
    assert http.list_operator_logins() == [
        {"user_id": operator_id, "username": "yaser"}
    ]

    http.remove_operator_login(operator_id)
    assert http.list_operator_logins() == []


def test_operator_workstations_are_saved_and_read_through_the_api(seeded, tmp_path):
    http, _server = _server_with_admin(seeded, tmp_path)
    http.login("admin", "pw-123")

    http.set_operator_workstations(1, [1, 3])

    assert http.list_operator_workstations(1) == (
        services.list_operator_workstations(seeded, 1)
    )
    assert {w["workstation_id"] for w in http.list_operator_workstations(1)} == {1, 3}


def test_operator_is_created_with_workstations_through_the_api(seeded, tmp_path):
    http, _server = _server_with_admin(seeded, tmp_path)
    http.login("admin", "pw-123")

    operator_id = http.create_operator("یاسر", "کاظمی", "yaser", "pw-456", [1, 3])

    rows = services.list_operator_workstations(seeded, operator_id)
    assert {row["workstation_id"] for row in rows} == {1, 3}


# ---------------------------------------------------------------- reads

# Each read asks the client itself for the ids it needs, so one callable serves both.
READS = {
    "list_workstations": lambda api: api.list_workstations(),
    "list_operators": lambda api: api.list_operators(),
    "list_parts": lambda api: api.list_parts(),
    "list_opc_steps": lambda api: api.list_opc_steps(api.list_parts()[0]["part_id"]),
    "list_active_steps": lambda api: api.list_active_steps(
        api.list_workstations()[0]["workstation_id"]
    ),
    "get_completed_orders": lambda api: api.get_completed_orders(),
    "get_multi_ordered_parts": lambda api: api.get_multi_ordered_parts(),
    "get_order_trace": lambda api: api.get_order_trace(
        api.get_completed_orders()[0]["order_id"]
    ),
    "get_in_progress_steps": lambda api: api.get_in_progress_steps(),
}


@pytest.mark.parametrize("read", READS.values(), ids=READS.keys())
def test_answer_equals_the_local_clients_answer(seeded, tmp_path, read):
    seed.populate_sample_orders(seeded)
    http, local = _clients(seeded, tmp_path)
    _login_admin(seeded, http)

    expected = read(local)

    assert expected  # an empty list would make the comparison prove nothing
    assert read(http) == expected


def test_unknown_order_is_a_validation_error_with_its_persian_message(seeded, tmp_path):
    http, _local = _clients(seeded, tmp_path)
    _login_admin(seeded, http)

    with pytest.raises(client.ValidationError, match="وجود ندارد"):
        http.get_order_trace(999)


def test_other_error_status_is_not_hidden():
    def server_error(request):
        return httpx2.Response(500)

    http = httpx2.Client(
        transport=httpx2.MockTransport(server_error), base_url="http://server"
    )

    with pytest.raises(httpx2.HTTPStatusError):
        HttpClient(http).list_parts()


# ---------------------------------------------------------------- writes


def _station_names(local):
    return {w["workstation_id"]: w["name"] for w in local.list_workstations()}


def _job_of(local, order_id):
    """The one active job of an order, found through the stations like the UI does."""
    for station in local.list_workstations():
        for row in local.list_active_steps(station["workstation_id"]):
            if row["order_id"] == order_id:
                return row
    raise AssertionError(f"order {order_id} has no active job")


def test_workstation_is_created_and_renamed_through_the_api(seeded, tmp_path):
    http, local = _clients(seeded, tmp_path)
    _login_admin(seeded, http)

    station_id = http.create_workstation("لیزر")
    assert _station_names(local)[station_id] == "لیزر"

    http.update_workstation(station_id, "لیزر برش")
    assert _station_names(local)[station_id] == "لیزر برش"


def test_duplicate_workstation_is_a_validation_error(seeded, tmp_path):
    http, local = _clients(seeded, tmp_path)
    _login_admin(seeded, http)
    before = local.list_workstations()

    with pytest.raises(client.ValidationError, match="قبلاً ثبت شده"):
        http.create_workstation("برش")

    assert local.list_workstations() == before


def test_operator_is_created_and_renamed_through_the_api(seeded, tmp_path):
    http, local = _clients(seeded, tmp_path)
    _login_admin(seeded, http)

    operator_id = http.create_operator("یاسر", "کاظمی")
    http.update_operator(operator_id, "یاسر", "نوری")

    saved = next(op for op in local.list_operators() if op["user_id"] == operator_id)
    assert (saved["first_name"], saved["last_name"]) == ("یاسر", "نوری")


def test_order_is_created_and_waits_at_its_first_station(seeded, tmp_path):
    http, local = _clients(seeded, tmp_path)
    _login_admin(seeded, http)
    part_id = local.list_parts()[0]["part_id"]

    order_id = http.create_order(part_id, 5, ORDERED_AT)

    job = _job_of(local, order_id)
    assert (job["step_no"], job["quantity"]) == (1, 5)


def test_order_without_a_time_uses_the_server_time(seeded, tmp_path):
    http, local = _clients(seeded, tmp_path)
    _login_admin(seeded, http)

    order_id = http.create_order(local.list_parts()[0]["part_id"], 5)

    assert _job_of(local, order_id)["order_id"] == order_id


def test_order_for_an_unknown_part_is_a_validation_error(seeded, tmp_path):
    http, _local = _clients(seeded, tmp_path)
    _login_admin(seeded, http)

    with pytest.raises(client.ValidationError):
        http.create_order(999, 5)


def test_quantity_of_the_wrong_type_is_refused_by_the_api_not_hidden(seeded, tmp_path):
    http, local = _clients(seeded, tmp_path)
    _login_admin(seeded, http)
    part_id = local.list_parts()[0]["part_id"]

    with pytest.raises(httpx2.HTTPStatusError) as error:
        http.create_order(part_id, "5")

    assert error.value.response.status_code == 422


def test_finishing_a_step_unlocks_the_next_one(seeded, tmp_path):
    http, local = _clients(seeded, tmp_path)
    _login_admin(seeded, http)
    order_id = http.create_order(local.list_parts()[0]["part_id"], 5, ORDERED_AT)
    job = _job_of(local, order_id)
    operator_id = local.list_operators()[0]["user_id"]

    http.complete_step(job["order_step_id"], 5, 4, STEP_START, STEP_END, operator_id)

    next_job = _job_of(local, order_id)
    assert (next_job["step_no"], next_job["expected_input_qty"]) == (2, 4)


def test_wrong_input_quantity_is_a_validation_error_and_the_step_stays_active(
    seeded, tmp_path
):
    http, local = _clients(seeded, tmp_path)
    _login_admin(seeded, http)
    order_id = http.create_order(local.list_parts()[0]["part_id"], 5, ORDERED_AT)
    job = _job_of(local, order_id)
    operator_id = local.list_operators()[0]["user_id"]

    with pytest.raises(client.ValidationError):
        http.complete_step(
            job["order_step_id"], 4, 4, STEP_START, STEP_END, operator_id
        )

    assert _job_of(local, order_id)["order_step_id"] == job["order_step_id"]


def test_missing_operator_is_a_validation_error(seeded, tmp_path):
    http, local = _clients(seeded, tmp_path)
    _login_admin(seeded, http)
    order_id = http.create_order(local.list_parts()[0]["part_id"], 5, ORDERED_AT)
    job = _job_of(local, order_id)

    with pytest.raises(client.ValidationError, match="اپراتور"):
        http.complete_step(job["order_step_id"], 5, 5, STEP_START, STEP_END, None)


# ---------------------------------------------------------------- drawings


def _picked(tmp_path, name="roller.pdf", content=PDF_BYTES):
    """A PDF the user picked: a real file outside the server's drawings folder."""
    folder = tmp_path / "incoming"
    folder.mkdir(exist_ok=True)
    path = folder / name
    path.write_bytes(content)
    return str(path)


def _plan(local):
    cut = next(w for w in local.list_workstations() if w["name"] == "برش")
    return [
        {
            "step_no": 1,
            "workstation_id": cut["workstation_id"],
            "parent_step_no": None,
            "description": "برش ورق",
        }
    ]


def _saved_part(local, code):
    return next(p for p in local.list_parts() if p["code"] == code)


def test_part_drawing_is_downloaded_under_its_name_with_its_bytes(seeded, tmp_path):
    http, local = _clients(seeded, tmp_path)
    _login_admin(seeded, http)
    (_drawings(tmp_path) / "body_polisher.pdf").write_bytes(PDF_BYTES)
    part_id = _saved_part(local, "P-001")["part_id"]

    path = http.get_part_drawing_path(part_id)

    assert (path.name, path.read_bytes()) == ("body_polisher.pdf", PDF_BYTES)
    http.close()


def test_job_drawing_is_downloaded(seeded, tmp_path):
    http, local = _clients(seeded, tmp_path)
    _login_admin(seeded, http)
    (_drawings(tmp_path) / "body_polisher.pdf").write_bytes(PDF_BYTES)
    order_id = local.create_order(local.list_parts()[0]["part_id"], 5, ORDERED_AT)
    job = _job_of(local, order_id)

    path = http.get_drawing_path(job["order_step_id"])

    assert (path.name, path.read_bytes()) == ("body_polisher.pdf", PDF_BYTES)
    http.close()


def test_every_download_gets_its_own_folder(seeded, tmp_path):
    http, local = _clients(seeded, tmp_path)
    _login_admin(seeded, http)
    (_drawings(tmp_path) / "body_polisher.pdf").write_bytes(PDF_BYTES)
    part_id = _saved_part(local, "P-001")["part_id"]

    first = http.get_part_drawing_path(part_id)
    second = http.get_part_drawing_path(part_id)

    assert first != second
    assert first.is_file() and second.is_file()
    http.close()


def test_close_removes_the_downloaded_files(seeded, tmp_path):
    http, local = _clients(seeded, tmp_path)
    _login_admin(seeded, http)
    (_drawings(tmp_path) / "body_polisher.pdf").write_bytes(PDF_BYTES)
    path = http.get_part_drawing_path(_saved_part(local, "P-001")["part_id"])

    http.close()

    assert not path.exists()


def test_close_without_a_download_is_harmless(seeded, tmp_path):
    http, _local = _clients(seeded, tmp_path)

    http.close()


def test_missing_drawing_file_is_a_validation_error(seeded, tmp_path):
    http, local = _clients(seeded, tmp_path)
    _login_admin(seeded, http)

    with pytest.raises(client.ValidationError, match="پیدا نشد"):
        http.get_part_drawing_path(_saved_part(local, "P-001")["part_id"])


def test_drawing_of_an_unknown_part_is_a_validation_error(seeded, tmp_path):
    http, _local = _clients(seeded, tmp_path)
    _login_admin(seeded, http)

    with pytest.raises(client.ValidationError, match="وجود ندارد"):
        http.get_part_drawing_path(999)


def test_part_is_created_with_its_plan_and_the_pdf_is_copied(seeded, tmp_path):
    http, local = _clients(seeded, tmp_path)
    _login_admin(seeded, http)

    part_id = http.create_part_with_plan(
        "P-003", "دسته‌ی نورد", _picked(tmp_path), _plan(local)
    )

    saved = _saved_part(local, "P-003")
    assert (saved["part_id"], saved["drawing_pdf_path"]) == (part_id, "roller.pdf")
    assert (_drawings(tmp_path) / "roller.pdf").read_bytes() == PDF_BYTES
    assert len(local.list_opc_steps(part_id)) == 1


def test_uploaded_drawing_with_a_persian_name_comes_back_under_that_name(
    seeded, tmp_path
):
    http, local = _clients(seeded, tmp_path)
    _login_admin(seeded, http)
    part_id = http.create_part_with_plan(
        "P-003", "دسته‌ی نورد", _picked(tmp_path, "نقشه.pdf"), _plan(local)
    )

    path = http.get_part_drawing_path(part_id)

    assert (path.name, path.read_bytes()) == ("نقشه.pdf", PDF_BYTES)
    http.close()


def test_file_that_is_not_a_pdf_is_a_validation_error_and_nothing_is_saved(
    seeded, tmp_path
):
    http, local = _clients(seeded, tmp_path)
    _login_admin(seeded, http)
    parts_before = local.list_parts()

    with pytest.raises(client.ValidationError, match="PDF"):
        http.create_part_with_plan(
            "P-003", "دسته", _picked(tmp_path, "roller.txt"), _plan(local)
        )

    assert local.list_parts() == parts_before
    assert list(_drawings(tmp_path).iterdir()) == []


def test_drawing_name_already_in_the_folder_is_rejected_and_not_overwritten(
    seeded, tmp_path
):
    http, local = _clients(seeded, tmp_path)
    _login_admin(seeded, http)
    (_drawings(tmp_path) / "roller.pdf").write_bytes(b"old")
    parts_before = local.list_parts()

    with pytest.raises(client.ValidationError):
        http.create_part_with_plan("P-003", "دسته", _picked(tmp_path), _plan(local))

    assert local.list_parts() == parts_before
    assert (_drawings(tmp_path) / "roller.pdf").read_bytes() == b"old"


def test_picked_file_that_does_not_exist_is_a_validation_error(seeded, tmp_path):
    http, local = _clients(seeded, tmp_path)
    _login_admin(seeded, http)
    parts_before = local.list_parts()

    with pytest.raises(client.ValidationError, match="پیدا نشد"):
        http.create_part_with_plan(
            "P-003", "دسته", str(tmp_path / "missing.pdf"), _plan(local)
        )

    assert local.list_parts() == parts_before


def test_part_is_edited_without_a_file_and_keeps_its_drawing(seeded, tmp_path):
    http, local = _clients(seeded, tmp_path)
    _login_admin(seeded, http)
    part_id = _saved_part(local, "P-001")["part_id"]

    http.update_part(part_id, "P-001", "نام تازه")

    saved = _saved_part(local, "P-001")
    assert (saved["name"], saved["drawing_pdf_path"]) == (
        "نام تازه",
        "body_polisher.pdf",
    )


def test_part_drawing_is_replaced_by_a_picked_file(seeded, tmp_path):
    http, local = _clients(seeded, tmp_path)
    _login_admin(seeded, http)
    part_id = _saved_part(local, "P-001")["part_id"]

    http.update_part(part_id, "P-001", "بدنه", _picked(tmp_path, "replacement.pdf"))

    assert _saved_part(local, "P-001")["drawing_pdf_path"] == "replacement.pdf"
    assert (_drawings(tmp_path) / "replacement.pdf").read_bytes() == PDF_BYTES


def test_editing_an_unknown_part_is_a_validation_error(seeded, tmp_path):
    http, _local = _clients(seeded, tmp_path)
    _login_admin(seeded, http)

    with pytest.raises(client.ValidationError):
        http.update_part(999, "P-999", "نام")
