from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from .models import DatabaseConnection


class DatabaseConnectionRepository:
    def list(self, *, database_type: str | None = None) -> Iterable[DatabaseConnection]:
        queryset = DatabaseConnection.objects.all()
        if database_type:
            queryset = queryset.filter(database_type=database_type)
        return queryset.order_by("database_type", "name")

    def get(self, key: str, *, active_only: bool = False) -> DatabaseConnection:
        queryset = DatabaseConnection.objects.all()
        if active_only:
            queryset = queryset.filter(is_active=True)
        return queryset.get(key=key)

    def create(self, payload: dict[str, Any]) -> DatabaseConnection:
        return DatabaseConnection.objects.create(**payload)

    def update(self, connection: DatabaseConnection, payload: dict[str, Any]) -> DatabaseConnection:
        for field, value in payload.items():
            setattr(connection, field, value)
        connection.save()
        return connection

    def delete(self, connection: DatabaseConnection) -> tuple[int, dict[str, int]]:
        return connection.delete()
