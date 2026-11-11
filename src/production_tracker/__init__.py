"""Production tracker: entry point."""

import logging

from production_tracker import config, db

logger = logging.getLogger(__name__)


def setup_logging() -> None:
    """Send all log messages to logs/app.log and to the terminal."""
    config.LOG_FILE.parent.mkdir(exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[
            logging.FileHandler(config.LOG_FILE, encoding="utf-8"),
            logging.StreamHandler(),
        ],
    )


def main() -> None:
    setup_logging()
    logger.info("Application started")
    conn = db.connect(config.DB_PATH)
    try:
        # Imported here so the UI package is only loaded when the app really starts
        from production_tracker.ui.app import run_app

        run_app(conn)
    finally:
        conn.close()
