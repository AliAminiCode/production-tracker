"""Production tracker: entry point."""

import logging

from production_tracker import config

logger = logging.getLogger(__name__)


def setup_logging() -> None:
    """Send all log messages to logs/app.log."""
    config.LOG_FILE.parent.mkdir(exist_ok=True)
    logging.basicConfig(
        filename=config.LOG_FILE,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        encoding="utf-8",
    )


def main() -> None:
    setup_logging()
    logger.info("Application started")
