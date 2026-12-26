"""No sqlite3.Row may cross the boundary between services and the UI."""

from production_tracker import seed, services


def test_services_return_plain_dicts_with_the_declared_keys(seeded):
    seed.populate_sample_orders(seeded)
    services.set_operator_login(seeded, 1, "reza", "pw")
    services.set_operator_workstations(seeded, 1, [1])
    part_id = services.list_parts(seeded)[0]["part_id"]
    active = [
        row
        for station in services.list_workstations(seeded)
        for row in services.list_active_steps(seeded, station["workstation_id"])
    ]
    cases = [
        (services.list_operator_logins(seeded), services.OperatorLogin),
        (services.list_operator_workstations(seeded, 1), services.Workstation),
        (services.list_parts(seeded), services.Part),
        (services.list_opc_steps(seeded, part_id), services.OpcStep),
        (services.list_workstations(seeded), services.Workstation),
        (services.list_operators(seeded), services.Operator),
        (active, services.ActiveStep),
        (services.get_completed_orders(seeded), services.CompletedOrder),
        (services.get_multi_ordered_parts(seeded), services.MultiOrderedPart),
        (services.get_order_trace(seeded, 1), services.TraceStep),
        (services.get_in_progress_steps(seeded), services.InProgressStep),
        (
            services.list_allowed_workstations(
                seeded, services.AuthUser(user_id=1, role="admin")
            ),
            services.Workstation,
        ),
    ]

    for rows, shape in cases:
        assert rows, shape.__name__
        assert all(type(row) is dict for row in rows), shape.__name__
        assert all(set(row) == shape.__required_keys__ for row in rows), shape.__name__
