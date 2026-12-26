"""The one door between the UI and the core (services and the database).

How it works:
- A page talks only to a client object. It never imports services and never sees
  the database connection.
- LocalClient calls services in this same process. A later HttpClient can offer the
  same methods over the network, so the pages will not need to change.
- Each method has the name and parameters of its services function, without `conn`
  and `drawings_dir` (the client already holds them). tests/test_client.py checks this.
- ValidationError is re-exported, so a page can catch it without importing services.
- Drawings are always local paths on the machine where the page runs. The methods
  get_drawing_path and get_part_drawing_path return one, and the PDF a user picks
  for create_part_with_plan or update_part is one too. LocalClient uses the files in
  drawings/ as they are. A later HttpClient will download a drawing to a temp file
  and upload a picked PDF (under its own file name) before saving the part.
"""

import sqlite3
from pathlib import Path

from production_tracker import services
from production_tracker.services import ValidationError

__all__ = ["LocalClient", "ValidationError"]


class LocalClient:
    """Runs every request in this process, on one connection."""

    def __init__(self, conn: sqlite3.Connection, drawings_dir: Path) -> None:
        self._conn = conn
        self._drawings_dir = drawings_dir

    def list_workstations(self) -> list[services.Workstation]:
        return services.list_workstations(self._conn)

    def create_workstation(self, name: str) -> int:
        return services.create_workstation(self._conn, name)

    def update_workstation(self, workstation_id: int, name: str) -> None:
        services.update_workstation(self._conn, workstation_id, name)

    def list_operators(self) -> list[services.Operator]:
        return services.list_operators(self._conn)

    def create_operator(
        self,
        first_name: str,
        last_name: str,
        username: str | None = None,
        password: str | None = None,
        workstation_ids: list[int] | None = None,
    ) -> int:
        return services.create_operator(
            self._conn, first_name, last_name, username, password, workstation_ids
        )

    def update_operator(
        self, operator_id: int, first_name: str, last_name: str
    ) -> None:
        services.update_operator(self._conn, operator_id, first_name, last_name)

    def list_parts(self) -> list[services.Part]:
        return services.list_parts(self._conn)

    def list_opc_steps(self, part_id: int) -> list[services.OpcStep]:
        return services.list_opc_steps(self._conn, part_id)

    def create_part_with_plan(
        self, code: str, name: str, source_pdf: str, steps: list[dict]
    ) -> int:
        return services.create_part_with_plan(
            self._conn, self._drawings_dir, code, name, source_pdf, steps
        )

    def update_part(
        self,
        part_id: int,
        code: str,
        name: str,
        source_pdf: str | None = None,
    ) -> None:
        services.update_part(
            self._conn, self._drawings_dir, part_id, code, name, source_pdf
        )

    def create_order(
        self, part_id: int, quantity: int, ordered_at: str | None = None
    ) -> int:
        return services.create_order(self._conn, part_id, quantity, ordered_at)

    def list_active_steps(self, workstation_id: int) -> list[services.ActiveStep]:
        return services.list_active_steps(self._conn, workstation_id)

    def complete_step(
        self,
        order_step_id: int,
        input_qty: int,
        output_qty: int,
        started_at: str,
        finished_at: str,
        operator_id: int | None,
    ) -> None:
        services.complete_step(
            self._conn,
            order_step_id,
            input_qty,
            output_qty,
            started_at,
            finished_at,
            operator_id,
        )

    def get_drawing_path(self, order_step_id: int) -> Path:
        return services.get_drawing_path(self._conn, self._drawings_dir, order_step_id)

    def get_completed_orders(self) -> list[services.CompletedOrder]:
        return services.get_completed_orders(self._conn)

    def get_multi_ordered_parts(self) -> list[services.MultiOrderedPart]:
        return services.get_multi_ordered_parts(self._conn)

    def get_order_trace(self, order_id: int) -> list[services.TraceStep]:
        return services.get_order_trace(self._conn, order_id)

    def get_in_progress_steps(self) -> list[services.InProgressStep]:
        return services.get_in_progress_steps(self._conn)

    def get_part_drawing_path(self, part_id: int) -> Path:
        return services.get_part_drawing_path(self._conn, self._drawings_dir, part_id)
