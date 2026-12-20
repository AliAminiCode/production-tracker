"""Tests of the HTTP API (api.create_app) through FastAPI's TestClient.

Covers the status codes and the JSON of the base-definition endpoints (workstations,
operators, parts), and that a ValidationError from services reaches the client as
HTTP 400 with its Persian message. The API gets a `connect` function, so these
tests hand it the seeded in-memory connection (an in-memory database exists only
inside the connection that created it).
"""

from fastapi.testclient import TestClient

from production_tracker import api, services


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


def _client(conn):
    shared = _SharedConnection(conn)
    return TestClient(api.create_app(lambda: shared))


def _station_id(conn, name):
    return next(
        w["workstation_id"]
        for w in services.list_workstations(conn)
        if w["name"] == name
    )


def _operator_id(conn, first_name, last_name):
    return next(
        op["operator_id"]
        for op in services.list_operators(conn)
        if (op["first_name"], op["last_name"]) == (first_name, last_name)
    )


# ---------------------------------------------------------------- workstations


def test_workstations_are_listed_as_json(seeded):
    response = _client(seeded).get("/workstations")

    assert response.status_code == 200
    assert response.json() == services.list_workstations(seeded)


def test_workstation_is_created_and_its_id_returned(seeded):
    response = _client(seeded).post("/workstations", json={"name": "لیزر"})

    assert response.status_code == 201
    station_id = response.json()["workstation_id"]
    names = {w["workstation_id"]: w["name"] for w in services.list_workstations(seeded)}
    assert names[station_id] == "لیزر"


def test_duplicate_workstation_is_a_400_with_its_persian_message(seeded):
    response = _client(seeded).post("/workstations", json={"name": "برش"})

    assert response.status_code == 400
    assert "قبلاً ثبت شده" in response.json()["detail"]


def test_workstation_is_renamed(seeded):
    station_id = _station_id(seeded, "برش")

    response = _client(seeded).put(
        f"/workstations/{station_id}", json={"name": "برش لیزری"}
    )

    assert response.status_code == 204
    assert _station_id(seeded, "برش لیزری") == station_id


def test_renaming_an_unknown_workstation_is_a_400(seeded):
    response = _client(seeded).put("/workstations/999", json={"name": "لیزر"})

    assert response.status_code == 400


# ---------------------------------------------------------------- operators


def test_operators_are_listed_as_json(seeded):
    response = _client(seeded).get("/operators")

    assert response.status_code == 200
    assert response.json() == services.list_operators(seeded)


def test_operator_is_created_and_its_id_returned(seeded):
    response = _client(seeded).post(
        "/operators", json={"first_name": "یاسر", "last_name": "کاظمی"}
    )

    assert response.status_code == 201
    assert response.json()["operator_id"] == _operator_id(seeded, "یاسر", "کاظمی")


def test_duplicate_operator_is_a_400(seeded):
    response = _client(seeded).post(
        "/operators", json={"first_name": "رضا", "last_name": "احمدی"}
    )

    assert response.status_code == 400


def test_operator_is_renamed(seeded):
    operator_id = _operator_id(seeded, "رضا", "احمدی")

    response = _client(seeded).put(
        f"/operators/{operator_id}",
        json={"first_name": "رضا", "last_name": "کاظمی"},
    )

    assert response.status_code == 204
    assert _operator_id(seeded, "رضا", "کاظمی") == operator_id


# ---------------------------------------------------------------- parts


def test_parts_are_listed_as_json(seeded):
    response = _client(seeded).get("/parts")

    assert response.status_code == 200
    assert response.json() == services.list_parts(seeded)


def test_opc_steps_of_a_part_are_listed(seeded):
    part_id = services.list_parts(seeded)[1]["part_id"]

    response = _client(seeded).get(f"/parts/{part_id}/opc-steps")

    assert response.status_code == 200
    assert response.json() == services.list_opc_steps(seeded, part_id)


# ---------------------------------------------------------------- errors


def test_validation_error_becomes_a_400_with_its_persian_message(seeded, monkeypatch):
    def failing(conn):
        raise services.ValidationError("پیام آزمایشی")

    monkeypatch.setattr(services, "list_workstations", failing)

    response = _client(seeded).get("/workstations")

    assert response.status_code == 400
    assert response.json() == {"detail": "پیام آزمایشی"}
