"""Tests of HttpClient (every method without a PDF): it mirrors LocalClient over HTTP.

Covers the method signatures, that every read equals LocalClient's answer on the
same database, that writes reach the database through the API, that HTTP 400
becomes ValidationError and that any other error status is not hidden. The API
runs in memory through FastAPI's TestClient, which is itself an httpx2 client, so
no server and no network are needed.
"""

import inspect

import httpx2
import pytest
from fastapi.testclient import TestClient

from production_tracker import api, client, http_client, seed
from production_tracker.http_client import HttpClient

ORDERED_AT = "2026-11-07 08:00:00"
# The first step runs from 09:00 to 10:00, after the order time above.
STEP_START = "2026-11-07 09:00:00"
STEP_END = "2026-11-07 10:00:00"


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


def _clients(conn, tmp_path):
    """The same database behind an HttpClient (through the API) and a LocalClient."""
    shared = _SharedConnection(conn)
    http = TestClient(api.create_app(lambda: shared, tmp_path))
    return HttpClient(http), client.LocalClient(conn, tmp_path)


def _public_methods(cls):
    return [
        name
        for name, _ in inspect.getmembers(cls, inspect.isfunction)
        if not name.startswith("_")
    ]


def _parameters(function):
    return [name for name in inspect.signature(function).parameters if name != "self"]


@pytest.mark.parametrize("name", _public_methods(HttpClient))
def test_method_has_the_parameters_of_the_local_client_method(name):
    http_method = getattr(HttpClient, name)

    assert _parameters(http_method) == _parameters(getattr(client.LocalClient, name))


def test_validation_error_is_the_error_the_local_client_raises():
    assert http_client.ValidationError is client.ValidationError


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

    expected = read(local)

    assert expected  # an empty list would make the comparison prove nothing
    assert read(http) == expected


def test_unknown_order_is_a_validation_error_with_its_persian_message(seeded, tmp_path):
    http, _local = _clients(seeded, tmp_path)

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

    station_id = http.create_workstation("لیزر")
    assert _station_names(local)[station_id] == "لیزر"

    http.update_workstation(station_id, "لیزر برش")
    assert _station_names(local)[station_id] == "لیزر برش"


def test_duplicate_workstation_is_a_validation_error(seeded, tmp_path):
    http, local = _clients(seeded, tmp_path)
    before = local.list_workstations()

    with pytest.raises(client.ValidationError, match="قبلاً ثبت شده"):
        http.create_workstation("برش")

    assert local.list_workstations() == before


def test_operator_is_created_and_renamed_through_the_api(seeded, tmp_path):
    http, local = _clients(seeded, tmp_path)

    operator_id = http.create_operator("یاسر", "کاظمی")
    http.update_operator(operator_id, "یاسر", "نوری")

    saved = next(
        op for op in local.list_operators() if op["operator_id"] == operator_id
    )
    assert (saved["first_name"], saved["last_name"]) == ("یاسر", "نوری")


def test_order_is_created_and_waits_at_its_first_station(seeded, tmp_path):
    http, local = _clients(seeded, tmp_path)
    part_id = local.list_parts()[0]["part_id"]

    order_id = http.create_order(part_id, 5, ORDERED_AT)

    job = _job_of(local, order_id)
    assert (job["step_no"], job["quantity"]) == (1, 5)


def test_order_without_a_time_uses_the_server_time(seeded, tmp_path):
    http, local = _clients(seeded, tmp_path)

    order_id = http.create_order(local.list_parts()[0]["part_id"], 5)

    assert _job_of(local, order_id)["order_id"] == order_id


def test_order_for_an_unknown_part_is_a_validation_error(seeded, tmp_path):
    http, _local = _clients(seeded, tmp_path)

    with pytest.raises(client.ValidationError):
        http.create_order(999, 5)


def test_quantity_of_the_wrong_type_is_refused_by_the_api_not_hidden(seeded, tmp_path):
    http, local = _clients(seeded, tmp_path)
    part_id = local.list_parts()[0]["part_id"]

    with pytest.raises(httpx2.HTTPStatusError):
        http.create_order(part_id, "5")


def test_finishing_a_step_unlocks_the_next_one(seeded, tmp_path):
    http, local = _clients(seeded, tmp_path)
    order_id = http.create_order(local.list_parts()[0]["part_id"], 5, ORDERED_AT)
    job = _job_of(local, order_id)
    operator_id = local.list_operators()[0]["operator_id"]

    http.complete_step(job["order_step_id"], 5, 4, STEP_START, STEP_END, operator_id)

    next_job = _job_of(local, order_id)
    assert (next_job["step_no"], next_job["expected_input_qty"]) == (2, 4)


def test_wrong_input_quantity_is_a_validation_error_and_the_step_stays_active(
    seeded, tmp_path
):
    http, local = _clients(seeded, tmp_path)
    order_id = http.create_order(local.list_parts()[0]["part_id"], 5, ORDERED_AT)
    job = _job_of(local, order_id)
    operator_id = local.list_operators()[0]["operator_id"]

    with pytest.raises(client.ValidationError):
        http.complete_step(
            job["order_step_id"], 4, 4, STEP_START, STEP_END, operator_id
        )

    assert _job_of(local, order_id)["order_step_id"] == job["order_step_id"]


def test_missing_operator_is_a_validation_error(seeded, tmp_path):
    http, local = _clients(seeded, tmp_path)
    order_id = http.create_order(local.list_parts()[0]["part_id"], 5, ORDERED_AT)
    job = _job_of(local, order_id)

    with pytest.raises(client.ValidationError, match="اپراتور"):
        http.complete_step(job["order_step_id"], 5, 5, STEP_START, STEP_END, None)
