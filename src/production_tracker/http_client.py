"""The network client: the methods of LocalClient, over HTTP (v2.0.0).

How it works:
- HttpClient gets an httpx2.Client (`http`) that already knows the server address
  (`httpx2.Client(base_url="http://127.0.0.1:8000")`), so it holds no address of
  its own. It is like an axios instance, not a login session. In tests it is
  FastAPI's TestClient.
- Each method has the name and parameters of its LocalClient method and asks one
  endpoint of api.py. tests/test_http_client.py checks both. login, logout, close and the
  methods that manage an existing login and an operator's workstations exist only
  here: LocalClient has no accounts.
- HTTP 400 is the API's answer to a ValidationError (a Persian message in `detail`);
  it becomes the same ValidationError again, so a page catches one error for both
  clients. 403 becomes PermissionDeniedError and 401 becomes SessionError (log in
  again), each with the server's Persian message; both are kinds of ValidationError.
  Any other error status is raised as it is: it is not a broken rule.
- Drawings are local paths on this machine, like in LocalClient. A download is
  written under its ORIGINAL file name into a temporary folder of its own and the
  path is returned, so the page can open it. A picked PDF is uploaded under its own
  file name. close() removes the downloaded files.
- login() keeps the session token in the default headers of `http`, so every later
  request sends it. It lives only in memory: it is never written to a file or a log.
  logout() ends the session on the server and forgets the token.
"""

import json
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from email.message import Message
from pathlib import Path, PureWindowsPath
from typing import Any, BinaryIO

import httpx2

from production_tracker.services import (
    ActiveStep,
    AuthUser,
    CompletedOrder,
    InProgressStep,
    MultiOrderedPart,
    OpcStep,
    Operator,
    OperatorLogin,
    Part,
    PermissionDeniedError,
    TraceStep,
    ValidationError,
    Workstation,
)

__all__ = ["HttpClient", "PermissionDeniedError", "SessionError", "ValidationError"]

FALLBACK_DRAWING_NAME = "drawing.pdf"


class SessionError(ValidationError):
    """No valid session: the user has to log in (again)."""


# The statuses that carry a Persian message of the server
_ERRORS = {400: ValidationError, 401: SessionError, 403: PermissionDeniedError}


def _download_name(response: httpx2.Response) -> str:
    """The original file name from Content-Disposition (plain or UTF-8 encoded)."""
    message = Message()
    message["content-disposition"] = response.headers.get("content-disposition", "")
    name = message.get_filename() or FALLBACK_DRAWING_NAME
    # Only the last part: a name must never reach outside its temporary folder.
    return PureWindowsPath(name).name or FALLBACK_DRAWING_NAME


@contextmanager
def _open_pdf(source_pdf: str) -> Iterator[tuple[str, BinaryIO, str]]:
    """Open the picked PDF as a multipart part under its own file name."""
    path = Path(source_pdf)
    if not path.is_file():
        raise ValidationError("فایل نقشه‌ی انتخاب‌شده پیدا نشد.")
    with path.open("rb") as handle:
        yield path.name, handle, "application/pdf"


