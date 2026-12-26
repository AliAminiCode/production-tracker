"""HTTP API: a thin layer over services, for network clients (v2.0.0).

How it works:
- create_app(connect, drawings_dir) takes a function that opens a database
  connection and the folder of the drawings. Each request gets its own connection
  and it is closed when the request ends, so two requests never share a
  transaction. The API does not know which database is behind `connect`.
- An endpoint only calls a services function and returns its result. It holds no
  business rule and no SQL.
- A ValidationError becomes HTTP 400 with {"detail": <Persian message>}, so every
  client is rejected the same way as the UI is.
- Quantities and ids in request bodies are StrictInt: pydantic must not turn "5"
  into 5, or the exact-type checks of services would never see the bad value.
- Drawings: the PDF lives on the server, in drawings_dir. An uploaded PDF is written
  under its ORIGINAL file name into a temporary folder and its path is given to
  services, which copies it into drawings_dir and checks it. The temporary folder is
  removed afterwards. A download sends the stored file.
- Token check: get_current_user reads `Authorization: Bearer <token>` and asks
  services.get_session_user. A missing, malformed, unknown, expired or revoked token
  is HTTP 401 (who you are is unknown), not 400 (a business rule was broken).
- Role check: require_admin asks services.require_admin; a known user with the wrong
  role gets HTTP 403. So far the admin is needed to create or edit the definition
  data (workstations, operators, parts), to set an operator's login and workstations,
  to create an order and to read the reports and the order trace. Listing workstations, operators, parts and plan steps and
  downloading a part's drawing need a logged-in user of any role (401 only).
  An operator's workstation list holds only the allowed stations.
  The jobs of a station, a job's drawing and finishing a step also check the station: an
  operator needs that workstation in their list and records only in their own name;
  the admin has no such limit.
"""

import shutil
import sqlite3
import tempfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path, PureWindowsPath
from typing import Annotated

from fastapi import (
    Depends,
    FastAPI,
    Form,
    Header,
    HTTPException,
    Request,
    UploadFile,
)
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, StrictInt, TypeAdapter
from pydantic import ValidationError as PydanticValidationError

from production_tracker import services


class WorkstationIn(BaseModel):
    name: str


class OperatorIn(BaseModel):
    first_name: str
    last_name: str


class NewOperatorIn(OperatorIn):
    username: str | None = None
    password: str | None = None
    workstation_ids: list[StrictInt] | None = None


class LoginIn(BaseModel):
    username: str
    password: str


class WorkstationListIn(BaseModel):
    workstation_ids: list[StrictInt]


class OrderIn(BaseModel):
    part_id: StrictInt
    quantity: StrictInt
    ordered_at: str | None = None


class CompleteStepIn(BaseModel):
    input_qty: StrictInt
    output_qty: StrictInt
    started_at: str
    finished_at: str
    # None is allowed here so services answers with its own Persian message
    operator_id: StrictInt | None = None


class PlanStepIn(BaseModel):
    """One step of a new part's plan, in the shape create_part_with_plan takes."""

    step_no: StrictInt
    workstation_id: StrictInt
    parent_step_no: StrictInt | None = None
    description: str


_PLAN_ADAPTER = TypeAdapter(list[PlanStepIn])


def _parse_plan(text: str) -> list[dict]:
    """Read the plan sent as JSON text in a form field; 422 if its shape is wrong."""
    try:
        steps = _PLAN_ADAPTER.validate_json(text)
    except PydanticValidationError:
        raise HTTPException(
            status_code=422, detail="قالب مرحله‌های روند معتبر نیست."
        ) from None
    return [step.model_dump() for step in steps]


def _bearer_token(authorization: str | None) -> str:
    """The token of an 'Authorization: Bearer <token>' header, or '' if it has none.

    A missing or malformed header gives an empty token, and services rejects an empty
    token with its own Persian message, so the API holds no message of its own.
    """
    scheme, _, token = (authorization or "").partition(" ")
    return token.strip() if scheme.lower() == "bearer" else ""


def _unauthorized(error: services.ValidationError) -> HTTPException:
    """The 401 answer for a token problem, with the Persian message of services."""
    return HTTPException(
        status_code=401,
        detail=str(error),
        headers={"WWW-Authenticate": "Bearer"},
    )


@contextmanager
def _saved_upload(upload: UploadFile) -> Iterator[Path]:
    """Write an uploaded file under its original name in a temporary folder.

    services builds the stored name from the file name of its source, so the name
    the client picked must survive. Only the last part of the name is used: a client
    may send a whole path, and it must never reach outside the temporary folder.
    """
    name = PureWindowsPath(upload.filename or "").name
    if name in ("", ".", ".."):
        raise HTTPException(status_code=422, detail="نام فایل نقشه معتبر نیست.")
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / name
        with path.open("wb") as target:
            shutil.copyfileobj(upload.file, target)
        yield path


