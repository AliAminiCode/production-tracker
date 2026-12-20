"""The network client: LocalClient methods without files, over HTTP (v2.0.0).

How it works:
- HttpClient gets an httpx2.Client (`http`) that already knows the server address
  (`httpx2.Client(base_url="http://127.0.0.1:8000")`), so it holds no address of
  its own. It is like an axios instance, not a login session. In tests it is
  FastAPI's TestClient.
- Each method has the name and parameters of its LocalClient method and asks one
  endpoint of api.py. tests/test_http_client.py checks both.
- HTTP 400 is the API's answer to a ValidationError (a Persian message in `detail`);
  it becomes the same ValidationError again, so a page catches one error for both
  clients. Any other error status is raised as it is: it is not a broken rule.
- The two methods that carry a PDF (create_part_with_plan, update_part) and the
  drawing downloads are not here yet.
"""

from typing import Any

import httpx2

from production_tracker.services import (
    ActiveStep,
    CompletedOrder,
    InProgressStep,
    MultiOrderedPart,
    OpcStep,
    Operator,
    Part,
    TraceStep,
    ValidationError,
    Workstation,
)

__all__ = ["HttpClient", "ValidationError"]


class HttpClient:
    """Sends every request to the API server through one httpx2 client."""

    def __init__(self, http: httpx2.Client) -> None:
        self._http = http

    def _request(self, method: str, path: str, body: Any = None) -> httpx2.Response:
        """Send one request; 400 becomes ValidationError, other errors are raised."""
        response = self._http.request(method, path, json=body)
        if response.status_code == 400:
            raise ValidationError(response.json()["detail"])
        response.raise_for_status()
        return response

    def _get(self, path: str) -> Any:
        """GET a path and return its JSON."""
        return self._request("GET", path).json()

    def list_workstations(self) -> list[Workstation]:
        return self._get("/workstations")

    def create_workstation(self, name: str) -> int:
        response = self._request("POST", "/workstations", {"name": name})
        return response.json()["workstation_id"]

    def update_workstation(self, workstation_id: int, name: str) -> None:
        self._request("PUT", f"/workstations/{workstation_id}", {"name": name})

    def list_operators(self) -> list[Operator]:
        return self._get("/operators")

    def create_operator(self, first_name: str, last_name: str) -> int:
        body = {"first_name": first_name, "last_name": last_name}
        return self._request("POST", "/operators", body).json()["operator_id"]

    def update_operator(
        self, operator_id: int, first_name: str, last_name: str
    ) -> None:
        body = {"first_name": first_name, "last_name": last_name}
        self._request("PUT", f"/operators/{operator_id}", body)

    def list_parts(self) -> list[Part]:
        return self._get("/parts")

    def list_opc_steps(self, part_id: int) -> list[OpcStep]:
        return self._get(f"/parts/{part_id}/opc-steps")

    def create_order(
        self, part_id: int, quantity: int, ordered_at: str | None = None
    ) -> int:
        body = {"part_id": part_id, "quantity": quantity, "ordered_at": ordered_at}
        return self._request("POST", "/orders", body).json()["order_id"]

    def list_active_steps(self, workstation_id: int) -> list[ActiveStep]:
        return self._get(f"/workstations/{workstation_id}/active-steps")

    def complete_step(
        self,
        order_step_id: int,
        input_qty: int,
        output_qty: int,
        started_at: str,
        finished_at: str,
        operator_id: int | None,
    ) -> None:
        body = {
            "input_qty": input_qty,
            "output_qty": output_qty,
            "started_at": started_at,
            "finished_at": finished_at,
            "operator_id": operator_id,
        }
        self._request("POST", f"/order-steps/{order_step_id}/complete", body)

    def get_completed_orders(self) -> list[CompletedOrder]:
        return self._get("/reports/completed-orders")

    def get_multi_ordered_parts(self) -> list[MultiOrderedPart]:
        return self._get("/reports/multi-ordered-parts")

    def get_order_trace(self, order_id: int) -> list[TraceStep]:
        return self._get(f"/orders/{order_id}/trace")

    def get_in_progress_steps(self) -> list[InProgressStep]:
        return self._get("/reports/in-progress-steps")
