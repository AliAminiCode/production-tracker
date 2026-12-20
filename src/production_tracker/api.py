"""HTTP API: a thin layer over services, for network clients (v2.0.0).

How it works:
- create_app(connect) takes a function that opens a database connection. Each
  request gets its own connection and it is closed when the request ends, so two
  requests never share a transaction. The API does not know which database is
  behind `connect`.
- An endpoint only calls a services function and returns its result. It holds no
  business rule and no SQL.
- A ValidationError becomes HTTP 400 with {"detail": <Persian message>}, so every
  client is rejected the same way as the UI is.
- Drawings (part creation and editing with a PDF) are not here yet: they need the
  upload design that comes with HttpClient.
"""

import sqlite3
from collections.abc import Callable, Iterator
from typing import Annotated

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from production_tracker import services


class WorkstationIn(BaseModel):
    name: str


class OperatorIn(BaseModel):
    first_name: str
    last_name: str


def create_app(connect: Callable[[], sqlite3.Connection]) -> FastAPI:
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
    # Depends lives inside Annotated, so ruff's B008 has nothing to flag.
    Conn = Annotated[sqlite3.Connection, Depends(get_conn)]

    @app.exception_handler(services.ValidationError)
    async def on_validation_error(
        _request: Request, error: services.ValidationError
    ) -> JSONResponse:
        return JSONResponse(status_code=400, content={"detail": str(error)})

    # Plain `def`, not `async def`: FastAPI runs them in a worker thread, so the
    # blocking database calls do not freeze the event loop.

    @app.get("/workstations")
    def list_workstations(conn: Conn) -> list[services.Workstation]:
        return services.list_workstations(conn)

    @app.post("/workstations", status_code=201)
    def create_workstation(body: WorkstationIn, conn: Conn) -> dict[str, int]:
        return {"workstation_id": services.create_workstation(conn, body.name)}

    @app.put("/workstations/{workstation_id}", status_code=204)
    def update_workstation(
        workstation_id: int, body: WorkstationIn, conn: Conn
    ) -> None:
        services.update_workstation(conn, workstation_id, body.name)

    @app.get("/operators")
    def list_operators(conn: Conn) -> list[services.Operator]:
        return services.list_operators(conn)

    @app.post("/operators", status_code=201)
    def create_operator(body: OperatorIn, conn: Conn) -> dict[str, int]:
        operator_id = services.create_operator(conn, body.first_name, body.last_name)
        return {"operator_id": operator_id}

    @app.put("/operators/{operator_id}", status_code=204)
    def update_operator(operator_id: int, body: OperatorIn, conn: Conn) -> None:
        services.update_operator(conn, operator_id, body.first_name, body.last_name)

    @app.get("/parts")
    def list_parts(conn: Conn) -> list[services.Part]:
        return services.list_parts(conn)

    @app.get("/parts/{part_id}/opc-steps")
    def list_opc_steps(part_id: int, conn: Conn) -> list[services.OpcStep]:
        return services.list_opc_steps(conn, part_id)

    return app
