from __future__ import annotations

import logging
from typing import Any, Iterable

from database_connections.exceptions import DatabaseConnectionError, QueryExecutionError
from database_connections.manager import DatabaseConnectionManager

logger = logging.getLogger(__name__)


class DatabaseQueryService:
    def __init__(self, manager: DatabaseConnectionManager | None = None):
        self.manager = manager or DatabaseConnectionManager()

    def execute(
        self,
        instance_key: str,
        sql: str,
        params: Iterable[Any] | None = None,
    ) -> list[dict[str, Any]]:
        try:
            connection = self.manager.get_connection(instance_key)
            return connection.execute(sql, params)
        except DatabaseConnectionError:
            raise
        except Exception as exc:
            logger.exception("Query failed for database instance %s", instance_key)
            raise QueryExecutionError(f"Query failed for database instance {instance_key}: {exc}") from exc