def create_app(
    connect: Callable[[], sqlite3.Connection], drawings_dir: Path
) -> FastAPI:
    """Build the API; `connect` opens a new connection for every request."""
    app = FastAPI(title="Production Tracker")

    def get_conn() -> Iterator[sqlite3.Connection]:
        """Open one connection for the request and close it when the request ends."""
        conn = connect()
        try:
            yield conn
        finally:
            conn.close()

    # One alias for every endpoint: a request-scoped connection from get_conn.
    Conn = Annotated[sqlite3.Connection, Depends(get_conn)]

    def get_current_user(
        conn: Conn, authorization: Annotated[str | None, Header()] = None
    ) -> services.AuthUser:
        """The user of the request's token; any problem with the token is a 401."""
        try:
            return services.get_session_user(conn, _bearer_token(authorization))
        except services.ValidationError as error:
            # Caught here, so the general 400 handler below never sees it
            raise _unauthorized(error) from None

    # One alias for the endpoints that need a logged-in user.
    CurrentUser = Annotated[services.AuthUser, Depends(get_current_user)]

    def require_admin(user: CurrentUser) -> None:
        """Let only the admin through (401 comes first, from get_current_user)."""
        services.require_admin(user)

    # For `dependencies=` of the endpoints that only the admin may call.
    ADMIN_ONLY = [Depends(require_admin)]

    # For the endpoints that any logged-in user may call, whatever the role.
    LOGGED_IN = [Depends(get_current_user)]

    @app.exception_handler(services.PermissionDeniedError)
    async def on_permission_denied(
        _request: Request, error: services.PermissionDeniedError
    ) -> JSONResponse:
        return JSONResponse(status_code=403, content={"detail": str(error)})

    @app.exception_handler(services.ValidationError)
    async def on_validation_error(
        _request: Request, error: services.ValidationError
    ) -> JSONResponse:
        return JSONResponse(status_code=400, content={"detail": str(error)})

    # Plain `def`, not `async def`: FastAPI runs them in a worker thread, so the
    # blocking database and file calls do not freeze the event loop.

    # ------------------------------------------------------------ login

    @app.post("/login")
    def login(body: LoginIn, conn: Conn) -> services.LoginResult:
        return services.login(conn, body.username, body.password)

    @app.get("/me")
    def me(user: CurrentUser) -> services.AuthUser:
        return user

    @app.post("/logout", status_code=204)
    def logout(
        conn: Conn, authorization: Annotated[str | None, Header()] = None
    ) -> None:
        # No get_current_user here: logging out with a dead token is harmless, so
        # only a missing or empty token is refused (401)
        try:
            services.logout(conn, _bearer_token(authorization))
        except services.ValidationError as error:
            raise _unauthorized(error) from None

    # ------------------------------------------------------------ base definitions

    @app.get("/workstations")
    def list_workstations(conn: Conn, user: CurrentUser) -> list[services.Workstation]:
        return services.list_allowed_workstations(conn, user)

    @app.post("/workstations", status_code=201, dependencies=ADMIN_ONLY)
    def create_workstation(body: WorkstationIn, conn: Conn) -> dict[str, int]:
        return {"workstation_id": services.create_workstation(conn, body.name)}

    @app.put("/workstations/{workstation_id}", status_code=204, dependencies=ADMIN_ONLY)
    def update_workstation(
        workstation_id: int, body: WorkstationIn, conn: Conn
    ) -> None:
        services.update_workstation(conn, workstation_id, body.name)

    @app.get("/operators", dependencies=LOGGED_IN)
    def list_operators(conn: Conn) -> list[services.Operator]:
        return services.list_operators(conn)

    @app.post("/operators", status_code=201, dependencies=ADMIN_ONLY)
    def create_operator(body: NewOperatorIn, conn: Conn) -> dict[str, int]:
        operator_id = services.create_operator(
            conn,
            body.first_name,
            body.last_name,
            body.username,
            body.password,
            body.workstation_ids,
        )
        return {"operator_id": operator_id}

    @app.get("/operators/logins", dependencies=ADMIN_ONLY)
    def list_operator_logins(conn: Conn) -> list[services.OperatorLogin]:
        return services.list_operator_logins(conn)

    @app.delete(
        "/operators/{operator_id}/login", status_code=204, dependencies=ADMIN_ONLY
    )
    def remove_operator_login(operator_id: int, conn: Conn) -> None:
        services.remove_operator_login(conn, operator_id)

    @app.put("/operators/{operator_id}", status_code=204, dependencies=ADMIN_ONLY)
    def update_operator(operator_id: int, body: OperatorIn, conn: Conn) -> None:
        services.update_operator(conn, operator_id, body.first_name, body.last_name)

    @app.put("/operators/{operator_id}/login", status_code=204, dependencies=ADMIN_ONLY)
    def set_operator_login(operator_id: int, body: LoginIn, conn: Conn) -> None:
        services.set_operator_login(conn, operator_id, body.username, body.password)

    @app.get("/operators/{operator_id}/workstations", dependencies=ADMIN_ONLY)
    def list_operator_workstations(
        operator_id: int, conn: Conn
    ) -> list[services.Workstation]:
        return services.list_operator_workstations(conn, operator_id)

    @app.put(
        "/operators/{operator_id}/workstations",
        status_code=204,
        dependencies=ADMIN_ONLY,
    )
    def set_operator_workstations(
        operator_id: int, body: WorkstationListIn, conn: Conn
    ) -> None:
        services.set_operator_workstations(conn, operator_id, body.workstation_ids)

    @app.get("/parts", dependencies=LOGGED_IN)
    def list_parts(conn: Conn) -> list[services.Part]:
        return services.list_parts(conn)

    @app.get("/parts/{part_id}/opc-steps", dependencies=LOGGED_IN)
    def list_opc_steps(part_id: int, conn: Conn) -> list[services.OpcStep]:
        return services.list_opc_steps(conn, part_id)

    # ------------------------------------------------------------ production flow

    @app.post("/orders", status_code=201, dependencies=ADMIN_ONLY)
    def create_order(body: OrderIn, conn: Conn) -> dict[str, int]:
        order_id = services.create_order(
            conn, body.part_id, body.quantity, body.ordered_at
        )
        return {"order_id": order_id}

    @app.get("/workstations/{workstation_id}/active-steps")
    def list_active_steps(
        workstation_id: int, conn: Conn, user: CurrentUser
    ) -> list[services.ActiveStep]:
        services.require_station_access(conn, user, workstation_id)
        return services.list_active_steps(conn, workstation_id)

    @app.post("/order-steps/{order_step_id}/complete", status_code=204)
    def complete_step(
        order_step_id: int, body: CompleteStepIn, conn: Conn, user: CurrentUser
    ) -> None:
        services.require_step_access(conn, user, order_step_id)
        services.require_own_name(user, body.operator_id)
        services.complete_step(
            conn,
            order_step_id,
            body.input_qty,
            body.output_qty,
            body.started_at,
            body.finished_at,
            body.operator_id,
        )

    # ------------------------------------------------------------ reports (read only)

    @app.get("/reports/completed-orders", dependencies=ADMIN_ONLY)
    def completed_orders(conn: Conn) -> list[services.CompletedOrder]:
        return services.get_completed_orders(conn)

    @app.get("/reports/multi-ordered-parts", dependencies=ADMIN_ONLY)
    def multi_ordered_parts(conn: Conn) -> list[services.MultiOrderedPart]:
        return services.get_multi_ordered_parts(conn)

    @app.get("/reports/in-progress-steps", dependencies=ADMIN_ONLY)
    def in_progress_steps(conn: Conn) -> list[services.InProgressStep]:
        return services.get_in_progress_steps(conn)

    @app.get("/orders/{order_id}/trace", dependencies=ADMIN_ONLY)
    def order_trace(order_id: int, conn: Conn) -> list[services.TraceStep]:
        return services.get_order_trace(conn, order_id)

    # ------------------------------------------------------------ drawings

    @app.post("/parts", status_code=201, dependencies=ADMIN_ONLY)
    def create_part(
        code: Annotated[str, Form()],
        name: Annotated[str, Form()],
        steps: Annotated[str, Form()],
        pdf: UploadFile,
        conn: Conn,
    ) -> dict[str, int]:
        plan = _parse_plan(steps)
        with _saved_upload(pdf) as source:
            part_id = services.create_part_with_plan(
                conn, drawings_dir, code, name, str(source), plan
            )
        return {"part_id": part_id}

    @app.put("/parts/{part_id}", status_code=204, dependencies=ADMIN_ONLY)
    def update_part(
        part_id: int,
        code: Annotated[str, Form()],
        name: Annotated[str, Form()],
        conn: Conn,
        pdf: UploadFile | None = None,
    ) -> None:
        if pdf is None:
            services.update_part(conn, drawings_dir, part_id, code, name)
            return
        with _saved_upload(pdf) as source:
            services.update_part(conn, drawings_dir, part_id, code, name, str(source))

    @app.get("/parts/{part_id}/drawing", dependencies=LOGGED_IN)
    def part_drawing(part_id: int, conn: Conn) -> FileResponse:
        path = services.get_part_drawing_path(conn, drawings_dir, part_id)
        return FileResponse(path, media_type="application/pdf", filename=path.name)

    @app.get("/order-steps/{order_step_id}/drawing")
    def order_step_drawing(
        order_step_id: int, conn: Conn, user: CurrentUser
    ) -> FileResponse:
        services.require_step_access(conn, user, order_step_id)
        path = services.get_drawing_path(conn, drawings_dir, order_step_id)
        return FileResponse(path, media_type="application/pdf", filename=path.name)

    return app
