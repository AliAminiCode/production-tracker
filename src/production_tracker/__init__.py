"""Production tracker: entry point."""

import logging
import sqlite3

from production_tracker import config, db, services

logger = logging.getLogger(__name__)


def setup_logging() -> None:
    """Send all log messages to logs/app.log and to the terminal."""
    config.LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[
            logging.FileHandler(config.LOG_FILE, encoding="utf-8"),
            logging.StreamHandler(),
        ],
    )


def clean_unused_drawings(conn: sqlite3.Connection) -> None:
    """Remove PDFs in drawings/ that no part uses; a failure never stops the app."""
    try:
        removed, failed = services.remove_orphan_drawings(conn, config.DRAWINGS_DIR)
    except Exception:  # cleanup must never block the start
        logger.exception("Cleaning unused drawings failed")
        return
    if removed:
        logger.info("Removed %d unused drawing file(s)", removed)
    for name in failed:
        logger.warning("Could not remove unused drawing %s (in use?)", name)


def main() -> None:
    setup_logging()
    logger.info("Application started")
    conn = db.connect(config.DB_PATH)
    try:
        clean_unused_drawings(conn)
        # Imported here so the UI package is only loaded when the app really starts
        from production_tracker.ui.app import run_app

        run_app(conn)
    finally:
        conn.close()
