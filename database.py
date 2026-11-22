from contextlib import contextmanager

import mysql.connector

from config import Config


def get_db_connection():
    """Open a MySQL connection or raise the connector's explicit error."""
    return mysql.connector.connect(
        host=Config.DB_HOST,
        user=Config.DB_USER,
        password=Config.DB_PASSWORD,
        database=Config.DB_NAME,
        port=Config.DB_PORT,
    )


@contextmanager
def db_cursor(dictionary=True):
    """Provide a cursor and reliably close resources; roll back failed work."""
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=dictionary)
    try:
        yield connection, cursor
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()
