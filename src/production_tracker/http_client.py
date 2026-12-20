"""The network client: the read-only methods of LocalClient, over HTTP (v2.0.0).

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

    def _get(self, path: str) -> Any:
        """GET a path and return its JSON; 400 becomes ValidationError."""
        response = self._http.get(path)
        if response.status_code == 400:
            raise ValidationError(response.json()["detail"])
        response.raise_for_status()
        return response.json()

    def list_workstations(self) -> list[Workstation]:
        return self._get("/workstations")

    def list_operators(self) -> list[Operator]:
        return self._get("/operators")

    def list_parts(self) -> list[Part]:
        return self._get("/parts")

    def list_opc_steps(self, part_id: int) -> list[OpcStep]:
        return self._get(f"/parts/{part_id}/opc-steps")

    def list_active_steps(self, workstation_id: int) -> list[ActiveStep]:
        return self._get(f"/workstations/{workstation_id}/active-steps")

    def get_completed_orders(self) -> list[CompletedOrder]:
        return self._get("/reports/completed-orders")

    def get_multi_ordered_parts(self) -> list[MultiOrderedPart]:
        return self._get("/reports/multi-ordered-parts")

    def get_order_trace(self, order_id: int) -> list[TraceStep]:
        return self._get(f"/orders/{order_id}/trace")

    def get_in_progress_steps(self) -> list[InProgressStep]:
        return self._get("/reports/in-progress-steps")
