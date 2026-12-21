"""Tests of LocalClient: it mirrors services without conn and drawings_dir.

Covers the method signatures, the pass-through of results and errors, and that
ValidationError is the same class the services raise.
"""

import inspect

import pytest

from production_tracker import client, services

# Held by the client itself, so they are not parameters of its methods
HIDDEN = {"conn", "drawings_dir"}


def _public_methods():
    return [
        name
        for name, _ in inspect.getmembers(client.LocalClient, inspect.isfunction)
        if not name.startswith("_")
    ]


def _parameters(function):
    return [
        name
        for name in inspect.signature(function).parameters
        if name != "self" and name not in HIDDEN
    ]


@pytest.mark.parametrize("name", _public_methods())
def test_method_has_the_parameters_of_its_service(name):
    method = getattr(client.LocalClient, name)

    assert _parameters(method) == _parameters(getattr(services, name))


def test_validation_error_is_the_error_services_raise():
    assert client.ValidationError is services.ValidationError


def test_list_returns_what_services_returns(seeded, tmp_path):
    api = client.LocalClient(seeded, tmp_path)

    assert api.list_workstations() == services.list_workstations(seeded)
    assert api.list_parts() == services.list_parts(seeded)


def test_create_workstation_is_saved_through_the_client(seeded, tmp_path):
    api = client.LocalClient(seeded, tmp_path)

    station_id = api.create_workstation("سنگ‌زنی")

    names = {ws["workstation_id"]: ws["name"] for ws in api.list_workstations()}
    assert names[station_id] == "سنگ‌زنی"


def test_service_rejection_reaches_the_caller_as_client_validation_error(
    seeded, tmp_path
):
    api = client.LocalClient(seeded, tmp_path)

    with pytest.raises(client.ValidationError, match="قبلاً ثبت شده"):
        api.create_workstation("برش")
