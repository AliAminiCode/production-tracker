"""Tests of the server runner: it serves the API on localhost only."""

from production_tracker import server


def test_server_listens_on_localhost_only(monkeypatch):
    calls = []
    monkeypatch.setattr(server, "setup_logging", lambda: None)
    monkeypatch.setattr(
        server.uvicorn, "run", lambda app, **kwargs: calls.append(kwargs)
    )

    server.main()

    assert calls[0]["host"] == "127.0.0.1"
