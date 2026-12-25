from alembic import context
from sqlalchemy import create_engine

from app.config import settings

# Migrations are plain SQL (op.execute), so there is no ORM metadata to compare.


def sqlalchemy_url() -> str:
    return settings.database_url.replace("postgresql://", "postgresql+psycopg://", 1)


if context.is_offline_mode():
    context.configure(url=sqlalchemy_url(), literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    with create_engine(sqlalchemy_url()).connect() as connection:
        context.configure(connection=connection)
        with context.begin_transaction():
            context.run_migrations()
