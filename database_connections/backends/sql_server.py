from __future__ import annotations

from typing import Any, Iterable

from .base import BaseDatabaseBackend


def _odbc_value(value: object) -> str:
    text = str(value)
    if any(char in text for char in [";", "{", "}", " "]):
        return "{" + text.replace("}", "}}") + "}"
    return text


class SqlServerBackend(BaseDatabaseBackend):
    def connect(self):
        try:
            import pyodbc
        except ImportError as exc:
            raise RuntimeError("SQL Server driver is not installed. Install pyodbc and an ODBC SQL Server driver.") from exc

        driver = self.config.options.get("driver", "ODBC Driver 18 for SQL Server")
        encrypt = "yes" if self.config.options.get("encrypt", True) else "no"
        trust_cert = "yes" if self.config.options.get("trust_server_certificate", True) else "no"
        server = f"{self.config.host},{self.config.port}" if self.config.port else self.config.host
        database = f"DATABASE={_odbc_value(self.config.database_name)};" if self.config.database_name else ""
        connection_string = (
            f"DRIVER={{{driver}}};"
            f"SERVER={_odbc_value(server)};"
            f"{database}"
            f"UID={_odbc_value(self.config.username)};"
            f"PWD={_odbc_value(self.password)};"
            f"Encrypt={encrypt};"
            f"TrustServerCertificate={trust_cert};"
        )
        self.connection = pyodbc.connect(connection_string, timeout=self.config.connect_timeout_seconds)
        return self

    def close(self) -> None:
        if hasattr(self, "connection"):
            self.connection.close()

    def execute(self, sql: str, params: Iterable[Any] | None = None) -> list[dict[str, Any]]:
        cursor = self.connection.cursor()
        try:
            cursor.execute(sql, list(params or []))
            columns = [column[0] for column in cursor.description or []]
            if not columns:
                self.connection.commit()
                return []
            return [dict(zip(columns, row)) for row in cursor.fetchall()]
        finally:
            cursor.close()

    def health_check(self) -> dict[str, Any]:
        rows = self.execute("select 1 as ok")
        return {"ok": bool(rows and rows[0].get("ok") == 1)}
