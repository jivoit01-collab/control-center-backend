from __future__ import annotations

import re
from typing import Any

from django.utils.text import slugify

from .models import DatabaseConnection


SAFE_FIELDS = {
    "key",
    "name",
    "database_type",
    "environment",
    "host",
    "port",
    "database_name",
    "schema_name",
    "username",
    "password_secret_key",
    "pool_min_size",
    "pool_max_size",
    "connect_timeout_seconds",
    "options",
    "is_active",
}


def connection_to_dict(connection: DatabaseConnection) -> dict[str, Any]:
    return {
        "id": connection.id,
        "key": connection.key,
        "name": connection.name,
        "database_type": connection.database_type,
        "database_type_label": connection.get_database_type_display(),
        "environment": connection.environment,
        "host": connection.host,
        "port": connection.port,
        "database_name": connection.database_name,
        "schema_name": connection.schema_name,
        "username": connection.username,
        "password_secret_key": connection.password_secret_key,
        "pool_min_size": connection.pool_min_size,
        "pool_max_size": connection.pool_max_size,
        "connect_timeout_seconds": connection.connect_timeout_seconds,
        "options": connection.options,
        "is_active": connection.is_active,
        "last_health_status": connection.last_health_status,
        "last_health_error": connection.last_health_error,
        "last_checked_at": connection.last_checked_at.isoformat() if connection.last_checked_at else None,
        "created_at": connection.created_at.isoformat() if connection.created_at else None,
        "updated_at": connection.updated_at.isoformat() if connection.updated_at else None,
    }


def clean_connection_payload(payload: dict[str, Any]) -> dict[str, Any]:
    cleaned = {key: value for key, value in payload.items() if key in SAFE_FIELDS}

    for key, value in list(cleaned.items()):
        if isinstance(value, str):
            cleaned[key] = value.strip()

    if "key" in cleaned:
        cleaned["key"] = slugify(cleaned["key"])
        if not cleaned["key"]:
            raise ValueError("key must contain at least one letter or number")

    database_type = cleaned.get("database_type")
    if database_type == DatabaseConnection.TYPE_SAP_HANA:
        cleaned["database_name"] = cleaned.get("database_name", "")

    required_fields = ["key", "name", "database_type", "host", "port", "username", "password_secret_key"]
    for field in required_fields:
        if field in cleaned and cleaned[field] in {"", None}:
            raise ValueError(f"{field} is required")

    if "password_secret_key" in cleaned and not re.fullmatch(r"[A-Z][A-Z0-9_]*", cleaned["password_secret_key"]):
        raise ValueError("password_secret_key must be an environment variable name, for example DB_SECRET_MAIN_PASSWORD")

    if database_type in {DatabaseConnection.TYPE_POSTGRESQL, DatabaseConnection.TYPE_SQL_SERVER}:
        if not cleaned.get("database_name"):
            raise ValueError("database_name is required for PostgreSQL and SQL Server")

    if "options" in cleaned and not isinstance(cleaned["options"], dict):
        raise ValueError("options must be a JSON object")
    return cleaned