class HttpClient:
    """Sends every request to the API server through one httpx2 client."""

    def __init__(self, http: httpx2.Client) -> None:
        self._http = http
        # Created by the first download, so a client that never downloads makes none
        self._downloads: tempfile.TemporaryDirectory | None = None

    def close(self) -> None:
        """Remove the drawings downloaded so far."""
        if self._downloads is not None:
            self._downloads.cleanup()
            self._downloads = None

    def _request(
        self, method: str, path: str, body: Any = None, **kwargs: Any
    ) -> httpx2.Response:
        """Send one request; 400, 401 and 403 become errors with a Persian message."""
        response = self._http.request(method, path, json=body, **kwargs)
        error = _ERRORS.get(response.status_code)
        if error is not None:
            raise error(response.json()["detail"])
        response.raise_for_status()
        return response

    def _get(self, path: str) -> Any:
        """GET a path and return its JSON."""
        return self._request("GET", path).json()

    def _download(self, path: str) -> Path:
        """GET a PDF, save it under its original name in its own folder, return it."""
        response = self._request("GET", path)
        if self._downloads is None:
            self._downloads = tempfile.TemporaryDirectory(prefix="tracker-drawings-")
        folder = Path(tempfile.mkdtemp(dir=self._downloads.name))
        target = folder / _download_name(response)
        target.write_bytes(response.content)
        return target

    def login(self, username: str, password: str) -> AuthUser:
        """Log in and keep the token for every later request; return the user."""
        body = {"username": username, "password": password}
        result = self._request("POST", "/login", body).json()
        self._http.headers["Authorization"] = f"Bearer {result['token']}"
        return result["user"]

    def logout(self) -> None:
        """End the session and forget the token; harmless if not logged in."""
        if "Authorization" not in self._http.headers:
            return
        try:
            self._request("POST", "/logout")
        finally:
            # Forgotten even if the server cannot be reached
            self._http.headers.pop("Authorization", None)

    def list_workstations(self) -> list[Workstation]:
        return self._get("/workstations")

    def create_workstation(self, name: str) -> int:
        response = self._request("POST", "/workstations", {"name": name})
        return response.json()["workstation_id"]

    def update_workstation(self, workstation_id: int, name: str) -> None:
        self._request("PUT", f"/workstations/{workstation_id}", {"name": name})

    def list_operators(self) -> list[Operator]:
        return self._get("/operators")

    def create_operator(
        self,
        first_name: str,
        last_name: str,
        username: str | None = None,
        password: str | None = None,
        workstation_ids: list[int] | None = None,
    ) -> int:
        body = {
            "first_name": first_name,
            "last_name": last_name,
            "username": username,
            "password": password,
            "workstation_ids": workstation_ids,
        }
        return self._request("POST", "/operators", body).json()["operator_id"]

    def update_operator(
        self, operator_id: int, first_name: str, last_name: str
    ) -> None:
        body = {"first_name": first_name, "last_name": last_name}
        self._request("PUT", f"/operators/{operator_id}", body)

    def set_operator_login(
        self, operator_id: int, username: str, password: str
    ) -> None:
        body = {"username": username, "password": password}
        self._request("PUT", f"/operators/{operator_id}/login", body)

    def list_operator_logins(self) -> list[OperatorLogin]:
        return self._get("/operators/logins")

    def remove_operator_login(self, operator_id: int) -> None:
        self._request("DELETE", f"/operators/{operator_id}/login")

    def list_operator_workstations(self, operator_id: int) -> list[Workstation]:
        return self._get(f"/operators/{operator_id}/workstations")

    def set_operator_workstations(
        self, operator_id: int, workstation_ids: list[int]
    ) -> None:
        body = {"workstation_ids": workstation_ids}
        self._request("PUT", f"/operators/{operator_id}/workstations", body)

    def list_parts(self) -> list[Part]:
        return self._get("/parts")

    def list_opc_steps(self, part_id: int) -> list[OpcStep]:
        return self._get(f"/parts/{part_id}/opc-steps")

    def create_part_with_plan(
        self, code: str, name: str, source_pdf: str, steps: list[dict]
    ) -> int:
        form = {"code": code, "name": name, "steps": json.dumps(steps)}
        with _open_pdf(source_pdf) as pdf:
            response = self._request("POST", "/parts", data=form, files={"pdf": pdf})
        return response.json()["part_id"]

    def update_part(
        self,
        part_id: int,
        code: str,
        name: str,
        source_pdf: str | None = None,
    ) -> None:
        form = {"code": code, "name": name}
        if not source_pdf:
            self._request("PUT", f"/parts/{part_id}", data=form)
            return
        with _open_pdf(source_pdf) as pdf:
            self._request("PUT", f"/parts/{part_id}", data=form, files={"pdf": pdf})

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

    def get_drawing_path(self, order_step_id: int) -> Path:
        return self._download(f"/order-steps/{order_step_id}/drawing")

    def get_completed_orders(self) -> list[CompletedOrder]:
        return self._get("/reports/completed-orders")

    def get_multi_ordered_parts(self) -> list[MultiOrderedPart]:
        return self._get("/reports/multi-ordered-parts")

    def get_order_trace(self, order_id: int) -> list[TraceStep]:
        return self._get(f"/orders/{order_id}/trace")

    def get_in_progress_steps(self) -> list[InProgressStep]:
        return self._get("/reports/in-progress-steps")

    def get_part_drawing_path(self, part_id: int) -> Path:
        return self._download(f"/parts/{part_id}/drawing")
