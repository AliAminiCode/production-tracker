"""Tests of services.require_admin: which roles may manage the definition data."""

import pytest

from production_tracker import services


def _user(role):
    return services.AuthUser(user_id=1, first_name="a", last_name="b", role=role)


def test_admin_is_allowed():
    services.require_admin(_user("admin"))


@pytest.mark.parametrize("role", ["operator", "customer"])
def test_other_roles_are_refused(role):
    with pytest.raises(services.PermissionDeniedError, match="دسترسی"):
        services.require_admin(_user(role))
