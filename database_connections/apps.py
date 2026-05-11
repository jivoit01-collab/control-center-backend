from __future__ import annotations

from django.apps import AppConfig


class DatabaseConnectionsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "database_connections"
    verbose_name = "Database Connections"
