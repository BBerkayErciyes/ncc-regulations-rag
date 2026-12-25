import psycopg
from pgvector.psycopg import register_vector

from app.config import settings


def connect(url: str | None = None) -> psycopg.Connection:
    # Autocommit makes every "with conn.transaction()" a real transaction. Without it an earlier
    # SELECT would open one implicitly and nothing would be committed until the connection closes.
    conn = psycopg.connect(url or settings.database_url, connect_timeout=10, autocommit=True)
    register_vector(conn)
    return conn
