from __future__ import annotations

import threading

from .credentials import CredentialResolver
from .exceptions import DatabaseInstanceNotFoundError
from .models import DatabaseConnection
from .repositories import DatabaseConnectionRepository
from .registry import backend_for_type


class DatabaseConnectionManager:
    _lock = threading.Lock()
    _connections: dict[str, object] = {}

    def __init__(
        self,
        credentials: CredentialResolver | None = None,
        repository: DatabaseConnectionRepository | None = None,
    ):
        self.credentials = credentials or CredentialResolver()
        self.repository = repository or DatabaseConnectionRepository()

    def get_config(self, instance_key: str) -> DatabaseConnection:
        try:
            return self.repository.get(instance_key, active_only=True)
        except DatabaseConnection.DoesNotExist as exc:
            raise DatabaseInstanceNotFoundError(f"Database instance not found: {instance_key}") from exc

    def get_connection(self, instance_key: str):
        with self._lock:
            if instance_key in self._connections:
                return self._connections[instance_key]

            config = self.get_config(instance_key)
            password = self.credentials.get_password(config.password_secret_key)
            backend_class = backend_for_type(config.database_type)
            connection = backend_class(config, password).connect()
            self._connections[instance_key] = connection
            return connection

    def close_connection(self, instance_key: str) -> None:
        with self._lock:
            connection = self._connections.pop(instance_key, None)
            if connection:
                connection.close()

    def close_all(self) -> None:
        with self._lock:
            for connection in self._connections.values():
                connection.close()
            self._connections.clear()
