"""Admin command line: create the first admin on the machine that holds the database."""

import getpass
import logging

from production_tracker import config, db, services, setup_logging

logger = logging.getLogger(__name__)


def main() -> None:
    """Ask for the admin's details and create the account."""
    setup_logging()
    if not config.DB_PATH.exists():
        logger.error("Database not found: %s (run the seed first)", config.DB_PATH)
        return
    first_name = input("First name: ")
    last_name = input("Last name: ")
    username = input("Username: ")
    password = getpass.getpass("Password: ")
    if password != getpass.getpass("Repeat password: "):
        logger.error("The passwords do not match; nothing was saved")
        return

    conn = db.connect(config.DB_PATH)
    try:
        services.create_admin(conn, first_name, last_name, username, password)
    except services.ValidationError as error:
        logger.error("%s", error)
    else:
        logger.info("Admin created")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
