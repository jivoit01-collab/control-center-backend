from __future__ import annotations

from django.db import models


class DatabaseConnection(models.Model):
    TYPE_POSTGRESQL = "postgresql"
    TYPE_SAP_HANA = "sap_hana"
    TYPE_SQL_SERVER = "sql_server"

    DATABASE_TYPE_CHOICES = [
        (TYPE_POSTGRESQL, "PostgreSQL"),
        (TYPE_SAP_HANA, "SAP HANA"),
        (TYPE_SQL_SERVER, "Microsoft SQL Server"),
    ]

    STATUS_UNKNOWN = "unknown"
    STATUS_HEALTHY = "healthy"
    STATUS_FAILED = "failed"

    key = models.SlugField(max_length=100, unique=True)
    name = models.CharField(max_length=160)
    database_type = models.CharField(max_length=40, choices=DATABASE_TYPE_CHOICES)
    environment = models.CharField(max_length=40, default="dev")

    host = models.CharField(max_length=255)
    port = models.PositiveIntegerField()
    database_name = models.CharField(max_length=160, blank=True, default="")
    schema_name = models.CharField(max_length=160, blank=True, default="")

    username = models.CharField(max_length=160)
    password_secret_key = models.CharField(max_length=255)

    pool_min_size = models.PositiveIntegerField(default=1)
    pool_max_size = models.PositiveIntegerField(default=5)
    connect_timeout_seconds = models.PositiveIntegerField(default=15)

    options = models.JSONField(default=dict, blank=True)
    is_active = models.BooleanField(default=True)

    last_health_status = models.CharField(max_length=40, default=STATUS_UNKNOWN)
    last_health_error = models.TextField(blank=True, default="")
    last_checked_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["database_type", "name"]
        indexes = [
            models.Index(fields=["key"]),
            models.Index(fields=["database_type", "is_active"]),
            models.Index(fields=["environment"]),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.database_type})"
