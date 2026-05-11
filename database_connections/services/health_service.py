from __future__ import annotations

import logging

from django.utils import timezone

from database_connections.manager import DatabaseConnectionManager
from database_connections.models import DatabaseConnection

logger = logging.getLogger(__name__)


class DatabaseHealthService:
    def __init__(self, manager: DatabaseConnectionManager | None = None):
        self.manager = manager or DatabaseConnectionManager()

    def check(self, instance_key: str) -> dict:
        config = self.manager.get_config(instance_key)

        try:
            connection = self.manager.get_connection(instance_key)
            result = connection.health_check()
            ok = bool(result.get("ok"))
            config.last_health_status = DatabaseConnection.STATUS_HEALTHY if ok else DatabaseConnection.STATUS_FAILED
            config.last_health_error = "" if ok else result.get("error", "Health check failed")
        except Exception as exc:
            config.last_health_status = DatabaseConnection.STATUS_FAILED
            config.last_health_error = str(exc)
            result = {"ok": False, "error": str(exc)}
            logger.warning("Database health check failed for %s: %s", instance_key, exc)

        config.last_checked_at = timezone.now()
        config.save(update_fields=["last_health_status", "last_health_error", "last_checked_at"])
        return result

    def check_all(self) -> list[dict]:
        results = []
        for config in DatabaseConnection.objects.filter(is_active=True):
            results.append({"key": config.key, **self.check(config.key)})
        return results
