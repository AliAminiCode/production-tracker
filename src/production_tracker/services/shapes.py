"""Plain-dict shapes of the rows services return to the UI.

Callers never depend on sqlite3.Row. A value of None means a nullable column or a
value not recorded yet.
"""

from typing import TypedDict


class Part(TypedDict):
    """One part of the catalog."""

    part_id: int
    code: str
    name: str
    drawing_pdf_path: str


class Workstation(TypedDict):
    """One workstation."""

    workstation_id: int
    name: str


class Operator(TypedDict):
    """One operator (a user who records steps)."""

    user_id: int
    first_name: str
    last_name: str


class OperatorLogin(TypedDict):
    """The username of an operator who can log in."""

    user_id: int
    username: str


class AuthUser(TypedDict):
    """A user who logged in; it never carries the password hash."""

    user_id: int
    first_name: str
    last_name: str
    role: str


class LoginResult(TypedDict):
    """The answer to a successful login; the token is shown only this once."""

    token: str
    user: AuthUser


class OpcStep(TypedDict):
    """One step of a part's process plan; parent_step_id is None for the root."""

    step_id: int
    part_id: int
    workstation_id: int
    parent_step_id: int | None
    step_no: int
    description: str


class ActiveStep(TypedDict):
    """One active job at a workstation; expected_input_qty is the parent's output."""

    order_step_id: int
    order_id: int
    code: str
    part_name: str
    quantity: int
    expected_input_qty: int
    step_no: int
    description: str


class MultiOrderedPart(TypedDict):
    """One row of report F4."""

    code: str
    name: str
    order_count: int
    total_quantity: int


class CompletedOrder(TypedDict):
    """One row of report F3 (completed orders)."""

    order_id: int
    code: str
    part_name: str
    quantity: int
    completed_at: str
    delivered_qty: int


class TraceStep(TypedDict):
    """One step of an order trace; the recorded values are None until it is done."""

    step_no: int
    workstation_name: str
    description: str
    previous_step_no: int | None
    status: str
    first_name: str | None
    last_name: str | None
    input_qty: int | None
    output_qty: int | None
    scrap_qty: int | None
    started_at: str | None
    finished_at: str | None


class InProgressStep(TypedDict):
    """One active step of an open order, with the progress of that order."""

    order_id: int
    code: str
    part_name: str
    quantity: int
    ordered_at: str
    step_no: int
    workstation_name: str
    description: str
    done_steps: int
    total_steps: int
