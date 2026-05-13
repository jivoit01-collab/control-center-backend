from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Iterable

from .base import BaseDatabaseBackend


def _json_value(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return value


def _should_reconnect(exc: Exception) -> bool:
    message = str(exc).lower()
    return any(
        marker in message
        for marker in [
            "connection closed",
            "session not connected",
            "not connected",
        ]
    )


class HanaBackend(BaseDatabaseBackend):
    def connect(self):
        try:
            from hdbcli import dbapi
        except ImportError as exc:
            raise RuntimeError("SAP HANA driver is not installed. Install hdbcli.") from exc

        self.connection = dbapi.connect(
            address=self.config.host,
            port=self.config.port,
            user=self.config.username,
            password=self.password,
            encrypt=self.config.options.get("encrypt", True),
            sslValidateCertificate=self.config.options.get("ssl_validate_certificate", False),
            connectTimeout=self.config.connect_timeout_seconds * 1000,
        )
        return self

    def close(self) -> None:
        if hasattr(self, "connection"):
            self.connection.close()

    def execute(self, sql: str, params: Iterable[Any] | None = None) -> list[dict[str, Any]]:
        try:
            return self._execute_once(sql, params)
        except Exception as exc:
            if not _should_reconnect(exc):
                raise
            self.close()
            self.connect()
            return self._execute_once(sql, params)

    def _execute_once(self, sql: str, params: Iterable[Any] | None = None) -> list[dict[str, Any]]:
        cursor = self.connection.cursor()
        try:
            cursor.execute(sql, list(params or []))
            columns = [column[0] for column in cursor.description or []]
            if not columns:
                return []
            return [
                {column: _json_value(value) for column, value in zip(columns, row)}
                for row in cursor.fetchall()
            ]
        finally:
            cursor.close()

    def health_check(self) -> dict[str, Any]:
        rows = self.execute('select 1 as "ok" from dummy')
        return {"ok": bool(rows and rows[0].get("ok") == 1)}
