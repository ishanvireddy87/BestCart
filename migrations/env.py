"""Alembic environment: migrates the database named by alembic.ini or BESTCART_DATABASE_URL."""

from alembic import context
from sqlalchemy import create_engine

from bestcart.db.store import database_url
from bestcart.db.tables import Base

config = context.config
url = config.get_main_option("sqlalchemy.url") or database_url()


def run_offline() -> None:
    context.configure(url=url, target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def run_online() -> None:
    engine = create_engine(url)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_offline()
else:
    run_online()
