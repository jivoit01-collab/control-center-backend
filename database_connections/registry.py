from __future__ import annotations

from .backends.hana import HanaBackend
from .backends.postgres import PostgresBackend
from .backends.sql_server import SqlServerBackend
from .exceptions import UnsupportedDatabaseTypeError
from .models import DatabaseConnection


BACKENDS = {
    DatabaseConnection.TYPE_POSTGRESQL: PostgresBackend,
    DatabaseConnection.TYPE_SAP_HANA: HanaBackend,
    DatabaseConnection.TYPE_SQL_SERVER: SqlServerBackend,
}


def backend_for_type(database_type: str):
    try:
        return BACKENDS[database_type]
    except KeyError as exc:
        raise UnsupportedDatabaseTypeError(f"Unsupported database type: {database_type}") from exc
