from __future__ import annotations

from typing import Any, Iterable

from .base import BaseDatabaseBackend


class PostgresBackend(BaseDatabaseBackend):
    def connect(self):
        try:
            import psycopg2
            from psycopg2 import pool
            from psycopg2.extras import RealDictCursor
        except ImportError as exc:
            raise RuntimeError("PostgreSQL driver is not installed. Install psycopg2 or psycopg2-binary.") from exc

        self._driver = psycopg2
        self._cursor_factory = RealDictCursor
        self.pool = pool.SimpleConnectionPool(
            minconn=self.config.pool_min_size,
            maxconn=self.config.pool_max_size,
            host=self.config.host,
            port=self.config.port,
            dbname=self.config.database_name,
            user=self.config.username,
            password=self.password,
            connect_timeout=self.config.connect_timeout_seconds,
        )
        return self

    def close(self) -> None:
        if hasattr(self, "pool"):
            self.pool.closeall()

    def execute(self, sql: str, params: Iterable[Any] | None = None) -> list[dict[str, Any]]:
        connection = self.pool.getconn()
        try:
            with connection.cursor(cursor_factory=self._cursor_factory) as cursor:
                cursor.execute(sql, list(params or []))
                if cursor.description is None:
                    connection.commit()
                    return []
                return [dict(row) for row in cursor.fetchall()]
        finally:
            self.pool.putconn(connection)

    def health_check(self) -> dict[str, Any]:
        rows = self.execute("select 1 as ok")
        return {"ok": bool(rows and rows[0].get("ok") == 1)}
