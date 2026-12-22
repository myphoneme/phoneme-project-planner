"""Alembic environment. The database path comes from the app settings."""
from alembic import context

from app.config import get_settings
from app.db import Base, make_engine
import app.models  # noqa: F401  (registers the tables)

target_metadata = Base.metadata


def run_migrations_online() -> None:
    engine = make_engine(get_settings().database_path)
    with engine.connect() as connection:
        # batch mode lets SQLite change columns later
        context.configure(connection=connection, target_metadata=target_metadata, render_as_batch=True)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    raise SystemExit("Offline migrations are not supported. Run against a database.")
run_migrations_online()
