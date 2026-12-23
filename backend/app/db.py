# app/db.py
from psycopg_pool import ConnectionPool
from app.config import settings

pool = ConnectionPool(conninfo=settings.database_url, min_size=1, max_size=10, open=False)


def get_conn():
    with pool.connection() as conn:
        yield conn