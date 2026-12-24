"""Tests of the server runner: drawings cleanup first, then serving on localhost."""

from production_tracker import server


class _FakeConnection:
    def close(self):
        pass


def _run_server(monkeypatch):
    """Run main() without a real server, database or drawings folder."""
    calls = []
    monkeypatch.setattr(server, "setup_logging", lambda: None)
    monkeypatch.setattr(server.db, "connect", lambda path: _FakeConnection())
    monkeypatch.setattr(
        server, "clean_unused_drawings", lambda conn: calls.append(("clean", {}))
    )
    monkeypatch.setattr(
        server.uvicorn, "run", lambda app, **kwargs: calls.append(("run", kwargs))
    )
    server.main()
    return calls


def test_server_listens_on_localhost_only(monkeypatch):
    calls = _run_server(monkeypatch)

    assert calls[-1][1]["host"] == "127.0.0.1"


def test_unused_drawings_are_cleaned_before_serving(monkeypatch):
    calls = _run_server(monkeypatch)

    assert [name for name, _ in calls] == ["clean", "run"]
