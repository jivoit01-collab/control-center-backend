from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any

from django.conf import settings

from database_connections.services.query_service import DatabaseQueryService


def hierarchy_connection_key() -> str:
    return getattr(settings, "EMPLOYEE_HIERARCHY_CONNECTION_KEY", "jsaplive")


class HierarchyDatabase:
    def __init__(self, query_service: DatabaseQueryService | None = None):
        self.query_service = query_service or DatabaseQueryService()

    def execute(self, sql: str, params: Iterable[Any] | None = None) -> list[dict[str, Any]]:
        return self.query_service.execute(hierarchy_connection_key(), sql, params)

    def proc(self, name: str, params: Iterable[Any] | None = None) -> list[dict[str, Any]]:
        values = list(params or [])
        placeholders = ", ".join("?" for _ in values)
        sql = f"EXEC [Hie].[{name}] {placeholders}" if placeholders else f"EXEC [Hie].[{name}]"
        return self.execute(sql, values)


_first_cap_re = re.compile("(.)([A-Z][a-z]+)")
_all_cap_re = re.compile("([a-z0-9])([A-Z])")


def snake_key(key: str) -> str:
    first = _first_cap_re.sub(r"\1_\2", key)
    normalized = _all_cap_re.sub(r"\1_\2", first).lower()
    return (
        normalized
        .replace("sub_ho_ds", "sub_hods")
        .replace("sub_ho_d", "sub_hod")
        .replace("ho_ds", "hods")
        .replace("ho_d", "hod")
    )


def normalize_row(row: dict[str, Any]) -> dict[str, Any]:
    return {snake_key(str(key)): value for key, value in row.items()}


def normalize_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [normalize_row(row) for row in rows]
