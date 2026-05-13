from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Iterable

from django.conf import settings
from django.db import OperationalError, ProgrammingError

from database_connections.manager import DatabaseConnectionManager
from database_connections.models import DatabaseConnection

from .sap_config import normalize_company_key

IDENTIFIER = re.compile(r"^[A-Za-z0-9_]+$")


def quote_identifier(value: str) -> str:
    if not IDENTIFIER.match(value):
        raise ValueError(f"Unsafe SAP identifier: {value!r}")
    return f'"{value}"'


def table(schema: str, table_name: str) -> str:
    return f"{quote_identifier(schema)}.{quote_identifier(table_name)}"


def json_value(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return value


class HanaClient:
    def __init__(self, connection_key: str | None = None) -> None:
        self.connection_key = connection_key or self.default_connection_key()
        self.manager = DatabaseConnectionManager()

    @staticmethod
    def default_connection_key() -> str:
        env_key = settings.SAP_ENV.get("INVENTORY_DEFAULT_HANA_CONNECTION_KEY", "").strip()
        if env_key:
            return env_key

        try:
            connections = list(
                DatabaseConnection.objects.filter(
                    database_type=DatabaseConnection.TYPE_SAP_HANA,
                    is_active=True,
                ).order_by("name", "key")
            )
        except (OperationalError, ProgrammingError):
            connections = []

        if not connections:
            raise LookupError(
                "No active SAP HANA database connection is registered. "
                "Create one under Databases and set its schema to JIVO_OIL_HANADB."
            )

        for connection in connections:
            identifiers = {
                normalize_company_key(connection.key),
                normalize_company_key(connection.name),
                normalize_company_key(connection.schema_name or ""),
                normalize_company_key(connection.database_name or ""),
            }
            if "jivo_oil_hanadb" in identifiers:
                return connection.key

        return connections[0].key

    def fetch_all(self, sql: str, params: Iterable[Any] = ()) -> list[dict[str, Any]]:
        backend = self.manager.get_connection(self.connection_key)
        rows = backend.execute(sql, params)
        return [
            {column: json_value(value) for column, value in row.items()}
            for row in rows
        ]

    def fetch_one(self, sql: str, params: Iterable[Any] = ()) -> dict[str, Any] | None:
        rows = self.fetch_all(sql, params)
        return rows[0] if rows else None

    def scalar(self, sql: str, params: Iterable[Any] = ()) -> Any:
        row = self.fetch_one(sql, params)
        return next(iter(row.values())) if row else None
