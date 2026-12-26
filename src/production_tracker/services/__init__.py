"""Business logic and transactions. All SQL lives in db.py.

The package is split by concern; this file re-exports the public names, so callers
keep writing `services.create_order`, `services.ValidationError` and so on. Private
helpers (a leading underscore) stay in their own module and are not re-exported.
"""

from production_tracker.services.accounts import (
    create_admin,
    list_operator_logins,
    list_operator_workstations,
    remove_operator_login,
    set_operator_login,
    set_operator_workstations,
)
from production_tracker.services.auth import (
    authenticate,
    list_allowed_workstations,
    login,
    require_admin,
    require_own_name,
    require_station_access,
    require_step_access,
)
from production_tracker.services.catalog import (
    create_operator,
    create_part_with_plan,
    create_workstation,
    list_opc_steps,
    list_operators,
    list_parts,
    list_workstations,
    update_operator,
    update_part,
    update_workstation,
)
from production_tracker.services.common import (
    TIME_FORMAT,
    PermissionDeniedError,
    ValidationError,
)
from production_tracker.services.drawings import (
    get_drawing_path,
    get_part_drawing_path,
    list_orphan_drawings,
    remove_orphan_drawings,
)
from production_tracker.services.orders import (
    MAX_ORDER_QUANTITY,
    complete_step,
    create_order,
    list_active_steps,
)
from production_tracker.services.passwords import hash_password, verify_password
from production_tracker.services.reports import (
    get_completed_orders,
    get_in_progress_steps,
    get_multi_ordered_parts,
    get_order_trace,
)
from production_tracker.services.sessions import (
    create_session,
    get_session_user,
    logout,
)
from production_tracker.services.shapes import (
    ActiveStep,
    AuthUser,
    CompletedOrder,
    InProgressStep,
    LoginResult,
    MultiOrderedPart,
    OpcStep,
    Operator,
    OperatorLogin,
    Part,
    TraceStep,
    Workstation,
)

__all__ = [
    "MAX_ORDER_QUANTITY",
    "TIME_FORMAT",
    "ActiveStep",
    "AuthUser",
    "CompletedOrder",
    "InProgressStep",
    "LoginResult",
    "MultiOrderedPart",
    "OpcStep",
    "Operator",
    "OperatorLogin",
    "Part",
    "PermissionDeniedError",
    "TraceStep",
    "ValidationError",
    "Workstation",
    "authenticate",
    "complete_step",
    "create_admin",
    "create_operator",
    "create_order",
    "create_part_with_plan",
    "create_session",
    "create_workstation",
    "get_completed_orders",
    "get_drawing_path",
    "get_in_progress_steps",
    "get_multi_ordered_parts",
    "get_order_trace",
    "get_part_drawing_path",
    "get_session_user",
    "hash_password",
    "list_active_steps",
    "list_allowed_workstations",
    "list_opc_steps",
    "list_operator_logins",
    "list_operator_workstations",
    "list_operators",
    "list_orphan_drawings",
    "list_parts",
    "list_workstations",
    "login",
    "logout",
    "remove_operator_login",
    "remove_orphan_drawings",
    "require_admin",
    "require_own_name",
    "require_station_access",
    "require_step_access",
    "set_operator_login",
    "set_operator_workstations",
    "update_operator",
    "update_part",
    "update_workstation",
    "verify_password",
]
