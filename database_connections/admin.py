from __future__ import annotations

from django.contrib import admin

from .models import DatabaseConnection


@admin.register(DatabaseConnection)
class DatabaseConnectionAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "key",
        "database_type",
        "environment",
        "host",
        "port",
        "database_name",
        "is_active",
        "last_health_status",
        "last_checked_at",
    )
    list_filter = ("database_type", "environment", "is_active", "last_health_status")
    search_fields = ("key", "name", "host", "database_name", "username")
    readonly_fields = ("last_health_status", "last_health_error", "last_checked_at", "created_at", "updated_at")
