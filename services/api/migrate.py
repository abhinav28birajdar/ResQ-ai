"""Apply only versioned database migrations."""

from pathlib import Path

from alembic import command
from alembic.config import Config

from .database import SQLITE, engine, initialize_keys


def migrate():
    initialize_keys()
    config = Config()
    config.set_main_option(
        "script_location",
        str(Path(__file__).with_name("migrations")).replace("%", "%%"),
    )
    with engine.begin() as conn:
        if SQLITE:
            conn.exec_driver_sql("PRAGMA journal_mode=WAL")
        else:
            conn.exec_driver_sql("SELECT pg_advisory_xact_lock(63870125)")
        config.attributes["connection"] = conn
        command.upgrade(config, "head")
    from .seed import initialize

    initialize()


if __name__ == "__main__":
    migrate()
    print("ResQ database migrated")
