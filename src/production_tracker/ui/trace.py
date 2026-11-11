"""Tagged log lines so every message shows WHERE it came from and WHAT it says.

How it works:
- Each line has a level tag and a flag, e.g. "[OK][OPERATOR.SUBMIT] step 12 completed".
  The flag is chosen by the caller and names the screen and the action.
    [OK]   an action succeeded
    [WARN] an expected business/validation problem (ValidationError, bad input)
    [ERR]  an unexpected exception; the line also names the file, line and function
           where it was raised, and the full traceback follows
- Lines go through the normal logging setup (production_tracker.setup_logging), which
  decides where they are written (log file and terminal). No handler is added here.
- It uses logging (not print), so the project rule "no print" still holds.
"""

import logging
from pathlib import Path

logger = logging.getLogger("production_tracker.trace")


def ok(flag: str, message: str) -> None:
    """Log that an action succeeded."""
    logger.info("[OK][%s] %s", flag, message)


def warn(flag: str, message: str) -> None:
    """Log an expected problem, such as a ValidationError from services."""
    logger.warning("[WARN][%s] %s", flag, message)


def where(error: BaseException) -> str:
    """Return 'file.py:line in function()' of the place the error was raised."""
    tb = error.__traceback__
    if tb is None:
        return "unknown location"
    while tb.tb_next is not None:  # walk to the innermost frame = the real source
        tb = tb.tb_next
    code = tb.tb_frame.f_code
    return f"{Path(code.co_filename).name}:{tb.tb_lineno} in {code.co_name}()"


def err(flag: str, error: BaseException) -> None:
    """Log an unexpected exception with its type, message, origin and traceback."""
    logger.error(
        "[ERR][%s] %s: %s | raised at %s",
        flag,
        type(error).__name__,
        error,
        where(error),
        exc_info=error,
    )
