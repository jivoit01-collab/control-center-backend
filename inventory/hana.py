from __future__ import annotations

import re
from contextlib import contextmanager
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Iterable

from hdbcli import dbapi

from .sap_config import get_sap_config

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


def rows_from_cursor(cursor) -> list[dict[str, Any]]:
    columns = [description[0] for description in cursor.description]
    return [
        {column: json_value(value) for column, value in zip(columns, row)}
        for row in cursor.fetchall()
    ]


class HanaClient:
    @contextmanager
    def connection(self):
        config = get_sap_config()
        connection = dbapi.connect(
            address=config.hana_host,
            port=config.hana_port,
            user=config.hana_user,
            password=config.hana_password,
        )
        try:
            yield connection
        finally:
            connection.close()

    def fetch_all(self, sql: str, params: Iterable[Any] = ()) -> list[dict[str, Any]]:
        with self.connection() as connection:
            cursor = connection.cursor()
            try:
                cursor.execute(sql, tuple(params))
                return rows_from_cursor(cursor)
            finally:
                cursor.close()

    def fetch_one(self, sql: str, params: Iterable[Any] = ()) -> dict[str, Any] | None:
        rows = self.fetch_all(sql, params)
        return rows[0] if rows else None

    def scalar(self, sql: str, params: Iterable[Any] = ()) -> Any:
        with self.connection() as connection:
            cursor = connection.cursor()
            try:
                cursor.execute(sql, tuple(params))
                row = cursor.fetchone()
                return json_value(row[0]) if row else None
            finally:
                cursor.close()
