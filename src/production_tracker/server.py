"""Runs the HTTP API with uvicorn, for this machine only."""

import uvicorn

from production_tracker import api, clean_unused_drawings, config, db, setup_logging

# Localhost only: the API has a login, but plain HTTP would send passwords and tokens
# unencrypted. Opening it to a network needs TLS or a reverse proxy first.
HOST = "127.0.0.1"
PORT = 8000


def main() -> None:
    """Clean unused drawings, then start the API server; stop it with Ctrl+C."""
    setup_logging()
    conn = db.connect(config.DB_PATH)
    try:
        clean_unused_drawings(conn)
    finally:
        conn.close()
    app = api.create_app(lambda: db.connect(config.DB_PATH), config.DRAWINGS_DIR)
    # log_config=None keeps uvicorn's messages in our own log handlers
    uvicorn.run(app, host=HOST, port=PORT, log_config=None)
